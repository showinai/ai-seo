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

    # Re-run programmatically and assert byte-for-byte determinism
    out_json2 = tmp_path / "reproduce_results_2.json"
    out_md2 = tmp_path / "paper_tables_2.md"
    reproduce_paper_artifacts(CIT_DATA, AUD_DATA, out_json_path=out_json2, out_md_path=out_md2)
    assert out_json.read_text(encoding="utf-8") == out_json2.read_text(encoding="utf-8")
    assert out_md.read_text(encoding="utf-8") == out_md2.read_text(encoding="utf-8")
