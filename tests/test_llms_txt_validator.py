"""Unit tests for llmstxt.org Markdown specification validation and soft-404 detection."""

from __future__ import annotations

from ai_seo.llms_txt_validator import is_html_payload, validate_llms_txt_content
from ai_seo.models import LlmsTxtGrade


def test_strict_pass_valid_llms_txt() -> None:
    doc = """# Acme Platform

> Acme Platform provides cloud analytics and API tooling for engineering teams.

## Documentation

- [Quickstart](https://acme.example/docs/quickstart): Get started in 5 minutes
- [API Reference](https://acme.example/docs/api): Full REST schema

## Optional

- [Changelog](https://acme.example/changelog): Product release history
"""
    res = validate_llms_txt_content("acme.example", doc)
    assert res.grade == LlmsTxtGrade.STRICT_PASS.value
    assert res.spec_compliant is True
    assert res.is_soft_404_html is False
    assert res.has_h1_title is True
    assert res.h1_title == "Acme Platform"
    assert res.has_blockquote_summary is True
    assert res.h2_section_count == 2
    assert res.markdown_link_count == 3
    assert res.valid_https_link_count == 3
    assert res.has_optional_section is True
    assert res.estimated_tokens > 20


def test_minimal_pass_and_llms_full_txt() -> None:
    minimal = "# Beta Docs\n\n- [Guide](https://beta.example/guide)\n"
    res = validate_llms_txt_content("beta.example", minimal)
    assert res.grade == LlmsTxtGrade.MINIMAL_PASS.value
    assert res.spec_compliant is True

    full_doc = "# Beta Complete Reference\n\n" + ("Detailed API specification paragraph. " * 15)
    res_full = validate_llms_txt_content("beta.example", full_doc, endpoint="/llms-full.txt")
    assert res_full.grade == LlmsTxtGrade.MINIMAL_PASS.value
    assert res_full.spec_compliant is True


def test_soft_404_html_trap_rejected_even_on_http_200() -> None:
    spa_html = "<!DOCTYPE html><html lang='en'><head><title>App</title></head><body><div id='root'></div></body></html>"
    assert is_html_payload(spa_html, content_type="text/plain") is True
    res = validate_llms_txt_content("spa.example", spa_html, http_status=200, content_type="text/html")
    assert res.grade == LlmsTxtGrade.SOFT_404_HTML.value
    assert res.is_soft_404_html is True
    assert res.spec_compliant is False


def test_non_compliant_text_absent_waf_and_error() -> None:
    res_bad = validate_llms_txt_content("plain.example", "Just a plain paragraph with no headings or links.")
    assert res_bad.grade == LlmsTxtGrade.NON_COMPLIANT_TEXT.value
    assert res_bad.spec_compliant is False

    res_404 = validate_llms_txt_content("missing.example", None, http_status=404, fetch_outcome="not_found")
    assert res_404.grade == LlmsTxtGrade.ABSENT_404.value
    assert res_404.spec_compliant is False

    res_waf = validate_llms_txt_content("waf.example", None, http_status=403, fetch_outcome="waf_blocked")
    assert res_waf.grade == LlmsTxtGrade.WAF_BLOCKED.value
    assert res_waf.spec_compliant is None

    res_err = validate_llms_txt_content("err.example", None, http_status=None, fetch_outcome="fetch_error")
    assert res_err.grade == LlmsTxtGrade.FETCH_ERROR.value
    assert res_err.spec_compliant is None


def test_code_fences_do_not_falsely_trigger_h1_or_h2() -> None:
    doc = "```bash\n# comment inside bash fence\n## another comment\n```\nPlain text only."
    res = validate_llms_txt_content("fence.example", doc)
    assert res.has_h1_title is False
    assert res.h2_section_count == 0
    assert res.spec_compliant is False


def test_utf8_bom_prefix_in_llms_txt_still_passes_strict() -> None:
    bom_doc = "\ufeff# BOM Site\n\n> Summary with leading UTF-8 BOM.\n\n## Core\n- [Docs](https://bom.example/docs)\n"
    res = validate_llms_txt_content("bom.example", bom_doc)
    assert res.grade == LlmsTxtGrade.STRICT_PASS.value
    assert res.has_h1_title is True
    assert res.h1_title == "BOM Site"
    assert res.spec_compliant is True
