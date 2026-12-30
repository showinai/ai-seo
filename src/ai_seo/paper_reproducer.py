"""Deterministic paper table & statistical test reproducer for ai-seo.

Combines:
1. Four-engine live grounded AI citation benchmark dataset (N=52, 331 citations)
2. Live multi-vertical SaaS & cited-source robots.txt + /llms.txt audit corpus

Outputs machine-readable ``reproduce_results.json`` and camera-ready
``paper_tables.md`` with exact 1-decimal rates, 95% Wilson CIs, and exact
non-parametric hypothesis test p-values (100% Null-Honest).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai_seo.citation_metrics import (
    compute_four_engine_citation_metrics,
    fisher_exact_two_sided,
    mann_whitney_u_test,
    mcnemar_exact_two_sided,
    safe_pct,
    spearman_rank_correlation,
    wilson_ci_95,
)
from ai_seo.robots_ai_audit import AI_CRAWLERS

_TECHNICAL_SAAS_GROUPS = {"Developer & Cloud", "Data & AI", "Security & Compliance"}
_BUSINESS_SAAS_GROUPS = {"Sales & RevOps", "Marketing & Growth", "Commerce & Fintech", "Operations & HR", "Design & Collaboration"}


def _fmt_pct(val: float | None) -> str:
    return "N/A (null)" if val is None else f"{val:.1f}%"


def _fmt_p(val: float | None) -> str:
    if val is None:
        return "N/A"
    if val < 0.0001:
        return f"{val:.2e}"
    return f"{val:.4f}"


def compute_crawler_and_llms_statistics(audit_payload: dict[str, Any]) -> dict[str, Any]:
    """Compute exact aggregate statistics over the live robots.txt & /llms.txt audit corpus."""
    records: list[dict[str, Any]] = list(audit_payload.get("domains") or [])
    total_domains = len(records)

    # 1. Fetch outcomes & Policy archetypes
    robots_outcomes: dict[str, int] = {}
    archetypes: dict[str, int] = {}
    verifiable_robots: list[dict[str, Any]] = []
    for rec in records:
        rob = rec["robots"]
        fo = rob["fetch_outcome"]
        robots_outcomes[fo] = robots_outcomes.get(fo, 0) + 1
        arch = rob["policy_archetype"]
        archetypes[arch] = archetypes.get(arch, 0) + 1
        if fo in {"ok", "not_found"}:
            verifiable_robots.append(rec)

    v_n = len(verifiable_robots)

    # 2. Per-bot allow/disallow breakdown across all 14 AI crawlers (denominator = verifiable_robots)
    per_bot: list[dict[str, Any]] = []
    for spec in AI_CRAWLERS:
        allowed_n = 0
        explicit_disallow_n = 0
        wildcard_disallow_n = 0
        explicit_allow_n = 0
        for rec in verifiable_robots:
            dec = rec["robots"]["bot_decisions"][spec.name]
            if dec["allowed"] is True:
                allowed_n += 1
            if dec["status"] == "explicit_disallow":
                explicit_disallow_n += 1
            elif dec["status"] == "wildcard_disallow":
                wildcard_disallow_n += 1
            elif dec["status"] == "explicit_allow":
                explicit_allow_n += 1
        blocked_n = explicit_disallow_n + wildcard_disallow_n
        per_bot.append({
            "bot": spec.name,
            "operator": spec.operator,
            "category": spec.category.value,
            "verifiable_domains": v_n,
            "allowed_count": allowed_n,
            "blocked_count": blocked_n,
            "explicit_disallow_count": explicit_disallow_n,
            "wildcard_disallow_count": wildcard_disallow_n,
            "explicit_allow_count": explicit_allow_n,
            "allow_rate_pct": safe_pct(allowed_n, v_n),
            "block_rate_pct": safe_pct(blocked_n, v_n),
            "block_rate_ci95_pct": list(wilson_ci_95(blocked_n, v_n)),
        })

    # 3. Paired McNemar tests: Search Grounding Bot vs Training Bot from same/comparable operator
    paired_mcnemar: dict[str, dict[str, Any]] = {}
    for search_bot, train_bot in (
        ("OAI-SearchBot", "GPTBot"),
        ("ChatGPT-User", "GPTBot"),
        ("Claude-SearchBot", "ClaudeBot"),
        ("Claude-User", "ClaudeBot"),
        ("PerplexityBot", "CCBot"),
        ("PerplexityBot", "GPTBot"),
    ):
        search_allowed_train_blocked = 0
        search_blocked_train_allowed = 0
        both_allowed = 0
        both_blocked = 0
        for rec in verifiable_robots:
            sa = rec["robots"]["bot_decisions"][search_bot]["allowed"] is True
            ta = rec["robots"]["bot_decisions"][train_bot]["allowed"] is True
            if sa and not ta:
                search_allowed_train_blocked += 1
            elif not sa and ta:
                search_blocked_train_allowed += 1
            elif sa and ta:
                both_allowed += 1
            else:
                both_blocked += 1
        test = mcnemar_exact_two_sided(search_allowed_train_blocked, search_blocked_train_allowed)
        paired_mcnemar[f"{search_bot}_vs_{train_bot}"] = {
            "search_bot": search_bot,
            "training_bot": train_bot,
            "n_verifiable": v_n,
            "both_allowed": both_allowed,
            "both_blocked": both_blocked,
            "search_allowed_training_blocked": search_allowed_train_blocked,
            "search_blocked_training_allowed": search_blocked_train_allowed,
            "p_value": test["p_value"],
        }

    # 4. /llms.txt & /llms-full.txt adoption, spec compliance, and soft-404 HTML traps
    llms_grades: dict[str, int] = {}
    llms_full_grades: dict[str, int] = {}
    llms_verifiable: list[dict[str, Any]] = []
    llms_full_verifiable: list[dict[str, Any]] = []
    llms_http200_total = 0
    llms_soft404_count = 0

    for rec in records:
        lt = rec["llms_txt"]
        lf = rec["llms_full_txt"]
        llms_grades[lt["grade"]] = llms_grades.get(lt["grade"], 0) + 1
        llms_full_grades[lf["grade"]] = llms_full_grades.get(lf["grade"], 0) + 1
        if lt["http_status"] == 200:
            llms_http200_total += 1
            if lt["is_soft_404_html"]:
                llms_soft404_count += 1
        if lt["spec_compliant"] is not None:
            llms_verifiable.append(rec)
        if lf["spec_compliant"] is not None:
            llms_full_verifiable.append(rec)

    llms_valid_n = sum(1 for r in llms_verifiable if r["llms_txt"]["spec_compliant"] is True)
    llms_strict_n = sum(1 for r in llms_verifiable if r["llms_txt"]["grade"] == "strict_pass")
    llms_full_valid_n = sum(1 for r in llms_full_verifiable if r["llms_full_txt"]["spec_compliant"] is True)

    # 5. Breakdown by Role (saas_vendor vs cited_third_party vs major_authority)
    by_role: dict[str, dict[str, Any]] = {}
    for role in ("saas_vendor", "cited_third_party", "major_authority"):
        subset = [r for r in records if r["role"] == role]
        sub_rob = [r for r in subset if r["robots"]["fetch_outcome"] in {"ok", "not_found"}]
        sub_llms = [r for r in subset if r["llms_txt"]["spec_compliant"] is not None]
        gpt_blocked = sum(1 for r in sub_rob if r["robots"]["bot_decisions"]["GPTBot"]["allowed"] is False)
        oai_search_blocked = sum(1 for r in sub_rob if r["robots"]["bot_decisions"]["OAI-SearchBot"]["allowed"] is False)
        perp_blocked = sum(1 for r in sub_rob if r["robots"]["bot_decisions"]["PerplexityBot"]["allowed"] is False)
        selective_n = sum(1 for r in sub_rob if r["robots"]["policy_archetype"] == "selective_search_only")
        llms_ok = sum(1 for r in sub_llms if r["llms_txt"]["spec_compliant"] is True)
        soft404_n = sum(1 for r in subset if r["llms_txt"]["is_soft_404_html"])
        waf_n = sum(1 for r in subset if r["robots"]["fetch_outcome"] == "waf_blocked")
        by_role[role] = {
            "total_domains": len(subset),
            "robots_verifiable": len(sub_rob),
            "robots_waf_blocked": waf_n,
            "gptbot_blocked_count": gpt_blocked,
            "gptbot_block_rate_pct": safe_pct(gpt_blocked, len(sub_rob)),
            "oai_searchbot_blocked_count": oai_search_blocked,
            "oai_searchbot_block_rate_pct": safe_pct(oai_search_blocked, len(sub_rob)),
            "perplexitybot_blocked_count": perp_blocked,
            "perplexitybot_block_rate_pct": safe_pct(perp_blocked, len(sub_rob)),
            "selective_search_only_count": selective_n,
            "selective_search_only_pct": safe_pct(selective_n, len(sub_rob)),
            "llms_verifiable": len(sub_llms),
            "llms_valid_count": llms_ok,
            "llms_adoption_pct": safe_pct(llms_ok, len(sub_llms)),
            "llms_adoption_ci95_pct": list(wilson_ci_95(llms_ok, len(sub_llms))),
            "llms_soft_404_html_count": soft404_n,
        }

    # 6. Breakdown by SaaS Category Group + Fisher test (Technical SaaS vs Business SaaS llms.txt adoption)
    by_vertical_group: list[dict[str, Any]] = []
    seen_groups = sorted({r["vertical_group"] for r in records if r["role"] == "saas_vendor"})
    for vg in seen_groups:
        sub = [r for r in records if r["role"] == "saas_vendor" and r["vertical_group"] == vg]
        sub_rob = [r for r in sub if r["robots"]["fetch_outcome"] in {"ok", "not_found"}]
        sub_llms = [r for r in sub if r["llms_txt"]["spec_compliant"] is not None]
        llms_ok = sum(1 for r in sub_llms if r["llms_txt"]["spec_compliant"] is True)
        gpt_blk = sum(1 for r in sub_rob if r["robots"]["bot_decisions"]["GPTBot"]["allowed"] is False)
        sel_n = sum(1 for r in sub_rob if r["robots"]["policy_archetype"] == "selective_search_only")
        by_vertical_group.append({
            "vertical_group": vg,
            "is_technical_saas": vg in _TECHNICAL_SAAS_GROUPS,
            "total_domains": len(sub),
            "robots_verifiable": len(sub_rob),
            "gptbot_block_rate_pct": safe_pct(gpt_blk, len(sub_rob)),
            "selective_search_only_pct": safe_pct(sel_n, len(sub_rob)),
            "llms_verifiable": len(sub_llms),
            "llms_valid_count": llms_ok,
            "llms_adoption_pct": safe_pct(llms_ok, len(sub_llms)),
        })

    tech_llms = [r for r in llms_verifiable if r["role"] == "saas_vendor" and r["vertical_group"] in _TECHNICAL_SAAS_GROUPS]
    biz_llms = [r for r in llms_verifiable if r["role"] == "saas_vendor" and r["vertical_group"] in _BUSINESS_SAAS_GROUPS]
    tech_yes = sum(1 for r in tech_llms if r["llms_txt"]["spec_compliant"] is True)
    biz_yes = sum(1 for r in biz_llms if r["llms_txt"]["spec_compliant"] is True)
    tech_vs_biz_llms_fisher = fisher_exact_two_sided(tech_yes, len(tech_llms) - tech_yes, biz_yes, len(biz_llms) - biz_yes)

    saas_llms = [r for r in llms_verifiable if r["role"] == "saas_vendor"]
    pub_llms = [r for r in llms_verifiable if r["role"] in {"cited_third_party", "major_authority"}]
    cited3p_llms = [r for r in llms_verifiable if r["role"] == "cited_third_party"]
    auth_llms = [r for r in llms_verifiable if r["role"] == "major_authority"]
    saas_yes = sum(1 for r in saas_llms if r["llms_txt"]["spec_compliant"] is True)
    pub_yes = sum(1 for r in pub_llms if r["llms_txt"]["spec_compliant"] is True)
    cited3p_yes = sum(1 for r in cited3p_llms if r["llms_txt"]["spec_compliant"] is True)
    auth_yes = sum(1 for r in auth_llms if r["llms_txt"]["spec_compliant"] is True)
    saas_vs_pub_llms_fisher = fisher_exact_two_sided(saas_yes, len(saas_llms) - saas_yes, pub_yes, len(pub_llms) - pub_yes)
    auth_vs_saas_llms_fisher = fisher_exact_two_sided(auth_yes, len(auth_llms) - auth_yes, saas_yes, len(saas_llms) - saas_yes)
    auth_vs_cited3p_llms_fisher = fisher_exact_two_sided(auth_yes, len(auth_llms) - auth_yes, cited3p_yes, len(cited3p_llms) - cited3p_yes)

    saas_rob = [r for r in verifiable_robots if r["role"] == "saas_vendor"]
    auth_rob = [r for r in verifiable_robots if r["role"] == "major_authority"]
    saas_gpt_blk = sum(1 for r in saas_rob if r["robots"]["bot_decisions"]["GPTBot"]["allowed"] is False)
    auth_gpt_blk = sum(1 for r in auth_rob if r["robots"]["bot_decisions"]["GPTBot"]["allowed"] is False)
    auth_vs_saas_gptbot_fisher = fisher_exact_two_sided(
        auth_gpt_blk,
        len(auth_rob) - auth_gpt_blk,
        saas_gpt_blk,
        len(saas_rob) - saas_gpt_blk,
    )

    # 7. Joint Statistical Linkage on Benchmark-Linked Domains (Email-Marketing 4-Engine Dataset)
    bench_records = [r for r in records if r.get("benchmark_citations_total") is not None]
    bench_robots_ok = [r for r in bench_records if r["robots"]["fetch_outcome"] in {"ok", "not_found"}]
    bench_llms_ok = [r for r in bench_records if r["llms_txt"]["spec_compliant"] is not None]

    # Spearman correlations: citation count vs search bots allowed & training bots allowed
    cit_counts_rob = [float(r["benchmark_citations_total"]) for r in bench_robots_ok]
    search_allowed_vec = [float(r["robots"]["search_bots_allowed"]) for r in bench_robots_ok]
    train_allowed_vec = [float(r["robots"]["training_bots_allowed"]) for r in bench_robots_ok]
    spearman_cit_vs_search = spearman_rank_correlation(cit_counts_rob, search_allowed_vec)
    spearman_cit_vs_train = spearman_rank_correlation(cit_counts_rob, train_allowed_vec)

    # Mann-Whitney U: citations of domains with valid /llms.txt vs without /llms.txt
    cits_with_llms = [float(r["benchmark_citations_total"]) for r in bench_llms_ok if r["llms_txt"]["spec_compliant"] is True]
    cits_without_llms = [float(r["benchmark_citations_total"]) for r in bench_llms_ok if r["llms_txt"]["spec_compliant"] is False]
    mw_cit_by_llms = mann_whitney_u_test(cits_with_llms, cits_without_llms)

    # Mann-Whitney U: citations of domains blocking >=1 training bot vs open_all
    cits_block_train = [
        float(r["benchmark_citations_total"])
        for r in bench_robots_ok
        if r["robots"]["training_bots_allowed"] < r["robots"]["training_bots_total"]
    ]
    cits_open_train = [
        float(r["benchmark_citations_total"])
        for r in bench_robots_ok
        if r["robots"]["training_bots_allowed"] == r["robots"]["training_bots_total"]
    ]
    mw_cit_by_train_block = mann_whitney_u_test(cits_block_train, cits_open_train)

    # Fisher test: Multi-engine cited (>=2 engines) vs single-engine cited by /llms.txt presence
    multi_llms_yes = sum(1 for r in bench_llms_ok if len(r.get("benchmark_engines_cited") or []) >= 2 and r["llms_txt"]["spec_compliant"] is True)
    multi_llms_no = sum(1 for r in bench_llms_ok if len(r.get("benchmark_engines_cited") or []) >= 2 and r["llms_txt"]["spec_compliant"] is False)
    single_llms_yes = sum(1 for r in bench_llms_ok if len(r.get("benchmark_engines_cited") or []) < 2 and r["llms_txt"]["spec_compliant"] is True)
    single_llms_no = sum(1 for r in bench_llms_ok if len(r.get("benchmark_engines_cited") or []) < 2 and r["llms_txt"]["spec_compliant"] is False)
    fisher_multi_engine_llms = fisher_exact_two_sided(multi_llms_yes, multi_llms_no, single_llms_yes, single_llms_no)

    # Per-engine bots: among domains cited by ChatGPT vs Perplexity, how many allow OAI-SearchBot / PerplexityBot?
    chatgpt_cited_rob = [r for r in bench_robots_ok if "chatgpt" in (r.get("benchmark_engines_cited") or [])]
    perp_cited_rob = [r for r in bench_robots_ok if "perplexity" in (r.get("benchmark_engines_cited") or [])]
    chatgpt_oai_allowed = sum(1 for r in chatgpt_cited_rob if r["robots"]["bot_decisions"]["OAI-SearchBot"]["allowed"] is True)
    chatgpt_gptbot_allowed = sum(1 for r in chatgpt_cited_rob if r["robots"]["bot_decisions"]["GPTBot"]["allowed"] is True)
    perp_pbot_allowed = sum(1 for r in perp_cited_rob if r["robots"]["bot_decisions"]["PerplexityBot"]["allowed"] is True)

    return {
        "corpus_summary": {
            "total_domains_audited": total_domains,
            "robots_verifiable_domains": v_n,
            "robots_fetch_outcomes": robots_outcomes,
            "robots_policy_archetypes": archetypes,
            "llms_txt_verifiable_domains": len(llms_verifiable),
            "llms_txt_valid_count": llms_valid_n,
            "llms_txt_strict_pass_count": llms_strict_n,
            "llms_txt_adoption_pct": safe_pct(llms_valid_n, len(llms_verifiable)),
            "llms_txt_adoption_ci95_pct": list(wilson_ci_95(llms_valid_n, len(llms_verifiable))),
            "llms_txt_http200_total": llms_http200_total,
            "llms_txt_soft_404_html_count": llms_soft404_count,
            "llms_txt_soft_404_false_positive_rate_among_200_pct": safe_pct(llms_soft404_count, llms_http200_total),
            "llms_txt_non_compliant_200_count": llms_grades.get("non_compliant_text", 0),
            "llms_txt_non_compliant_200_rate_pct": safe_pct(llms_grades.get("non_compliant_text", 0), llms_http200_total),
            "llms_txt_grades": llms_grades,
            "llms_full_txt_verifiable_domains": len(llms_full_verifiable),
            "llms_full_txt_valid_count": llms_full_valid_n,
            "llms_full_txt_adoption_pct": safe_pct(llms_full_valid_n, len(llms_full_verifiable)),
            "llms_full_txt_grades": llms_full_grades,
        },
        "per_bot_matrix": per_bot,
        "paired_search_vs_training_mcnemar": paired_mcnemar,
        "by_role": by_role,
        "by_saas_vertical_group": by_vertical_group,
        "vertical_and_role_hypothesis_tests": {
            "technical_vs_business_saas_llms_txt_fisher": {
                "technical_saas_valid": tech_yes,
                "technical_saas_total": len(tech_llms),
                "technical_saas_pct": safe_pct(tech_yes, len(tech_llms)),
                "business_saas_valid": biz_yes,
                "business_saas_total": len(biz_llms),
                "business_saas_pct": safe_pct(biz_yes, len(biz_llms)),
                **tech_vs_biz_llms_fisher,
            },
            "saas_vendors_vs_publishers_llms_txt_fisher": {
                "saas_valid": saas_yes,
                "saas_total": len(saas_llms),
                "saas_pct": safe_pct(saas_yes, len(saas_llms)),
                "publishers_valid": pub_yes,
                "publishers_total": len(pub_llms),
                "publishers_pct": safe_pct(pub_yes, len(pub_llms)),
                **saas_vs_pub_llms_fisher,
            },
            "major_authorities_vs_saas_gptbot_block_fisher": {
                "authorities_blocked": auth_gpt_blk,
                "authorities_total": len(auth_rob),
                "authorities_pct": safe_pct(auth_gpt_blk, len(auth_rob)),
                "saas_blocked": saas_gpt_blk,
                "saas_total": len(saas_rob),
                "saas_pct": safe_pct(saas_gpt_blk, len(saas_rob)),
                **auth_vs_saas_gptbot_fisher,
            },
            "major_authorities_vs_saas_llms_txt_fisher": {
                "authorities_valid": auth_yes,
                "authorities_total": len(auth_llms),
                "authorities_pct": safe_pct(auth_yes, len(auth_llms)),
                "saas_valid": saas_yes,
                "saas_total": len(saas_llms),
                "saas_pct": safe_pct(saas_yes, len(saas_llms)),
                **auth_vs_saas_llms_fisher,
            },
            "major_authorities_vs_cited_3p_llms_txt_fisher": {
                "authorities_valid": auth_yes,
                "authorities_total": len(auth_llms),
                "authorities_pct": safe_pct(auth_yes, len(auth_llms)),
                "cited_3p_valid": cited3p_yes,
                "cited_3p_total": len(cited3p_llms),
                "cited_3p_pct": safe_pct(cited3p_yes, len(cited3p_llms)),
                **auth_vs_cited3p_llms_fisher,
            },
        },
        "benchmark_joint_linkage": {
            "benchmark_domains_audited": len(bench_records),
            "benchmark_robots_verifiable": len(bench_robots_ok),
            "benchmark_llms_verifiable": len(bench_llms_ok),
            "benchmark_llms_valid_count": len(cits_with_llms),
            "benchmark_llms_adoption_pct": safe_pct(len(cits_with_llms), len(bench_llms_ok)),
            "spearman_citations_vs_search_bots_allowed": spearman_cit_vs_search,
            "spearman_citations_vs_training_bots_allowed": spearman_cit_vs_train,
            "mann_whitney_citations_llms_present_vs_absent": {
                "mean_citations_with_llms": round(sum(cits_with_llms) / len(cits_with_llms), 2) if cits_with_llms else None,
                "mean_citations_without_llms": round(sum(cits_without_llms) / len(cits_without_llms), 2) if cits_without_llms else None,
                **mw_cit_by_llms,
            },
            "mann_whitney_citations_training_blocked_vs_open": {
                "mean_citations_training_blocked": round(sum(cits_block_train) / len(cits_block_train), 2) if cits_block_train else None,
                "mean_citations_training_open": round(sum(cits_open_train) / len(cits_open_train), 2) if cits_open_train else None,
                **mw_cit_by_train_block,
            },
            "fisher_multi_engine_cited_vs_llms_txt": fisher_multi_engine_llms,
            "cited_domain_bot_allow_rates": {
                "chatgpt_cited_verifiable": len(chatgpt_cited_rob),
                "chatgpt_cited_oai_searchbot_allowed": chatgpt_oai_allowed,
                "chatgpt_cited_oai_searchbot_allow_pct": safe_pct(chatgpt_oai_allowed, len(chatgpt_cited_rob)),
                "chatgpt_cited_gptbot_allowed": chatgpt_gptbot_allowed,
                "chatgpt_cited_gptbot_allow_pct": safe_pct(chatgpt_gptbot_allowed, len(chatgpt_cited_rob)),
                "perplexity_cited_verifiable": len(perp_cited_rob),
                "perplexity_cited_perplexitybot_allowed": perp_pbot_allowed,
                "perplexity_cited_perplexitybot_allow_pct": safe_pct(perp_pbot_allowed, len(perp_cited_rob)),
            },
        },
    }


def render_paper_tables_markdown(results: dict[str, Any]) -> str:
    """Render camera-ready Markdown tables with exact verified statistics for paper authoring."""
    cit = results["four_engine_citation_benchmark"]
    aud = results["live_ai_crawler_and_llms_audit"]
    cs = aud["corpus_summary"]
    lines: list[str] = []

    lines.append("# Reproducible Empirical Tables — `ai-seo` v0.1.0")
    lines.append("")
    lines.append("> Generated deterministically by `ai-seo reproduce`. Zero synthetic imputation; all unavailable/untriggered/WAF-blocked denominators are reported honestly as `N/A (null)`.")
    lines.append("")

    # Table 1: Four-engine grounding asymmetry
    lines.append("## Table 1. Four-Engine AI Search Grounding & Citation Asymmetry (Email Marketing Benchmark, N=52)")
    lines.append("")
    lines.append("| Engine | Evals | Triggered (%) | Total Citations | Mean Cit/Eval | 3P Citations | 3P Share (95% Wilson CI) | Vendor Share | Unique Top-3P Domains |")
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for e in cit["by_engine"]:
        ci = e["third_party_share_ci95_pct"]
        ci_str = f"{_fmt_pct(e['third_party_share_pct'])} ([{ci[0]}%, {ci[1]}%])" if ci[0] is not None else "N/A (null)"
        lines.append(
            f"| {e['label']} | {e['evaluations']} | {e['triggered_responses']}/{e['evaluations']} ({_fmt_pct(e['trigger_rate_pct'])}) "
            f"| {e['total_citations']} | {e['mean_citations_per_eval']} | {e['third_party_citations']} | {ci_str} "
            f"| {_fmt_pct(e['vendor_share_pct'])} | {e['unique_top_third_party_domains']} |"
        )
    ov = cit["overall"]
    ov_ci = ov["third_party_share_ci95_pct"]
    lines.append(
        f"| **All 4 Engines Combined** | **{ov['total_evaluations']}** | **{ov['active_triggered_evaluations']}/{ov['total_evaluations']}** "
        f"| **{ov['total_citations']}** | **{ov['mean_citations_per_eval']}** | **{ov['third_party_citations']}** "
        f"| **{_fmt_pct(ov['third_party_share_pct'])} ([{ov_ci[0]}%, {ov_ci[1]}%])** | **{_fmt_pct(ov['vendor_share_pct'])}** "
        f"| **{ov['unique_third_party_domains_in_top_list']}** |"
    )
    lines.append("")
    f_pc = cit["third_party_share_fisher_tests"]["perplexity_vs_chatgpt"]
    f_pg = cit["third_party_share_fisher_tests"]["perplexity_vs_gemini"]
    f_gc = cit["third_party_share_fisher_tests"]["gemini_vs_chatgpt"]
    lines.append(
        f"- **Exact Fisher's Tests on 3P vs Vendor Share**: Perplexity vs ChatGPT `OR={f_pc['odds_ratio']}`, `p={_fmt_p(f_pc['p_value'])}`; "
        f"Perplexity vs Gemini `OR={f_pg['odds_ratio']}`, `p={_fmt_p(f_pg['p_value'])}`; "
        f"Gemini vs ChatGPT `OR={f_gc['odds_ratio']}`, `p={_fmt_p(f_gc['p_value'])}`."
    )
    lines.append("")

    # Table 2: Pairwise cross-engine Top-1 agreement & Jaccard overlap
    lines.append("## Table 2. Cross-Engine Top-1 Brand Agreement vs. Cited-Domain Jaccard Overlap")
    lines.append("")
    lines.append("| Engine Pair | Comparable Prompts | Matching #1 | Top-1 Agreement (95% CI) | Shared 3P Domains | Jaccard Overlap |")
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: |")
    for pair_key, agr in cit["pairwise_top1_agreement"].items():
        jac = cit["pairwise_domain_jaccard"][pair_key]
        ci = agr["agreement_ci95_pct"]
        agr_str = f"{_fmt_pct(agr['agreement_pct'])} ([{ci[0]}%, {ci[1]}%])" if ci[0] is not None else "N/A (null)"
        jac_str = "N/A (null)" if jac["jaccard_index"] is None else f"{jac['jaccard_index']:.4f}"
        lines.append(
            f"| `{pair_key}` | {agr['comparable_prompts']} | {agr['matching_top1_prompts']} | {agr_str} "
            f"| {jac['shared_domains']} / ({jac['domains_e1']}, {jac['domains_e2']}) | {jac_str} |"
        )
    lines.append("")

    # Table 3: Cohort Brand Mention vs Explicit Domain Citation Gap
    lines.append("## Table 3. Brand Mention Rate vs. Explicit Domain Citation Gap (N=52 All / N=42 Triggered)")
    lines.append("")
    lines.append("| Brand | Domain | Mentions | All-4 Mention Rate | Active-3 Mention Rate | Explicit Citation Rate | Mention-to-Citation Gap | Win Rate | ChatGPT | Gemini | Perplexity | Google AIO |")
    lines.append("| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for b in cit["cohort_brands"]:
        lines.append(
            f"| {b['brand_name']} | `{b['brand_domain']}` | {b['mentions_count']} | {_fmt_pct(b['all4_mention_rate_pct'])} "
            f"| {_fmt_pct(b['active3_mention_rate_pct'])} | {_fmt_pct(b['explicit_citation_rate_pct'])} "
            f"| +{b['mention_to_citation_gap_pp']} pp | {_fmt_pct(b['win_rate_pct'])} "
            f"| {_fmt_pct(b['chatgpt_rate_pct'])} | {_fmt_pct(b['gemini_rate_pct'])} | {_fmt_pct(b['perplexity_rate_pct'])} | N/A (0/10) |"
        )
    lines.append("")

    # Table 4: 14-Bot AI Crawler robots.txt Matrix
    lines.append(f"## Table 4. Live `robots.txt` AI Crawler Governance Matrix (Verifiable n={cs['robots_verifiable_domains']} / {cs['total_domains_audited']} Public Domains)")
    lines.append("")
    lines.append("| Bot | Operator | Category | Allowed | Blocked (Explicit / Wildcard) | Block Rate (95% Wilson CI) |")
    lines.append("| :--- | :--- | :--- | ---: | ---: | ---: |")
    for row in aud["per_bot_matrix"]:
        ci = row["block_rate_ci95_pct"]
        ci_str = f"{_fmt_pct(row['block_rate_pct'])} ([{ci[0]}%, {ci[1]}%])" if ci[0] is not None else "N/A"
        lines.append(
            f"| `{row['bot']}` | {row['operator']} | `{row['category']}` | {row['allowed_count']}/{row['verifiable_domains']} "
            f"| {row['blocked_count']} ({row['explicit_disallow_count']} / {row['wildcard_disallow_count']}) | {ci_str} |"
        )
    lines.append("")
    lines.append(f"- **Robots Fetch Outcomes**: `{json.dumps(cs['robots_fetch_outcomes'])}`")
    lines.append(f"- **Policy Archetypes**: `{json.dumps(cs['robots_policy_archetypes'])}`")
    lines.append("- **Paired Search-vs-Training Exact McNemar Tests**:")
    for k, m in aud["paired_search_vs_training_mcnemar"].items():
        lines.append(
            f"  - `{k}`: Search-Allowed & Training-Blocked = **{m['search_allowed_training_blocked']}**, "
            f"Search-Blocked & Training-Allowed = **{m['search_blocked_training_allowed']}**, exact `p={_fmt_p(m['p_value'])}`"
        )
    lines.append("")

    # Table 5: /llms.txt & /llms-full.txt Adoption & Soft-404 HTML Trap
    lines.append(f"## Table 5. `/llms.txt` Adoption, Spec Compliance & Soft-404 HTML Trap Across Verticals & Roles (n={cs['total_domains_audited']})")
    lines.append("")
    lines.append("| Role / Vertical Group | Total | Robots Verifiable | GPTBot Block % | Selective Search-Only % | `/llms.txt` Verifiable | Valid `/llms.txt` (%) | Soft-404 HTML |")
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for role_key, label in (("saas_vendor", "All SaaS Vendors (9 Industries)"), ("cited_third_party", "Cited 3P Editorial/Docs"), ("major_authority", "Major Review/Community Authorities")):
        r = aud["by_role"][role_key]
        lines.append(
            f"| **{label}** | {r['total_domains']} | {r['robots_verifiable']} | {_fmt_pct(r['gptbot_block_rate_pct'])} "
            f"| {_fmt_pct(r['selective_search_only_pct'])} | {r['llms_verifiable']} | {r['llms_valid_count']}/{r['llms_verifiable']} ({_fmt_pct(r['llms_adoption_pct'])}) "
            f"| {r['llms_soft_404_html_count']} |"
        )
    for vg in aud["by_saas_vertical_group"]:
        tag = "Tech" if vg["is_technical_saas"] else "Biz"
        lines.append(
            f"| {vg['vertical_group']} ({tag}) | {vg['total_domains']} | {vg['robots_verifiable']} | {_fmt_pct(vg['gptbot_block_rate_pct'])} "
            f"| {_fmt_pct(vg['selective_search_only_pct'])} | {vg['llms_verifiable']} | {vg['llms_valid_count']}/{vg['llms_verifiable']} ({_fmt_pct(vg['llms_adoption_pct'])}) | — |"
        )
    lines.append("")
    tb = aud["vertical_and_role_hypothesis_tests"]["technical_vs_business_saas_llms_txt_fisher"]
    sp = aud["vertical_and_role_hypothesis_tests"]["saas_vendors_vs_publishers_llms_txt_fisher"]
    ag = aud["vertical_and_role_hypothesis_tests"]["major_authorities_vs_saas_gptbot_block_fisher"]
    al_s = aud["vertical_and_role_hypothesis_tests"]["major_authorities_vs_saas_llms_txt_fisher"]
    al_c = aud["vertical_and_role_hypothesis_tests"]["major_authorities_vs_cited_3p_llms_txt_fisher"]
    lines.append(
        f"- **Overall `/llms.txt`**: Valid = **{cs['llms_txt_valid_count']}/{cs['llms_txt_verifiable_domains']} ({_fmt_pct(cs['llms_txt_adoption_pct'])})**, "
        f"Strict Spec Pass = **{cs['llms_txt_strict_pass_count']}**, `/llms-full.txt` Valid = **{cs['llms_full_txt_valid_count']}/{cs['llms_full_txt_verifiable_domains']} ({_fmt_pct(cs['llms_full_txt_adoption_pct'])})**."
    )
    lines.append(
        f"- **HTTP 200 Spec-Drift & Soft-404 Audit**: Out of **{cs['llms_txt_http200_total']}** domains returning `HTTP 200` on `/llms.txt`, "
        f"**{cs['llms_txt_soft_404_html_count']} ({_fmt_pct(cs['llms_txt_soft_404_false_positive_rate_among_200_pct'])})** served HTML SPA soft-404s, "
        f"while **{cs['llms_txt_non_compliant_200_count']} ({_fmt_pct(cs['llms_txt_non_compliant_200_rate_pct'])})** returned plain/Markdown text failing `llmstxt.org` structure (missing `# H1` or Markdown `[title](url)` links)."
    )
    lines.append(
        f"- **Major Authorities vs. B2B SaaS Vendors `GPTBot` Blocking (Fisher Exact)**: "
        f"Authorities `{ag['authorities_blocked']}/{ag['authorities_total']} ({_fmt_pct(ag['authorities_pct'])})` vs "
        f"SaaS `{ag['saas_blocked']}/{ag['saas_total']} ({_fmt_pct(ag['saas_pct'])})`, `p={_fmt_p(ag['p_value'])}`."
    )
    lines.append(
        f"- **Major Authorities vs. SaaS & Cited-3P `/llms.txt` Adoption (Fisher Exact)**: "
        f"Authorities `{al_s['authorities_valid']}/{al_s['authorities_total']} ({_fmt_pct(al_s['authorities_pct'])})` vs "
        f"SaaS `{al_s['saas_valid']}/{al_s['saas_total']} ({_fmt_pct(al_s['saas_pct'])})` (`OR={al_s['odds_ratio']}`, `p={_fmt_p(al_s['p_value'])}`) "
        f"and vs Cited-3P `{al_c['cited_3p_valid']}/{al_c['cited_3p_total']} ({_fmt_pct(al_c['cited_3p_pct'])})` (`OR={al_c['odds_ratio']}`, `p={_fmt_p(al_c['p_value'])}`)."
    )
    lines.append(
        f"- **Technical SaaS vs. Business SaaS `/llms.txt` Fisher Exact Test**: "
        f"Tech `{tb['technical_saas_valid']}/{tb['technical_saas_total']} ({_fmt_pct(tb['technical_saas_pct'])})` vs "
        f"Biz `{tb['business_saas_valid']}/{tb['business_saas_total']} ({_fmt_pct(tb['business_saas_pct'])})`, `OR={tb['odds_ratio']}`, `p={_fmt_p(tb['p_value'])}`."
    )
    lines.append(
        f"- **All SaaS Vendors vs. All 3P Publishers+Authorities Pooled `/llms.txt` Fisher Exact Test**: "
        f"SaaS `{sp['saas_valid']}/{sp['saas_total']} ({_fmt_pct(sp['saas_pct'])})` vs "
        f"Pooled 3P `{sp['publishers_valid']}/{sp['publishers_total']} ({_fmt_pct(sp['publishers_pct'])})`, `OR={sp['odds_ratio']}`, `p={_fmt_p(sp['p_value'])}`."
    )
    lines.append("")

    # Table 6: Joint Linkage on Benchmark-Linked Domains
    jl = aud["benchmark_joint_linkage"]
    lines.append(f"## Table 6. Joint Statistical Linkage: 4-Engine Citations vs. `robots.txt` & `/llms.txt` (Benchmark-Linked n={jl['benchmark_domains_audited']})")
    lines.append("")
    lines.append("| Hypothesis Test | Metric / Sample | Statistic | Exact p-value |")
    lines.append("| :--- | :--- | :--- | ---: |")
    s_sb = jl["spearman_citations_vs_search_bots_allowed"]
    s_tb = jl["spearman_citations_vs_training_bots_allowed"]
    mw_l = jl["mann_whitney_citations_llms_present_vs_absent"]
    mw_t = jl["mann_whitney_citations_training_blocked_vs_open"]
    f_me = jl["fisher_multi_engine_cited_vs_llms_txt"]
    lines.append(f"| Citations vs. Search Bots Allowed (Spearman) | n={s_sb['n']} verifiable | rho={s_sb['rho']} | {_fmt_p(s_sb['p_value'])} |")
    lines.append(f"| Citations vs. Training Bots Allowed (Spearman) | n={s_tb['n']} verifiable | rho={s_tb['rho']} | {_fmt_p(s_tb['p_value'])} |")
    lines.append(
        f"| Citations: Valid `/llms.txt` vs. Absent (Mann-Whitney U) | n1={mw_l['n1']} (mean={mw_l['mean_citations_with_llms']}), n2={mw_l['n2']} (mean={mw_l['mean_citations_without_llms']}) "
        f"| U={mw_l['u_stat']}, r={mw_l['rank_biserial_r']} | {_fmt_p(mw_l['p_value'])} |"
    )
    lines.append(
        f"| Citations: Blocks >=1 Training Bot vs. Open (Mann-Whitney U) | n1={mw_t['n1']} (mean={mw_t['mean_citations_training_blocked']}), n2={mw_t['n2']} (mean={mw_t['mean_citations_training_open']}) "
        f"| U={mw_t['u_stat']}, r={mw_t['rank_biserial_r']} | {_fmt_p(mw_t['p_value'])} |"
    )
    lines.append(
        f"| Multi-Engine Cited (>=2) vs. Valid `/llms.txt` (Fisher Exact) | table={f_me['table']} | OR={f_me['odds_ratio']} | {_fmt_p(f_me['p_value'])} |"
    )
    lines.append("")
    cbot = jl["cited_domain_bot_allow_rates"]
    lines.append(
        f"- **Engine-Matched Crawler Allow Rates Among Cited Domains**: "
        f"ChatGPT-cited domains allow `OAI-SearchBot` in **{cbot['chatgpt_cited_oai_searchbot_allowed']}/{cbot['chatgpt_cited_verifiable']} ({_fmt_pct(cbot['chatgpt_cited_oai_searchbot_allow_pct'])})** "
        f"and `GPTBot` in **{cbot['chatgpt_cited_gptbot_allowed']}/{cbot['chatgpt_cited_verifiable']} ({_fmt_pct(cbot['chatgpt_cited_gptbot_allow_pct'])})**; "
        f"Perplexity-cited domains allow `PerplexityBot` in **{cbot['perplexity_cited_perplexitybot_allowed']}/{cbot['perplexity_cited_verifiable']} ({_fmt_pct(cbot['perplexity_cited_perplexitybot_allow_pct'])})**."
    )
    lines.append("")
    return "\n".join(lines)


def reproduce_paper_artifacts(
    citation_dataset_path: Path,
    crawler_audit_path: Path,
    *,
    out_json_path: Path | None = None,
    out_md_path: Path | None = None,
) -> dict[str, Any]:
    """Run full deterministic reproduction pipeline and optionally write JSON + Markdown tables."""
    citation_payload = json.loads(citation_dataset_path.read_text(encoding="utf-8"))
    audit_payload = json.loads(crawler_audit_path.read_text(encoding="utf-8"))

    results = {
        "schema_version": "ai_seo.reproduce_results.v1",
        "package_version": "0.1.0",
        "citation_dataset_provenance": citation_payload.get("provenance"),
        "crawler_audit_provenance": audit_payload.get("provenance"),
        "four_engine_citation_benchmark": compute_four_engine_citation_metrics(citation_payload),
        "live_ai_crawler_and_llms_audit": compute_crawler_and_llms_statistics(audit_payload),
    }

    md = render_paper_tables_markdown(results)
    if out_json_path is not None:
        out_json_path.parent.mkdir(parents=True, exist_ok=True)
        out_json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if out_md_path is not None:
        out_md_path.parent.mkdir(parents=True, exist_ok=True)
        out_md_path.write_text(md, encoding="utf-8")
    return results
