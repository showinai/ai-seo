"""End-to-end tests for CLI commands and deterministic paper reproduction."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from ai_seo.cli import main
from ai_seo.live_auditor import HttpFetchOutcome
from ai_seo.paper_reproducer import reproduce_paper_artifacts

PKG_ROOT = Path(__file__).resolve().parents[1]
CIT_DATA = PKG_ROOT / "data" / "email_marketing_4engine_2026_12.json"
AUD_DATA = PKG_ROOT / "data" / "live_ai_crawler_llms_audit_2026_12.json"


def test_cli_llms_txt_offline_pass_and_fail(tmp_path: Path, capsys) -> None:
    good = tmp_path / "llms.txt"
    good.write_text("\ufeff# Good Site\n\n> Summary\n\n## Docs\n- [Home](https://good.example/)\n", encoding="utf-8")
    rc = main(["llms-txt", "--file", str(good)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["grade"] == "strict_pass"

    bad = tmp_path / "bad.txt"
    bad.write_text("<!DOCTYPE html><html><body>Not found</body></html>", encoding="utf-8")
    rc_bad = main(["llms-txt", "--file", str(bad)])
    assert rc_bad == 1
    out_bad = json.loads(capsys.readouterr().out)
    assert out_bad["grade"] == "soft_404_html"


def test_cli_audit_and_live_llms_txt_mocked(capsys) -> None:
    def fake_fetch(domain: str, path: str, timeout_s: float = 10.0) -> HttpFetchOutcome:
        if path == "/llms.txt":
            return HttpFetchOutcome(
                url=f"https://{domain}/llms.txt",
                http_status=200,
                fetch_outcome="ok",
                content_type="text/markdown",
                body="# Live Site\n\n> Live summary\n\n## Docs\n- [Home](https://example.com/)\n",
            )
        return HttpFetchOutcome(
            url=f"https://{domain}{path}",
            http_status=404,
            fetch_outcome="not_found",
            content_type="text/plain",
            body=None,
        )

    with patch("ai_seo.live_auditor.fetch_public_text", side_effect=fake_fetch):
        rc = main(["audit", "example.com"])
        assert rc == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["domain"] == "example.com"
        assert payload["robots"]["policy_archetype"] == "no_robots_txt"

    with patch("ai_seo.cli.fetch_public_text", side_effect=fake_fetch):
        rc_live = main(["llms-txt", "--domain", "example.com"])
        assert rc_live == 0
        out_live = json.loads(capsys.readouterr().out)
        assert out_live["grade"] == "strict_pass"


def test_reproduce_paper_is_deterministic_on_real_datasets(tmp_path: Path, capsys) -> None:
    assert CIT_DATA.exists(), "Missing citation dataset"
    assert AUD_DATA.exists(), "Missing live audit dataset"

    out_json = tmp_path / "reproduce_results.json"
    out_md = tmp_path / "paper_tables.md"

    rc = main([
        "reproduce",
        "--citation-data",
        str(CIT_DATA),
        "--audit-data",
        str(AUD_DATA),
        "--out-json",
        str(out_json),
        "--out-md",
        str(out_md),
    ])
    assert rc == 0
    cli_out = json.loads(capsys.readouterr().out)
    assert cli_out["total_evaluations"] == 52
    assert cli_out["total_citations"] == 331
    assert cli_out["domains_audited"] >= 90

    # Re-run programmatically and assert byte-for-byte determinism + Round 1 statistical invariants
    out_json2 = tmp_path / "reproduce_results_2.json"
    out_md2 = tmp_path / "paper_tables_2.md"
    res = reproduce_paper_artifacts(CIT_DATA, AUD_DATA, out_json_path=out_json2, out_md_path=out_md2)
    assert out_json.read_text(encoding="utf-8") == out_json2.read_text(encoding="utf-8")
    assert out_md.read_text(encoding="utf-8") == out_md2.read_text(encoding="utf-8")

    # Verify definitional separation (42 triggered vs 38 URL-grounded) & catalog reconciliation
    ov = res["four_engine_citation_benchmark"]["overall"]
    assert ov["active_triggered_evaluations"] == 42
    assert ov["url_grounded_evaluations"] == 38
    assert ov["top5_truncation_audit"]["truncated_active_responses"] == 14
    assert ov["top5_truncation_audit"]["catalog_only_engine_links"] == [
        {"root_domain": "nervecentral.com", "engine": "perplexity"}
    ]

    # Verify exact combinatorial/permutation p-values, 19-test Holm, 3P-only sensitivity & Gemini 8/8
    mt = res["multiple_testing_holm_bonferroni"]
    assert mt["global_19_tests_count"] == 19
    assert abs(mt["llms_subgroup_4_holm_p_values"]["t5_fisher_authorities_vs_cited3p_llms"] - 0.07) < 1e-4

    jl = res["live_ai_crawler_and_llms_audit"]["benchmark_joint_linkage"]
    assert jl["spearman_citations_vs_search_bots_allowed"]["exact_p_value"] == 1.0
    assert jl["mann_whitney_citations_llms_present_vs_absent"]["p_value_method"] == "exact_combinatorial_midrank"
    assert jl["mann_whitney_citations_llms_present_vs_absent"]["median_citations_with_llms"] == 2.0
    assert jl["third_party_only_sensitivity"]["n_llms_verifiable"] == 33
    cbot = jl["cited_domain_bot_allow_rates"]
    assert cbot["gemini_cited_verifiable"] == 8
    assert cbot["gemini_cited_google_extended_allow_pct"] == 100.0
    assert cbot["perplexity_cited_perplexitybot_blocked_domains"] == ["pcmag.com"]
