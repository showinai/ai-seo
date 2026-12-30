"""Unit tests for SSRF-safe public domain validation, bounded decompression, and mocked live_auditor flows."""

from __future__ import annotations

import gzip
import ipaddress
import socket
import zlib
from unittest.mock import patch

import pytest

from ai_seo.live_auditor import (
    HttpFetchOutcome,
    _assert_public_dns,
    _decode_bounded_response,
    _is_forbidden_ssrf_ip,
    _is_waf_challenge,
    audit_domain_corpus,
    audit_single_domain,
    validate_public_domain,
)


@pytest.mark.parametrize(
    "bad",
    [
        "127.0.0.1",
        "172.16.0.10",
        "10.0.0.5",
        "::1",
        "localhost",
        "service.internal",
        "host.lan",
        "not a domain",
        "",
    ],
)
def test_validate_public_domain_rejects_private_and_invalid_hosts(bad: str) -> None:
    with pytest.raises(ValueError):
        validate_public_domain(bad)


def test_validate_public_domain_accepts_normalized_public_domains() -> None:
    assert validate_public_domain("https://www.Klaviyo.com/path") == "klaviyo.com"
    assert validate_public_domain("docs.stripe.com") == "docs.stripe.com"


@pytest.mark.parametrize(
    "ip_str",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.1",
        "172.31.255.1",
        "169.254.169.254",
        "100.64.0.1",
        "::1",
        "fc00::1",
        "fe80::1",
        "::ffff:127.0.0.1",
    ],
)
def test_ssrf_ip_guard_blocks_all_local_private_and_metadata_ranges(ip_str: str) -> None:
    assert _is_forbidden_ssrf_ip(ipaddress.ip_address(ip_str)) is True


def test_assert_public_dns_handles_teredo_stub_paired_with_global_ipv4() -> None:
    # Public IPv4 + Teredo stub 2001::1 passes (has global IP, zero private/local IPs)
    mixed = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2001::1", 443, 0, 0)),
    ]
    with patch("socket.getaddrinfo", return_value=mixed):
        _assert_public_dns("example.com")

    # Teredo-only without any globally routable IP is rejected
    teredo_only = [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2001::1", 443, 0, 0))]
    with patch("socket.getaddrinfo", return_value=teredo_only), pytest.raises(ValueError):
        _assert_public_dns("teredo-only.example")

    # Private IP alongside public IP is rejected
    private_mixed = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443)),
    ]
    with patch("socket.getaddrinfo", return_value=private_mixed), pytest.raises(ValueError):
        _assert_public_dns("rebind.example")


def test_decode_bounded_response_gzip_deflate_and_truncated_stream() -> None:
    lines = [f"Disallow: /section-{i:04d}/token-{(i * 7919) % 100003}/" for i in range(200)]
    plain = "\ufeffUser-agent: GPTBot\nDisallow: /\n" + "\n".join(lines) + "\n"
    gz = gzip.compress(plain.encode("utf-8"))
    decoded = _decode_bounded_response(gz, "gzip", 512_000)
    assert decoded.startswith("User-agent: GPTBot")
    assert "/section-0199/" in decoded

    # Truncated gzip stream should decompress cleanly within budget without raising EOFError
    truncated_gz = gz[: len(gz) // 2]
    decoded_trunc = _decode_bounded_response(truncated_gz, "gzip", 128)
    assert decoded_trunc.startswith("User-agent: GPTBot")
    assert len(decoded_trunc.encode("utf-8")) <= 128

    # Deflate stream
    defl = zlib.compress(b"# Deflate Title\n\n> Summary\n")
    assert _decode_bounded_response(defl, "deflate", 1024).startswith("# Deflate Title")


def test_waf_challenge_detector() -> None:
    assert _is_waf_challenge(403, {}, "") is True
    assert _is_waf_challenge(429, {}, "") is True
    assert _is_waf_challenge(503, {"Server": "cloudflare"}, "Just a moment...") is True
    assert _is_waf_challenge(200, {"cf-mitigated": "challenge"}, "") is True
    assert _is_waf_challenge(200, {"Content-Type": "text/plain"}, "User-agent: *") is False


def test_audit_single_domain_and_corpus_mocked() -> None:
    def fake_fetch(domain: str, path: str, timeout_s: float = 10.0) -> HttpFetchOutcome:
        if path == "/robots.txt":
            return HttpFetchOutcome(
                url=f"https://{domain}/robots.txt",
                http_status=200,
                fetch_outcome="ok",
                content_type="text/plain",
                body="User-agent: GPTBot\nDisallow: /\nUser-agent: *\nAllow: /\n",
            )
        if path == "/llms.txt":
            return HttpFetchOutcome(
                url=f"https://{domain}/llms.txt",
                http_status=200,
                fetch_outcome="ok",
                content_type="text/markdown",
                body="# Example\n\n> Summary\n\n## Docs\n- [API](https://example.com/api)\n",
            )
        return HttpFetchOutcome(
            url=f"https://{domain}/llms-full.txt",
            http_status=404,
            fetch_outcome="not_found",
            content_type="text/plain",
            body=None,
        )

    with patch("ai_seo.live_auditor.fetch_public_text", side_effect=fake_fetch):
        rec = audit_single_domain("example.com", stratum="test", role="saas_vendor")
        assert rec.robots.policy_archetype == "selective_search_only"
        assert rec.llms_txt.grade == "strict_pass"
        assert rec.llms_full_txt.grade == "absent_404"

        corpus = audit_domain_corpus(
            [
                {"domain": "example.com", "role": "saas_vendor"},
                {"domain": "second.example", "role": "cited_third_party"},
            ],
            max_workers=2,
        )
        assert [c.domain for c in corpus] == ["example.com", "second.example"]
