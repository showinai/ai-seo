"""Polite, SSRF-safe HTTP collector for robots.txt, /llms.txt, and /llms-full.txt.

Supports bounded streaming gzip/deflate decompression (preventing zip-bombs and
truncated-stream EOF errors) and strictly zero WAF bypass: HTTP 403/429/challenge
pages are classified honestly as ``waf_blocked`` and excluded from allow/disallow
denominators.
"""

from __future__ import annotations

import concurrent.futures
import datetime as dt
import ipaddress
import re
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
import zlib
from dataclasses import dataclass
from typing import Any

from ai_seo.citation_metrics import normalize_root_domain
from ai_seo.llms_txt_validator import validate_llms_txt_content
from ai_seo.models import DomainAuditRecord, LlmsTxtValidationResult, RobotsAuditResult
from ai_seo.robots_ai_audit import audit_robots_text

USER_AGENT = "ai-seo/0.1.1 (+https://github.com/showinai/ai-seo; academic-research)"
MAX_BODY_BYTES = 512_000
DEFAULT_TIMEOUT_S = 10.0

_DOMAIN_RE = re.compile(r"^(?=.{3,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_TEREDO_NET = ipaddress.ip_network("2001::/32")
_WAF_BODY_HINTS = (
    "just a moment",
    "attention required",
    "checking your browser",
    "cloudflare",
    "cf-browser-verification",
    "access denied",
    "request blocked",
    "perimeterx",
    "px-captcha",
    "datadome",
    "akamai",
    "verify you are human",
)


@dataclass(frozen=True)
class HttpFetchOutcome:
    url: str
    http_status: int | None
    fetch_outcome: str  # "ok", "not_found", "waf_blocked", "fetch_error"
    content_type: str | None
    body: str | None
    error_detail: str | None = None


def validate_public_domain(raw_domain: str) -> str:
    """Validate and normalize a public DNS domain name, rejecting IP literals and private hosts."""
    domain = normalize_root_domain(raw_domain)
    if not domain or domain in {"localhost", "localdomain"} or domain.endswith((".local", ".internal", ".lan")):
        raise ValueError(f"Non-public domain rejected: {raw_domain!r}")
    try:
        ipaddress.ip_address(domain)
    except ValueError:
        pass
    else:
        raise ValueError(f"IP literal rejected: {raw_domain!r}")
    if not _DOMAIN_RE.match(domain):
        raise ValueError(f"Invalid public domain format: {raw_domain!r}")
    return domain


def _is_forbidden_ssrf_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True if an IP belongs to any local, private, metadata, or non-routable SSRF risk range."""
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        return _is_forbidden_ssrf_ip(ip_obj.ipv4_mapped)
    if (
        ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
        or ip_obj.is_reserved
    ):
        return True
    if isinstance(ip_obj, ipaddress.IPv4Address):
        return bool(ip_obj.is_private or ip_obj in _CGNAT_NET or not ip_obj.is_global)
    # IPv6: allow RFC 4380 Teredo stub records (2001::/32) ONLY when accompanied by a global IP
    # (checked by caller); reject ULA (fc00::/7), site-local, and all other private ranges.
    if ip_obj in _TEREDO_NET:
        return False
    return bool(ip_obj.is_private or not ip_obj.is_global)


def _assert_public_dns(host: str) -> None:
    """Verify resolved IP addresses for ``host`` include a global public IP and zero private/local IPs."""
    infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not infos:
        raise OSError(f"No DNS records for {host}")
    has_global_public = False
    for _, _, _, _, sockaddr in infos:
        ip_obj = ipaddress.ip_address(sockaddr[0])
        if _is_forbidden_ssrf_ip(ip_obj):
            raise ValueError(f"SSRF guard blocked non-public IP for {host}")
        if ip_obj.is_global:
            has_global_public = True
    if not has_global_public:
        raise ValueError(f"SSRF guard found no globally routable IP for {host}")


class _BoundedPublicRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Redirect handler enforcing max 5 hops and public-host SSRF verification."""

    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        parsed = urllib.parse.urlsplit(resolved)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise urllib.error.URLError("Disallowed redirect scheme")
        validate_public_domain(parsed.hostname)
        _assert_public_dns(parsed.hostname)
        return super().redirect_request(req, fp, code, msg, headers, resolved)


def _decode_bounded_response(raw: bytes, content_encoding: str | None, max_bytes: int) -> str:
    """Decompress gzip/deflate safely within ``max_bytes`` and decode UTF-8 (stripping any BOM)."""
    ce = (content_encoding or "").lower()
    data = raw

    if "gzip" in ce or raw[:2] == b"\x1f\x8b":
        try:
            dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
            data = dec.decompress(raw, max_bytes)
            if len(data) < max_bytes:
                data += dec.flush(max_bytes - len(data))
        except zlib.error:
            data = raw[:max_bytes]
    elif "deflate" in ce:
        for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
            try:
                dec = zlib.decompressobj(wbits)
                data = dec.decompress(raw, max_bytes)
                if len(data) < max_bytes:
                    data += dec.flush(max_bytes - len(data))
                break
            except zlib.error:
                continue
    else:
        data = raw[:max_bytes]

    return data.decode("utf-8", errors="replace").lstrip("\ufeff")


def _is_waf_challenge(status: int, headers: dict[str, str], snippet: str) -> bool:
    if status in {403, 429, 451}:
        return True
    lower_headers = {k.lower(): v.lower() for k, v in headers.items()}
    if status in {503, 406, 418} and (
        "cf-mitigated" in lower_headers
        or "cloudflare" in lower_headers.get("server", "")
        or any(h in snippet.lower() for h in _WAF_BODY_HINTS)
    ):
        return True
    return bool(status == 200 and lower_headers.get("cf-mitigated") == "challenge")


def fetch_public_text(
    domain: str,
    path: str,
    *,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    max_bytes: int = MAX_BODY_BYTES,
) -> HttpFetchOutcome:
    """Politely fetch ``https://<domain><path>`` (falling back to www on connection failure)."""
    clean_domain = validate_public_domain(domain)
    if not path.startswith("/"):
        path = "/" + path

    candidates = [clean_domain]
    if clean_domain.count(".") == 1:
        candidates.append(f"www.{clean_domain}")

    ssl_ctx = ssl.create_default_context()
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _BoundedPublicRedirectHandler(),
        urllib.request.HTTPSHandler(context=ssl_ctx),
    )

    last_err: HttpFetchOutcome | None = None
    for idx, host in enumerate(candidates):
        url = f"https://{host}{path}"
        try:
            _assert_public_dns(host)
        except (OSError, ValueError) as exc:
            last_err = HttpFetchOutcome(
                url=url,
                http_status=None,
                fetch_outcome="fetch_error",
                content_type=None,
                body=None,
                error_detail=f"dns:{type(exc).__name__}",
            )
            continue

        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/markdown, text/plain;q=0.9, */*;q=0.1",
                "Accept-Encoding": "gzip, deflate, identity",
            },
        )
        try:
            with opener.open(req, timeout=timeout_s) as resp:
                status = int(resp.status)
                hdrs = dict(resp.headers.items())
                ct = (hdrs.get("Content-Type") or hdrs.get("content-type") or "").split(";", 1)[0].strip() or None
                ce = hdrs.get("Content-Encoding") or hdrs.get("content-encoding")
                raw = resp.read(max_bytes)
                body = _decode_bounded_response(raw, ce, max_bytes)
                final_url = resp.geturl()
                if _is_waf_challenge(status, hdrs, body[:2000]):
                    return HttpFetchOutcome(
                        url=final_url,
                        http_status=status,
                        fetch_outcome="waf_blocked",
                        content_type=ct,
                        body=None,
                        error_detail=f"http_{status}_waf_challenge",
                    )
                return HttpFetchOutcome(
                    url=final_url,
                    http_status=status,
                    fetch_outcome="ok",
                    content_type=ct,
                    body=body,
                )
        except urllib.error.HTTPError as exc:
            status = int(exc.code)
            hdrs = dict(exc.headers.items()) if exc.headers else {}
            ct = (hdrs.get("Content-Type") or hdrs.get("content-type") or "").split(";", 1)[0].strip() or None
            ce = hdrs.get("Content-Encoding") or hdrs.get("content-encoding")
            try:
                snippet = _decode_bounded_response(exc.read(2048), ce, 2048)
            except (OSError, ValueError):
                snippet = ""
            if status in {404, 410}:
                return HttpFetchOutcome(
                    url=exc.geturl() or url,
                    http_status=status,
                    fetch_outcome="not_found",
                    content_type=ct,
                    body=None,
                )
            if _is_waf_challenge(status, hdrs, snippet):
                return HttpFetchOutcome(
                    url=exc.geturl() or url,
                    http_status=status,
                    fetch_outcome="waf_blocked",
                    content_type=ct,
                    body=None,
                    error_detail=f"http_{status}",
                )
            last_err = HttpFetchOutcome(
                url=exc.geturl() or url,
                http_status=status,
                fetch_outcome="fetch_error",
                content_type=ct,
                body=None,
                error_detail=f"http_{status}",
            )
            if idx == 0 and status >= 500:
                continue
            return last_err
        except (OSError, urllib.error.URLError, ValueError, ssl.SSLError, TimeoutError) as exc:
            last_err = HttpFetchOutcome(
                url=url,
                http_status=None,
                fetch_outcome="fetch_error",
                content_type=None,
                body=None,
                error_detail=f"{type(exc).__name__}",
            )
            continue

    return last_err or HttpFetchOutcome(
        url=f"https://{clean_domain}{path}",
        http_status=None,
        fetch_outcome="fetch_error",
        content_type=None,
        body=None,
        error_detail="unreachable",
    )


def audit_single_domain(
    domain: str,
    *,
    stratum: str = "ad_hoc",
    vertical_group: str = "general",
    industry_slug: str = "general",
    role: str = "vendor",
    timeout_s: float = DEFAULT_TIMEOUT_S,
    benchmark_citations_total: int | None = None,
    benchmark_engines_cited: list[str] | None = None,
    benchmark_source_category: str | None = None,
) -> DomainAuditRecord:
    """Audit ``/robots.txt``, ``/llms.txt``, and ``/llms-full.txt`` for one public domain."""
    clean_domain = validate_public_domain(domain)
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    rob_res = fetch_public_text(clean_domain, "/robots.txt", timeout_s=timeout_s)
    robots_audit: RobotsAuditResult = audit_robots_text(
        clean_domain,
        rob_res.body,
        url=rob_res.url,
        http_status=rob_res.http_status,
        fetch_outcome=rob_res.fetch_outcome,
        content_type=rob_res.content_type,
        error_detail=rob_res.error_detail,
    )

    llms_res = fetch_public_text(clean_domain, "/llms.txt", timeout_s=timeout_s)
    llms_audit: LlmsTxtValidationResult = validate_llms_txt_content(
        clean_domain,
        llms_res.body,
        endpoint="/llms.txt",
        url=llms_res.url,
        http_status=llms_res.http_status,
        fetch_outcome=llms_res.fetch_outcome,
        content_type=llms_res.content_type,
        error_detail=llms_res.error_detail,
    )

    llms_full_res = fetch_public_text(clean_domain, "/llms-full.txt", timeout_s=timeout_s)
    llms_full_audit: LlmsTxtValidationResult = validate_llms_txt_content(
        clean_domain,
        llms_full_res.body,
        endpoint="/llms-full.txt",
        url=llms_full_res.url,
        http_status=llms_full_res.http_status,
        fetch_outcome=llms_full_res.fetch_outcome,
        content_type=llms_full_res.content_type,
        error_detail=llms_full_res.error_detail,
    )

    return DomainAuditRecord(
        domain=clean_domain,
        stratum=stratum,
        vertical_group=vertical_group,
        industry_slug=industry_slug,
        role=role,
        captured_at_utc=ts,
        robots=robots_audit,
        llms_txt=llms_audit,
        llms_full_txt=llms_full_audit,
        benchmark_citations_total=benchmark_citations_total,
        benchmark_engines_cited=list(benchmark_engines_cited or []),
        benchmark_source_category=benchmark_source_category,
    )


def audit_domain_corpus(
    entries: list[dict[str, Any]],
    *,
    max_workers: int = 8,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> list[DomainAuditRecord]:
    """Audit a pre-registered corpus of public domains with polite bounded concurrency."""
    results_by_domain: dict[str, DomainAuditRecord] = {}

    def _run_one(entry: dict[str, Any]) -> DomainAuditRecord:
        return audit_single_domain(
            entry["domain"],
            stratum=entry.get("stratum", "corpus"),
            vertical_group=entry.get("vertical_group", "general"),
            industry_slug=entry.get("industry_slug", "general"),
            role=entry.get("role", "vendor"),
            timeout_s=timeout_s,
            benchmark_citations_total=entry.get("benchmark_citations_total"),
            benchmark_engines_cited=entry.get("benchmark_engines_cited"),
            benchmark_source_category=entry.get("benchmark_source_category"),
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = [pool.submit(_run_one, e) for e in entries]
        for fut in concurrent.futures.as_completed(futs):
            rec = fut.result()
            results_by_domain[rec.domain] = rec

    ordered: list[DomainAuditRecord] = []
    for entry in entries:
        d = normalize_root_domain(entry["domain"])
        if d in results_by_domain:
            ordered.append(results_by_domain[d])
    return ordered
