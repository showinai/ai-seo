"""Deterministic paper table & statistical test reproducer for ai-seo.

Combines:
1. Four-engine live grounded AI citation benchmark dataset (N=52, 331 citations)
2. Live multi-vertical SaaS & cited-source robots.txt + /llms.txt audit corpus

Outputs machine-readable ``reproduce_results.json`` and camera-ready
``paper_tables.md`` with exact 1-decimal rates, 95% Wilson CIs, exact
combinatorial / permutation p-values alongside tie-corrected asymptotic values,
Holm-Bonferroni FWER multiplicity adjustments across all 19 primary hypothesis
tests, and 3P-only sensitivity slices (100% Null-Honest).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai_seo.citation_metrics import (
    compute_four_engine_citation_metrics,
    descriptive_stats,
    fisher_exact_two_sided,
    holm_bonferroni_adjust,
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
        entry: dict[str, Any] = {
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
        }
        if spec.name == "Google-Extended":
            entry["token_semantics"] = "product_control_token_training_and_non_search_gemini_vertex_grounding"
        per_bot.append(entry)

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
            "p_value_method": test["p_value_method"],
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

    # 6. Breakdown by SaaS Category Group + Fisher tests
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

    # Spearman correlations (exact permutation + asymptotic Student-t)
    cit_counts_rob = [float(r["benchmark_citations_total"]) for r in bench_robots_ok]
    search_allowed_vec = [float(r["robots"]["search_bots_allowed"]) for r in bench_robots_ok]
    train_allowed_vec = [float(r["robots"]["training_bots_allowed"]) for r in bench_robots_ok]
    spearman_cit_vs_search = spearman_rank_correlation(cit_counts_rob, search_allowed_vec)
    spearman_cit_vs_train = spearman_rank_correlation(cit_counts_rob, train_allowed_vec)

    # Mann-Whitney U (Pooled n=39 / n=40): citations by /llms.txt & by training-bot blocking
    cits_with_llms = [float(r["benchmark_citations_total"]) for r in bench_llms_ok if r["llms_txt"]["spec_compliant"] is True]
    cits_without_llms = [float(r["benchmark_citations_total"]) for r in bench_llms_ok if r["llms_txt"]["spec_compliant"] is False]
    mw_cit_by_llms = mann_whitney_u_test(cits_with_llms, cits_without_llms)
    desc_with_llms = descriptive_stats(cits_with_llms)
    desc_without_llms = descriptive_stats(cits_without_llms)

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
    desc_block_train = descriptive_stats(cits_block_train)
    desc_open_train = descriptive_stats(cits_open_train)

    # 3P-only sensitivity slice (excluding the 6 focal cohort SaaS vendors to remove role confounding)
    p3_llms_ok = [r for r in bench_llms_ok if r["role"] != "saas_vendor"]
    p3_rob_ok = [r for r in bench_robots_ok if r["role"] != "saas_vendor"]
    p3_cits_with_llms = [float(r["benchmark_citations_total"]) for r in p3_llms_ok if r["llms_txt"]["spec_compliant"] is True]
    p3_cits_without_llms = [float(r["benchmark_citations_total"]) for r in p3_llms_ok if r["llms_txt"]["spec_compliant"] is False]
    mw_p3_llms = mann_whitney_u_test(p3_cits_with_llms, p3_cits_without_llms)
    desc_p3_with_llms = descriptive_stats(p3_cits_with_llms)
    desc_p3_without_llms = descriptive_stats(p3_cits_without_llms)

    p3_cits_block_train = [
        float(r["benchmark_citations_total"])
        for r in p3_rob_ok
        if r["robots"]["training_bots_allowed"] < r["robots"]["training_bots_total"]
    ]
    p3_cits_open_train = [
        float(r["benchmark_citations_total"])
        for r in p3_rob_ok
        if r["robots"]["training_bots_allowed"] == r["robots"]["training_bots_total"]
    ]
    mw_p3_train = mann_whitney_u_test(p3_cits_block_train, p3_cits_open_train)
    desc_p3_block_train = descriptive_stats(p3_cits_block_train)
    desc_p3_open_train = descriptive_stats(p3_cits_open_train)

    # Fisher test: Multi-engine cited (>=2 engines) vs single-engine cited by /llms.txt presence
    multi_llms_yes = sum(1 for r in bench_llms_ok if len(r.get("benchmark_engines_cited") or []) >= 2 and r["llms_txt"]["spec_compliant"] is True)
    multi_llms_no = sum(1 for r in bench_llms_ok if len(r.get("benchmark_engines_cited") or []) >= 2 and r["llms_txt"]["spec_compliant"] is False)
    single_llms_yes = sum(1 for r in bench_llms_ok if len(r.get("benchmark_engines_cited") or []) < 2 and r["llms_txt"]["spec_compliant"] is True)
    single_llms_no = sum(1 for r in bench_llms_ok if len(r.get("benchmark_engines_cited") or []) < 2 and r["llms_txt"]["spec_compliant"] is False)
    fisher_multi_engine_llms = fisher_exact_two_sided(multi_llms_yes, multi_llms_no, single_llms_yes, single_llms_no)

    # Per-engine bots: ChatGPT (OAI-SearchBot / GPTBot), Perplexity (PerplexityBot), Gemini (Google-Extended)
    chatgpt_cited_rob = [r for r in bench_robots_ok if "chatgpt" in (r.get("benchmark_engines_cited") or [])]
    perp_cited_rob = [r for r in bench_robots_ok if "perplexity" in (r.get("benchmark_engines_cited") or [])]
    gemini_cited_rob = [r for r in bench_robots_ok if "gemini" in (r.get("benchmark_engines_cited") or [])]

    chatgpt_oai_allowed = sum(1 for r in chatgpt_cited_rob if r["robots"]["bot_decisions"]["OAI-SearchBot"]["allowed"] is True)
    chatgpt_gptbot_allowed = sum(1 for r in chatgpt_cited_rob if r["robots"]["bot_decisions"]["GPTBot"]["allowed"] is True)
    perp_pbot_allowed = sum(1 for r in perp_cited_rob if r["robots"]["bot_decisions"]["PerplexityBot"]["allowed"] is True)
    perp_pbot_blocked_domains = sorted(
        r["domain"] for r in perp_cited_rob if r["robots"]["bot_decisions"]["PerplexityBot"]["allowed"] is False
    )
    gemini_gext_allowed = sum(1 for r in gemini_cited_rob if r["robots"]["bot_decisions"]["Google-Extended"]["allowed"] is True)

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
                "mean_citations_with_llms": desc_with_llms["mean"],
                "sd_citations_with_llms": desc_with_llms["sd"],
                "median_citations_with_llms": desc_with_llms["median"],
                "iqr_citations_with_llms": [desc_with_llms["q25"], desc_with_llms["q75"]],
                "mean_citations_without_llms": desc_without_llms["mean"],
                "sd_citations_without_llms": desc_without_llms["sd"],
                "median_citations_without_llms": desc_without_llms["median"],
                "iqr_citations_without_llms": [desc_without_llms["q25"], desc_without_llms["q75"]],
                **mw_cit_by_llms,
            },
            "mann_whitney_citations_training_blocked_vs_open": {
                "mean_citations_training_blocked": desc_block_train["mean"],
                "sd_citations_training_blocked": desc_block_train["sd"],
                "median_citations_training_blocked": desc_block_train["median"],
                "iqr_citations_training_blocked": [desc_block_train["q25"], desc_block_train["q75"]],
                "mean_citations_training_open": desc_open_train["mean"],
                "sd_citations_training_open": desc_open_train["sd"],
                "median_citations_training_open": desc_open_train["median"],
                "iqr_citations_training_open": [desc_open_train["q25"], desc_open_train["q75"]],
                **mw_cit_by_train_block,
            },
            "third_party_only_sensitivity": {
                "n_llms_verifiable": len(p3_llms_ok),
                "n_robots_verifiable": len(p3_rob_ok),
                "mann_whitney_3p_only_llms_present_vs_absent": {
                    "group_with_llms": desc_p3_with_llms,
                    "group_without_llms": desc_p3_without_llms,
                    **mw_p3_llms,
                },
                "mann_whitney_3p_only_training_blocked_vs_open": {
                    "group_training_blocked": desc_p3_block_train,
                    "group_training_open": desc_p3_open_train,
                    **mw_p3_train,
                },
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
                "perplexity_cited_perplexitybot_blocked_domains": perp_pbot_blocked_domains,
                "gemini_cited_verifiable": len(gemini_cited_rob),
                "gemini_cited_google_extended_allowed": gemini_gext_allowed,
                "gemini_cited_google_extended_allow_pct": safe_pct(gemini_gext_allowed, len(gemini_cited_rob)),
            },
        },
    }


def compute_multiple_testing_adjustments(cit: dict[str, Any], aud: dict[str, Any]) -> dict[str, Any]:
    """Compute global 19-test and subgroup Holm-Bonferroni FWER adjusted p-values."""
    f_t1 = cit["third_party_share_fisher_tests"]
    mc_t4 = aud["paired_search_vs_training_mcnemar"]
    ht_t5 = aud["vertical_and_role_hypothesis_tests"]
    jl_t6 = aud["benchmark_joint_linkage"]

    primary_19_raw: dict[str, float | None] = {
        # Table 1 (3 tests)
        "t1_fisher_perplexity_vs_chatgpt_3p": f_t1["perplexity_vs_chatgpt"]["p_value"],
        "t1_fisher_perplexity_vs_gemini_3p": f_t1["perplexity_vs_gemini"]["p_value"],
        "t1_fisher_gemini_vs_chatgpt_3p": f_t1["gemini_vs_chatgpt"]["p_value"],
        # Table 4 (6 paired McNemar tests)
        "t4_mcnemar_oai_searchbot_vs_gptbot": mc_t4["OAI-SearchBot_vs_GPTBot"]["p_value"],
        "t4_mcnemar_chatgpt_user_vs_gptbot": mc_t4["ChatGPT-User_vs_GPTBot"]["p_value"],
        "t4_mcnemar_claude_searchbot_vs_claudebot": mc_t4["Claude-SearchBot_vs_ClaudeBot"]["p_value"],
        "t4_mcnemar_claude_user_vs_claudebot": mc_t4["Claude-User_vs_ClaudeBot"]["p_value"],
        "t4_mcnemar_perplexitybot_vs_ccbot": mc_t4["PerplexityBot_vs_CCBot"]["p_value"],
        "t4_mcnemar_perplexitybot_vs_gptbot": mc_t4["PerplexityBot_vs_GPTBot"]["p_value"],
        # Table 5 (5 role/vertical Fisher tests)
        "t5_fisher_authorities_vs_saas_gptbot": ht_t5["major_authorities_vs_saas_gptbot_block_fisher"]["p_value"],
        "t5_fisher_tech_vs_biz_saas_llms": ht_t5["technical_vs_business_saas_llms_txt_fisher"]["p_value"],
        "t5_fisher_saas_vs_publishers_llms": ht_t5["saas_vendors_vs_publishers_llms_txt_fisher"]["p_value"],
        "t5_fisher_authorities_vs_saas_llms": ht_t5["major_authorities_vs_saas_llms_txt_fisher"]["p_value"],
        "t5_fisher_authorities_vs_cited3p_llms": ht_t5["major_authorities_vs_cited_3p_llms_txt_fisher"]["p_value"],
        # Table 6 (5 joint linkage tests)
        "t6_spearman_citations_vs_search_bots": jl_t6["spearman_citations_vs_search_bots_allowed"]["p_value"],
        "t6_spearman_citations_vs_training_bots": jl_t6["spearman_citations_vs_training_bots_allowed"]["p_value"],
        "t6_mw_citations_llms_present_vs_absent": jl_t6["mann_whitney_citations_llms_present_vs_absent"]["p_value"],
        "t6_mw_citations_training_blocked_vs_open": jl_t6["mann_whitney_citations_training_blocked_vs_open"]["p_value"],
        "t6_fisher_multi_engine_vs_llms": jl_t6["fisher_multi_engine_cited_vs_llms_txt"]["p_value"],
    }

    llms_subgroup_4_raw: dict[str, float | None] = {
        k: primary_19_raw[k]
        for k in (
            "t5_fisher_tech_vs_biz_saas_llms",
            "t5_fisher_saas_vs_publishers_llms",
            "t5_fisher_authorities_vs_saas_llms",
            "t5_fisher_authorities_vs_cited3p_llms",
        )
    }

    return {
        "global_19_tests_count": len(primary_19_raw),
        "global_19_raw_p_values": primary_19_raw,
        "global_19_holm_p_values": holm_bonferroni_adjust(primary_19_raw),
        "llms_subgroup_4_holm_p_values": holm_bonferroni_adjust(llms_subgroup_4_raw),
    }


def render_paper_tables_markdown(results: dict[str, Any]) -> str:
    """Render camera-ready Markdown tables with exact verified statistics for paper authoring."""
    cit = results["four_engine_citation_benchmark"]
    aud = results["live_ai_crawler_and_llms_audit"]
    mt = results["multiple_testing_holm_bonferroni"]
    holm_all = mt["global_19_holm_p_values"]
    holm_llms = mt["llms_subgroup_4_holm_p_values"]
    cs = aud["corpus_summary"]
    lines: list[str] = []

    lines.append("# Reproducible Empirical Tables — `ai-seo` v0.1.1")
    lines.append("")
    lines.append("> Generated deterministically by `ai-seo reproduce`. Zero synthetic imputation; all unavailable/untriggered/WAF-blocked denominators are reported honestly as `N/A (null)`. All p-values report exact combinatorial / permutation inference alongside global 19-test Holm-Bonferroni FWER adjustment.")
    lines.append("")

    # Table 1: Four-engine grounding asymmetry
    lines.append("## Table 1. Four-Engine AI Search Grounding & Citation Asymmetry (Email Marketing Benchmark, N=52)")
    lines.append("")
    lines.append("| Engine | Evals | Active Triggered (%) | URL-Grounded (%) | Total Citations | Mean Cit/Eval | Mean Cit/URL-Grounded | 3P Citations | 3P Share (95% Wilson CI) | Vendor Share | Unique Top-5 Listed 3P Domains |")
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for e in cit["by_engine"]:
        ci = e["third_party_share_ci95_pct"]
        ci_str = f"{_fmt_pct(e['third_party_share_pct'])} ([{ci[0]}%, {ci[1]}%])" if ci[0] is not None else "N/A (null)"
        m_ug = "N/A (null)" if e["mean_citations_per_url_grounded"] is None else f"{e['mean_citations_per_url_grounded']}"
        lines.append(
            f"| {e['label']} | {e['evaluations']} | {e['triggered_responses']}/{e['evaluations']} ({_fmt_pct(e['trigger_rate_pct'])}) "
            f"| {e['url_grounded_responses']}/{e['evaluations']} ({_fmt_pct(e['url_grounded_rate_pct'])}) "
            f"| {e['total_citations']} | {e['mean_citations_per_eval']} | {m_ug} | {e['third_party_citations']} | {ci_str} "
            f"| {_fmt_pct(e['vendor_share_pct'])} | {e['unique_top5_listed_third_party_domains']} |"
        )
    ov = cit["overall"]
    ov_ci = ov["third_party_share_ci95_pct"]
    lines.append(
        f"| **All 4 Engines Combined** | **{ov['total_evaluations']}** | **{ov['active_triggered_evaluations']}/{ov['total_evaluations']}** "
        f"| **{ov['url_grounded_evaluations']}/{ov['total_evaluations']}** "
        f"| **{ov['total_citations']}** | **{ov['mean_citations_per_eval']}** | **{ov['mean_citations_per_url_grounded']}** | **{ov['third_party_citations']}** "
        f"| **{_fmt_pct(ov['third_party_share_pct'])} ([{ov_ci[0]}%, {ov_ci[1]}%])** | **{_fmt_pct(ov['vendor_share_pct'])}** "
        f"| **{ov['unique_top5_listed_third_party_domains']}** |"
    )
    lines.append("")
    f_pc = cit["third_party_share_fisher_tests"]["perplexity_vs_chatgpt"]
    f_pg = cit["third_party_share_fisher_tests"]["perplexity_vs_gemini"]
    f_gc = cit["third_party_share_fisher_tests"]["gemini_vs_chatgpt"]
    lines.append(
        f"- **Exact Fisher's Tests on 3P vs Vendor Share**: Perplexity vs ChatGPT `OR={f_pc['odds_ratio']}`, `p={_fmt_p(f_pc['p_value'])}` (`p_Holm={_fmt_p(holm_all['t1_fisher_perplexity_vs_chatgpt_3p'])}`); "
        f"Perplexity vs Gemini `OR={f_pg['odds_ratio']}`, `p={_fmt_p(f_pg['p_value'])}` (`p_Holm={_fmt_p(holm_all['t1_fisher_perplexity_vs_gemini_3p'])}`); "
        f"Gemini vs ChatGPT `OR={f_gc['odds_ratio']}`, `p={_fmt_p(f_gc['p_value'])}` (`p_Holm={_fmt_p(holm_all['t1_fisher_gemini_vs_chatgpt_3p'])}`)."
    )
    lines.append("")

    # Table 2: Pairwise cross-engine Top-1 cohort brand agreement & Jaccard overlap
    lines.append("## Table 2. Cross-Engine First-Mentioned Cohort Brand Agreement vs. Top-5 Listed 3P Domain Jaccard Overlap")
    lines.append("")
    lines.append("| Engine Pair | Comparable Prompts | Matching #1 Cohort Brand | Top-1 Agreement (95% CI) | Shared Top-5 Listed 3P Domains | Top-5 Listed Jaccard | Catalog-Reconciled Jaccard |")
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for pair_key, agr in cit["pairwise_top1_agreement"].items():
        jac = cit["pairwise_domain_jaccard"][pair_key]
        ci = agr["agreement_ci95_pct"]
        agr_str = f"{_fmt_pct(agr['agreement_pct'])} ([{ci[0]}%, {ci[1]}%])" if ci[0] is not None else "N/A (null)"
        jac_str = "N/A (null)" if jac["jaccard_index"] is None else f"{jac['jaccard_index']:.4f}"
        rjac_str = "N/A (null)" if jac["reconciled_with_catalog_jaccard_index"] is None else f"{jac['reconciled_with_catalog_jaccard_index']:.4f} ({jac['reconciled_with_catalog_shared_domains']} shared)"
        lines.append(
            f"| `{pair_key}` | {agr['comparable_prompts']} | {agr['matching_top1_prompts']} | {agr_str} "
            f"| {jac['shared_domains']} / ({jac['domains_e1']}, {jac['domains_e2']}) | {jac_str} | {rjac_str} |"
        )
    trunc = ov["top5_truncation_audit"]
    lines.append("")
    lines.append(
        f"- **Top-5 Truncation Reconciliation**: `{trunc['truncated_active_responses']}` active responses truncate per-response third-party domain lists at 5 entries (`{trunc['truncated_third_party_citation_slots']}` overflow slots). "
        f"Catalog-only cross-engine links outside per-response Top-5 lists: `{json.dumps(trunc['catalog_only_engine_links'])}`."
    )
    lines.append("")

    # Table 3: Cohort Brand Mention vs Explicit Domain Citation Gap (All-4 & Active-3)
    lines.append("## Table 3. Brand Mention Rate vs. Explicit Domain Citation Gap (All-4 N=52 & Active-3 N=42)")
    lines.append("")
    lines.append("| Brand | Domain | Mentions | All-4 Mention | Active-3 Mention | Explicit Cited Evals | All-4 Explicit | Active-3 Explicit | All-4 Gap | Active-3 Gap | Win Rate | ChatGPT | Gemini | Perplexity | Google AIO |")
    lines.append("| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for b in cit["cohort_brands"]:
        lines.append(
            f"| {b['brand_name']} | `{b['brand_domain']}` | {b['mentions_count']} | {_fmt_pct(b['all4_mention_rate_pct'])} "
            f"| {_fmt_pct(b['active3_mention_rate_pct'])} | {b['explicit_cited_evaluations']} | {_fmt_pct(b['explicit_citation_rate_pct'])} "
            f"| {_fmt_pct(b['active3_explicit_citation_rate_pct'])} | +{b['mention_to_citation_gap_pp']} pp "
            f"| +{b['active3_mention_to_citation_gap_pp']} pp | {_fmt_pct(b['win_rate_pct'])} "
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
        bot_disp = "`Google-Extended`* (control token)" if row["bot"] == "Google-Extended" else f"`{row['bot']}`"
        lines.append(
            f"| {bot_disp} | {row['operator']} | `{row['category']}` | {row['allowed_count']}/{row['verifiable_domains']} "
            f"| {row['blocked_count']} ({row['explicit_disallow_count']} / {row['wildcard_disallow_count']}) | {ci_str} |"
        )
    lines.append("")
    lines.append("- *Note*: `Google-Extended` is a product-level control token (not a standalone crawler) governing both Gemini model training and non-Search Gemini Apps / Vertex AI grounding.")
    lines.append(f"- **Robots Fetch Outcomes**: `{json.dumps(cs['robots_fetch_outcomes'])}`")
    lines.append(f"- **Policy Archetypes**: `{json.dumps(cs['robots_policy_archetypes'])}`")
    lines.append("- **Paired Search-vs-Training Exact McNemar Tests**:")
    mc_keys = {
        "OAI-SearchBot_vs_GPTBot": "t4_mcnemar_oai_searchbot_vs_gptbot",
        "ChatGPT-User_vs_GPTBot": "t4_mcnemar_chatgpt_user_vs_gptbot",
        "Claude-SearchBot_vs_ClaudeBot": "t4_mcnemar_claude_searchbot_vs_claudebot",
        "Claude-User_vs_ClaudeBot": "t4_mcnemar_claude_user_vs_claudebot",
        "PerplexityBot_vs_CCBot": "t4_mcnemar_perplexitybot_vs_ccbot",
        "PerplexityBot_vs_GPTBot": "t4_mcnemar_perplexitybot_vs_gptbot",
    }
    for k, m in aud["paired_search_vs_training_mcnemar"].items():
        lines.append(
            f"  - `{k}`: Search-Allowed & Training-Blocked = **{m['search_allowed_training_blocked']}**, "
            f"Search-Blocked & Training-Allowed = **{m['search_blocked_training_allowed']}**, "
            f"exact `p={_fmt_p(m['p_value'])}` (`p_Holm={_fmt_p(holm_all[mc_keys[k]])}`)"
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
        f"while **{cs['llms_txt_non_compliant_200_count']} ({_fmt_pct(cs['llms_txt_non_compliant_200_rate_pct'])})** returned plain/Markdown text failing `llmstxt.org` structure."
    )
    lines.append(
        f"- **Major Authorities vs. B2B SaaS Vendors `GPTBot` Blocking (Fisher Exact)**: "
        f"Authorities `{ag['authorities_blocked']}/{ag['authorities_total']} ({_fmt_pct(ag['authorities_pct'])})` vs "
        f"SaaS `{ag['saas_blocked']}/{ag['saas_total']} ({_fmt_pct(ag['saas_pct'])})`, `p={_fmt_p(ag['p_value'])}` (`p_Holm={_fmt_p(holm_all['t5_fisher_authorities_vs_saas_gptbot'])}`)."
    )
    lines.append(
        f"- **Major Authorities vs. Cited-3P `/llms.txt` Adoption (Exploratory Trend)**: "
        f"Authorities `{al_c['authorities_valid']}/{al_c['authorities_total']} ({_fmt_pct(al_c['authorities_pct'])})` vs "
        f"Cited-3P `{al_c['cited_3p_valid']}/{al_c['cited_3p_total']} ({_fmt_pct(al_c['cited_3p_pct'])})`, "
        f"`OR={al_c['odds_ratio']}`, raw `p={_fmt_p(al_c['p_value'])}`, 4-test subgroup `p_Holm={_fmt_p(holm_llms['t5_fisher_authorities_vs_cited3p_llms'])}`, global `p_Holm={_fmt_p(holm_all['t5_fisher_authorities_vs_cited3p_llms'])}`."
    )
    lines.append(
        f"- **Major Authorities vs. SaaS `/llms.txt`**: `OR={al_s['odds_ratio']}`, raw `p={_fmt_p(al_s['p_value'])}`, subgroup `p_Holm={_fmt_p(holm_llms['t5_fisher_authorities_vs_saas_llms'])}`; "
        f"**Tech vs Biz SaaS**: `OR={tb['odds_ratio']}`, raw `p={_fmt_p(tb['p_value'])}`; **SaaS vs Pooled 3P**: `OR={sp['odds_ratio']}`, raw `p={_fmt_p(sp['p_value'])}`."
    )
    lines.append("")

    # Table 6: Joint Linkage on Benchmark-Linked Domains (with Medians/IQRs, Exact & Asymp p, Holm p, and 3P-Only Sensitivity)
    jl = aud["benchmark_joint_linkage"]
    s_sb = jl["spearman_citations_vs_search_bots_allowed"]
    s_tb = jl["spearman_citations_vs_training_bots_allowed"]
    mw_l = jl["mann_whitney_citations_llms_present_vs_absent"]
    mw_t = jl["mann_whitney_citations_training_blocked_vs_open"]
    f_me = jl["fisher_multi_engine_cited_vs_llms_txt"]
    p3s = jl["third_party_only_sensitivity"]
    p3_l = p3s["mann_whitney_3p_only_llms_present_vs_absent"]
    p3_t = p3s["mann_whitney_3p_only_training_blocked_vs_open"]

    lines.append(f"## Table 6. Joint Statistical Linkage: 4-Engine Citations vs. `robots.txt` & `/llms.txt` (Benchmark-Linked n={jl['benchmark_domains_audited']})")
    lines.append("")
    lines.append("| Hypothesis Test | Sample & Distribution (Median [IQR]; Mean ± SD) | Statistic | Two-Sided Exact p (Asymp p) | Global 19-Test p_Holm |")
    lines.append("| :--- | :--- | :--- | ---: | ---: |")
    lines.append(
        f"| Citations vs. Search Bots Allowed (Spearman) | n={s_sb['n']} verifiable (39/40 tied at 6/6) | rho={s_sb['rho']} "
        f"| {_fmt_p(s_sb['exact_p_value'])} ({_fmt_p(s_sb['asymptotic_p_value'])}) | {_fmt_p(holm_all['t6_spearman_citations_vs_search_bots'])} |"
    )
    lines.append(
        f"| Citations vs. Training Bots Allowed (Spearman) | n={s_tb['n']} verifiable (35/40 tied at 8/8) | rho={s_tb['rho']} "
        f"| {_fmt_p(s_tb['exact_p_value'])} ({_fmt_p(s_tb['asymptotic_p_value'])}) | {_fmt_p(holm_all['t6_spearman_citations_vs_training_bots'])} |"
    )
    lines.append(
        f"| Citations: Valid `/llms.txt` vs. Absent (Pooled MW U) | Valid n1={mw_l['n1']}: Med {mw_l['median_citations_with_llms']} [{mw_l['iqr_citations_with_llms'][0]}–{mw_l['iqr_citations_with_llms'][1]}], {mw_l['mean_citations_with_llms']}±{mw_l['sd_citations_with_llms']}; "
        f"Absent n2={mw_l['n2']}: Med {mw_l['median_citations_without_llms']} [{mw_l['iqr_citations_without_llms'][0]}–{mw_l['iqr_citations_without_llms'][1]}], {mw_l['mean_citations_without_llms']}±{mw_l['sd_citations_without_llms']} "
        f"| U={mw_l['u_stat']}, r={mw_l['rank_biserial_r']} | {_fmt_p(mw_l['exact_p_value'])} ({_fmt_p(mw_l['asymptotic_p_value'])}) | {_fmt_p(holm_all['t6_mw_citations_llms_present_vs_absent'])} |"
    )
    lines.append(
        f"| Citations: Blocks >=1 Training Bot vs. Open (Pooled MW U) | Blocked n1={mw_t['n1']}: Med {mw_t['median_citations_training_blocked']} [{mw_t['iqr_citations_training_blocked'][0]}–{mw_t['iqr_citations_training_blocked'][1]}], {mw_t['mean_citations_training_blocked']}±{mw_t['sd_citations_training_blocked']}; "
        f"Open n2={mw_t['n2']}: Med {mw_t['median_citations_training_open']} [{mw_t['iqr_citations_training_open'][0]}–{mw_t['iqr_citations_training_open'][1]}], {mw_t['mean_citations_training_open']}±{mw_t['sd_citations_training_open']} "
        f"| U={mw_t['u_stat']}, r={mw_t['rank_biserial_r']} | {_fmt_p(mw_t['exact_p_value'])} ({_fmt_p(mw_t['asymptotic_p_value'])}) | {_fmt_p(holm_all['t6_mw_citations_training_blocked_vs_open'])} |"
    )
    lines.append(
        f"| Multi-Engine Cited (>=2) vs. Valid `/llms.txt` (Fisher Exact) | table={f_me['table']} | OR={f_me['odds_ratio']} "
        f"| {_fmt_p(f_me['p_value'])} (exact) | {_fmt_p(holm_all['t6_fisher_multi_engine_vs_llms'])} |"
    )
    lines.append(
        f"| *Sensitivity (3P-Only, n=33)*: Valid `/llms.txt` vs. Absent (MW U) | Valid n1={p3_l['n1']}: Med {p3_l['group_with_llms']['median']} [{p3_l['group_with_llms']['q25']}–{p3_l['group_with_llms']['q75']}], {p3_l['group_with_llms']['mean']}±{p3_l['group_with_llms']['sd']}; "
        f"Absent n2={p3_l['n2']}: Med {p3_l['group_without_llms']['median']} [{p3_l['group_without_llms']['q25']}–{p3_l['group_without_llms']['q75']}], {p3_l['group_without_llms']['mean']}±{p3_l['group_without_llms']['sd']} "
        f"| U={p3_l['u_stat']}, r={p3_l['rank_biserial_r']} | {_fmt_p(p3_l['exact_p_value'])} ({_fmt_p(p3_l['asymptotic_p_value'])}) | sensitivity |"
    )
    lines.append(
        f"| *Sensitivity (3P-Only, n=34)*: Blocks >=1 Training Bot vs. Open (MW U) | Blocked n1={p3_t['n1']}: Med {p3_t['group_training_blocked']['median']} [{p3_t['group_training_blocked']['q25']}–{p3_t['group_training_blocked']['q75']}], {p3_t['group_training_blocked']['mean']}±{p3_t['group_training_blocked']['sd']}; "
        f"Open n2={p3_t['n2']}: Med {p3_t['group_training_open']['median']} [{p3_t['group_training_open']['q25']}–{p3_t['group_training_open']['q75']}], {p3_t['group_training_open']['mean']}±{p3_t['group_training_open']['sd']} "
        f"| U={p3_t['u_stat']}, r={p3_t['rank_biserial_r']} | {_fmt_p(p3_t['exact_p_value'])} ({_fmt_p(p3_t['asymptotic_p_value'])}) | sensitivity |"
    )
    lines.append("")
    cbot = jl["cited_domain_bot_allow_rates"]
    lines.append(
        f"- **Engine-Matched Crawler / Control-Token Allow Rates Among Cited Domains**: "
        f"ChatGPT-cited domains allow `OAI-SearchBot` in **{cbot['chatgpt_cited_oai_searchbot_allowed']}/{cbot['chatgpt_cited_verifiable']} ({_fmt_pct(cbot['chatgpt_cited_oai_searchbot_allow_pct'])})** "
        f"and `GPTBot` in **{cbot['chatgpt_cited_gptbot_allowed']}/{cbot['chatgpt_cited_verifiable']} ({_fmt_pct(cbot['chatgpt_cited_gptbot_allow_pct'])})**; "
        f"Perplexity-cited domains allow `PerplexityBot` in **{cbot['perplexity_cited_perplexitybot_allowed']}/{cbot['perplexity_cited_verifiable']} ({_fmt_pct(cbot['perplexity_cited_perplexitybot_allow_pct'])})** "
        f"(sole exception: `{', '.join(cbot['perplexity_cited_perplexitybot_blocked_domains'])}`); "
        f"Gemini-cited domains allow `Google-Extended` in **{cbot['gemini_cited_google_extended_allowed']}/{cbot['gemini_cited_verifiable']} ({_fmt_pct(cbot['gemini_cited_google_extended_allow_pct'])})**."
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

    cit = compute_four_engine_citation_metrics(citation_payload)
    aud = compute_crawler_and_llms_statistics(audit_payload)
    mt = compute_multiple_testing_adjustments(cit, aud)

    results = {
        "schema_version": "ai_seo.reproduce_results.v1",
        "package_version": "0.1.1",
        "citation_dataset_provenance": citation_payload.get("provenance"),
        "crawler_audit_provenance": audit_payload.get("provenance"),
        "four_engine_citation_benchmark": cit,
        "live_ai_crawler_and_llms_audit": aud,
        "multiple_testing_holm_bonferroni": mt,
    }

    md = render_paper_tables_markdown(results)
    if out_json_path is not None:
        out_json_path.parent.mkdir(parents=True, exist_ok=True)
        out_json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if out_md_path is not None:
        out_md_path.parent.mkdir(parents=True, exist_ok=True)
        out_md_path.write_text(md, encoding="utf-8")
    return results
