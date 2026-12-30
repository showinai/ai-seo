"""Deterministic llmstxt.org Markdown specification validator.

Detects soft-404 HTML SPA fallbacks masquerading as HTTP 200 on ``/llms.txt``
and ``/llms-full.txt``, and validates H1 title, blockquote summary, H2 sections,
and structured Markdown link lists per https://llmstxt.org/.
"""

from __future__ import annotations

import re

from ai_seo.models import LlmsTxtGrade, LlmsTxtValidationResult

_H1_RE = re.compile(r"^#\s+(.+?)\s*$")
_H2_RE = re.compile(r"^##\s+(.+?)\s*$")
_BLOCKQUOTE_RE = re.compile(r"^>\s*\S")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_HTML_SIGNATURES = (
    "<!doctype html",
    "<html",
    "<head",
    "<body",
    "<?xml",
    "<script",
    "<meta ",
)


def is_html_payload(text: str, content_type: str | None = None) -> bool:
    """Return True if an HTTP 200 payload is actually HTML/XML (soft-404 trap)."""
    ct = (content_type or "").lower()
    if "text/html" in ct or "application/xhtml" in ct:
        return True
    stripped = text.lstrip()
    head = stripped[:400].lower()
    if any(head.startswith(sig) for sig in _HTML_SIGNATURES):
        return True
    return bool("<html" in head and "</html>" in text[-1000:].lower())


def validate_llms_txt_content(
    domain: str,
    content: str | None,
    *,
    endpoint: str = "/llms.txt",
    url: str | None = None,
    http_status: int | None = 200,
    fetch_outcome: str = "ok",
    content_type: str | None = "text/markdown",
    error_detail: str | None = None,
) -> LlmsTxtValidationResult:
    """Validate raw ``/llms.txt`` or ``/llms-full.txt`` payload against llmstxt.org spec."""
    canonical_url = url or f"https://{domain}{endpoint}"

    if fetch_outcome in {"waf_blocked", "fetch_error"}:
        grade = LlmsTxtGrade.WAF_BLOCKED if fetch_outcome == "waf_blocked" else LlmsTxtGrade.FETCH_ERROR
        return LlmsTxtValidationResult(
            domain=domain,
            endpoint=endpoint,
            url=canonical_url,
            http_status=http_status,
            fetch_outcome=fetch_outcome,
            content_type=content_type,
            grade=grade.value,
            spec_compliant=None,
            is_soft_404_html=False,
            has_h1_title=False,
            h1_title=None,
            has_blockquote_summary=False,
            h2_section_count=0,
            markdown_link_count=0,
            valid_https_link_count=0,
            has_optional_section=False,
            byte_length=0,
            line_count=0,
            estimated_tokens=0,
            error_detail=error_detail,
        )

    if content is not None:
        content = content.lstrip("\ufeff")
    if fetch_outcome == "not_found" or content is None or not content.strip():
        return LlmsTxtValidationResult(
            domain=domain,
            endpoint=endpoint,
            url=canonical_url,
            http_status=http_status,
            fetch_outcome="not_found",
            content_type=content_type,
            grade=LlmsTxtGrade.ABSENT_404.value,
            spec_compliant=False,
            is_soft_404_html=False,
            has_h1_title=False,
            h1_title=None,
            has_blockquote_summary=False,
            h2_section_count=0,
            markdown_link_count=0,
            valid_https_link_count=0,
            has_optional_section=False,
            byte_length=0,
            line_count=0,
            estimated_tokens=0,
            error_detail=error_detail,
        )

    byte_len = len(content.encode("utf-8"))
    lines = content.splitlines()
    est_tokens = max(1, round(len(content) / 4))

    if is_html_payload(content, content_type=content_type):
        return LlmsTxtValidationResult(
            domain=domain,
            endpoint=endpoint,
            url=canonical_url,
            http_status=http_status,
            fetch_outcome="ok",
            content_type=content_type,
            grade=LlmsTxtGrade.SOFT_404_HTML.value,
            spec_compliant=False,
            is_soft_404_html=True,
            has_h1_title=False,
            h1_title=None,
            has_blockquote_summary=False,
            h2_section_count=0,
            markdown_link_count=0,
            valid_https_link_count=0,
            has_optional_section=False,
            byte_length=byte_len,
            line_count=len(lines),
            estimated_tokens=est_tokens,
            error_detail="HTTP 200 returned HTML instead of Markdown/plain-text llms.txt",
        )

    h1_title: str | None = None
    has_blockquote = False
    h2_count = 0
    has_optional = False
    in_code_fence = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence:
            continue
        if h1_title is None:
            m1 = _H1_RE.match(stripped)
            if m1:
                h1_title = m1.group(1).strip()
                continue
        if _BLOCKQUOTE_RE.match(stripped):
            has_blockquote = True
        m2 = _H2_RE.match(stripped)
        if m2:
            h2_count += 1
            if m2.group(1).strip().lower() == "optional":
                has_optional = True

    md_links = _MD_LINK_RE.findall(content)
    valid_https_links = sum(1 for _, href in md_links if href.startswith(("https://", "http://", "/")))
    has_h1 = h1_title is not None

    # /llms-full.txt often embeds full Markdown docs without requiring an external link list.
    is_full_file = endpoint.endswith("llms-full.txt")
    if has_h1 and has_blockquote and (h2_count >= 1) and (len(md_links) >= 1 or is_full_file):
        grade = LlmsTxtGrade.STRICT_PASS
        compliant = True
    elif has_h1 and (len(md_links) >= 1 or (is_full_file and len(content) >= 200)):
        grade = LlmsTxtGrade.MINIMAL_PASS
        compliant = True
    else:
        grade = LlmsTxtGrade.NON_COMPLIANT_TEXT
        compliant = False

    return LlmsTxtValidationResult(
        domain=domain,
        endpoint=endpoint,
        url=canonical_url,
        http_status=http_status,
        fetch_outcome="ok",
        content_type=content_type,
        grade=grade.value,
        spec_compliant=compliant,
        is_soft_404_html=False,
        has_h1_title=has_h1,
        h1_title=h1_title,
        has_blockquote_summary=has_blockquote,
        h2_section_count=h2_count,
        markdown_link_count=len(md_links),
        valid_https_link_count=valid_https_links,
        has_optional_section=has_optional,
        byte_length=byte_len,
        line_count=len(lines),
        estimated_tokens=est_tokens,
        error_detail=error_detail,
    )
