"""Command-line interface for ai-seo."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ai_seo import __version__
from ai_seo.live_auditor import audit_single_domain, fetch_public_text, validate_public_domain
from ai_seo.llms_txt_validator import validate_llms_txt_content
from ai_seo.paper_reproducer import reproduce_paper_artifacts


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-seo",
        description=(
            "Open-source AI SEO / GEO / AEO evaluation toolkit for AI search visibility, "
            "4-engine brand citation tracking, AI crawler robots.txt auditing, and llms.txt validation "
            "(ShowInAI Research)."
        ),
    )
    parser.add_argument("--version", action="version", version=f"ai-seo {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_dom = sub.add_parser(
        "audit",
        aliases=["audit-domain"],
        help="Audit a public domain's robots.txt (14 AI bots), /llms.txt, and /llms-full.txt.",
    )
    p_dom.add_argument("domain", help="Public domain name (e.g., klaviyo.com)")
    p_dom.add_argument("--timeout", type=float, default=10.0, help="HTTP request timeout in seconds")

    p_llms = sub.add_parser(
        "llms-txt",
        aliases=["validate-llms-txt"],
        help="Validate a local file or live domain's /llms.txt against the llmstxt.org specification.",
    )
    group = p_llms.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", type=Path, help="Local llms.txt file to validate offline")
    group.add_argument("--domain", help="Live public domain to fetch /llms.txt from")
    p_llms.add_argument("--endpoint", default="/llms.txt", choices=["/llms.txt", "/llms-full.txt"])
    p_llms.add_argument("--timeout", type=float, default=10.0)

    p_rep = sub.add_parser(
        "reproduce",
        aliases=["reproduce-paper"],
        help="Deterministically reproduce all paper statistics and Markdown tables from dataset snapshots.",
    )
    p_rep.add_argument("--citation-data", type=Path, required=True, help="Path to 4-engine citation benchmark JSON")
    p_rep.add_argument("--audit-data", type=Path, required=True, help="Path to live AI crawler & llms.txt audit JSON")
    p_rep.add_argument("--out-json", type=Path, default=None, help="Output path for reproduce_results.json")
    p_rep.add_argument("--out-md", type=Path, default=None, help="Output path for paper_tables.md")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command in {"audit", "audit-domain"}:
        rec = audit_single_domain(args.domain, timeout_s=args.timeout)
        print(json.dumps(rec.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.command in {"llms-txt", "validate-llms-txt"}:
        if args.file is not None:
            content = args.file.read_text(encoding="utf-8-sig")
            res = validate_llms_txt_content("local", content, endpoint=args.endpoint, url=str(args.file))
        else:
            clean = validate_public_domain(args.domain)
            fetched = fetch_public_text(clean, args.endpoint, timeout_s=args.timeout)
            res = validate_llms_txt_content(
                clean,
                fetched.body,
                endpoint=args.endpoint,
                url=fetched.url,
                http_status=fetched.http_status,
                fetch_outcome=fetched.fetch_outcome,
                content_type=fetched.content_type,
                error_detail=fetched.error_detail,
            )
        print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
        return 0 if res.spec_compliant is True else 1

    if args.command in {"reproduce", "reproduce-paper"}:
        results = reproduce_paper_artifacts(
            args.citation_data,
            args.audit_data,
            out_json_path=args.out_json,
            out_md_path=args.out_md,
        )
        summary = {
            "status": "ok",
            "total_evaluations": results["four_engine_citation_benchmark"]["overall"]["total_evaluations"],
            "total_citations": results["four_engine_citation_benchmark"]["overall"]["total_citations"],
            "domains_audited": results["live_ai_crawler_and_llms_audit"]["corpus_summary"]["total_domains_audited"],
            "robots_verifiable": results["live_ai_crawler_and_llms_audit"]["corpus_summary"]["robots_verifiable_domains"],
            "llms_txt_valid": results["live_ai_crawler_and_llms_audit"]["corpus_summary"]["llms_txt_valid_count"],
            "out_json": str(args.out_json) if args.out_json else None,
            "out_md": str(args.out_md) if args.out_md else None,
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
