"""Unit tests for four-engine GEO/AEO citation metrics and exact statistical tests."""

from __future__ import annotations

import math

from ai_seo.citation_metrics import (
    compute_four_engine_citation_metrics,
    descriptive_stats,
    fisher_exact_two_sided,
    holm_bonferroni_adjust,
    jaccard_similarity,
    mann_whitney_u_test,
    mcnemar_exact_two_sided,
    normalize_root_domain,
    safe_pct,
    spearman_rank_correlation,
    wilson_ci_95,
)


def test_normalize_root_domain_and_null_honest_helpers() -> None:
    assert normalize_root_domain("https://www.Klaviyo.com/pricing?utm=1#top") == "klaviyo.com"
    assert normalize_root_domain("http://docs.stripe.com:443/api") == "docs.stripe.com"
    assert safe_pct(0, 0) is None
    assert safe_pct(3, 4) == 75.0
    assert wilson_ci_95(0, 0) == (None, None)
    lo, hi = wilson_ci_95(50, 100)
    assert lo is not None and hi is not None
    assert 40.0 < lo < 41.0 and 59.0 < hi < 60.0
    assert jaccard_similarity(set(), set()) is None
    assert jaccard_similarity({"a.com", "b.com"}, {"b.com", "c.com"}) == round(1 / 3, 4)


def test_fisher_exact_matches_textbook_lady_tasting_tea() -> None:
    # Classic 2x2 table [[3, 1], [1, 3]]: two-sided Fisher exact p = 0.485714...
    res = fisher_exact_two_sided(3, 1, 1, 3)
    assert math.isclose(res["p_value"], 17 / 35, rel_tol=1e-4)
    assert res["odds_ratio"] == 9.0

    # Strongly separated table [[91, 59], [44, 118]] (Perplexity vs ChatGPT 3P share)
    res_sig = fisher_exact_two_sided(91, 59, 44, 118)
    assert res_sig["p_value"] < 1e-8
    assert res_sig["odds_ratio"] > 4.0

    # Degenerate zero-row table returns Null-Honest None
    assert fisher_exact_two_sided(0, 0, 5, 5)["p_value"] is None


def test_mcnemar_exact_mann_whitney_and_spearman() -> None:
    # Exact binomial two-sided test: 10 vs 0 discordant pairs -> p = 2 * (1/2)^10 = 0.001953125
    mc = mcnemar_exact_two_sided(10, 0)
    assert math.isclose(mc["p_value"], 2 / 1024, rel_tol=1e-5)
    assert mcnemar_exact_two_sided(0, 0)["p_value"] is None

    # Mann-Whitney U clearly separated distributions (exact combinatorial DP: 2 / C(10,5) = 2/252)
    mw = mann_whitney_u_test([10.0, 11.0, 12.0, 13.0, 14.0], [1.0, 2.0, 3.0, 4.0, 5.0])
    assert mw["u_stat"] == 25.0
    assert mw["rank_biserial_r"] == 1.0
    assert mw["p_value_method"] == "exact_combinatorial_midrank"
    assert math.isclose(mw["exact_p_value"], 2 / 252, rel_tol=1e-4)
    assert mw["asymptotic_p_value"] < 0.02
    assert mann_whitney_u_test([], [1.0])["p_value"] is None
    assert mann_whitney_u_test([1.0, 1.0], [1.0, 1.0])["p_value"] == 1.0

    # Spearman exact permutation on heavily tied discrete vector (39/40 tied -> exact p = 1.0)
    sp_tied = spearman_rank_correlation([1.0] * 39 + [1.0], [6.0] * 39 + [0.0])
    assert sp_tied["rho"] is None
    sp_tied2 = spearman_rank_correlation([1.0] * 38 + [2.0, 2.0], [6.0] * 39 + [0.0])
    assert sp_tied2["p_value_method"] == "exact_permutation"
    assert sp_tied2["exact_p_value"] is not None

    # Spearman monotonic perfect & inverse & constant
    sp_pos = spearman_rank_correlation([1, 2, 3, 4, 5], [10, 20, 30, 40, 50])
    assert sp_pos["rho"] == 1.0 and sp_pos["asymptotic_p_value"] == 0.0
    sp_neg = spearman_rank_correlation([1, 2, 3, 4, 5, 6], [60, 50, 42, 31, 19, 5])
    assert sp_neg["rho"] == -1.0 and sp_neg["asymptotic_p_value"] == 0.0
    assert spearman_rank_correlation([1, 1, 1], [1, 2, 3])["rho"] is None
    assert spearman_rank_correlation([1, 2], [1, 2])["rho"] is None

    # Descriptive stats & Holm-Bonferroni step-down adjustment
    ds = descriptive_stats([1.0, 2.0, 2.0, 4.0, 10.0])
    assert ds["median"] == 2.0 and ds["q25"] == 2.0 and ds["q75"] == 4.0 and ds["iqr"] == 2.0
    assert descriptive_stats([])["median"] is None
    hb = holm_bonferroni_adjust({"a": 0.001, "b": 0.02, "c": 0.04, "d": None})
    assert math.isclose(hb["a"], 0.003, rel_tol=1e-4)
    assert math.isclose(hb["b"], 0.04, rel_tol=1e-4)
    assert math.isclose(hb["c"], 0.04, rel_tol=1e-4)
    assert hb["d"] is None


def test_compute_four_engine_citation_metrics_null_honest_on_untriggered_engine() -> None:
    payload = {
        "cohort_brands": [
            {
                "brand_slug": "alpha",
                "brand_name": "Alpha",
                "brand_domain": "alpha.example",
                "mentions_count": 2,
                "evaluations_count": 4,
                "explicit_citation_rate": 25.0,
                "win_rate": 50.0,
                "wins_count": 2,
                "avg_position": 1.0,
                "total_cited_urls": 4,
                "chatgpt_rate": 100.0,
                "gemini_rate": 0.0,
                "perplexity_rate": 100.0,
            }
        ],
        "top_third_party_domains": [{"root_domain": "reviews.example", "citation_count": 2}],
        "observations": [
            {
                "prompt_id": "P01",
                "prompt_intent": "best_list",
                "engine": "google_aio",
                "brands_mentioned_in_cohort": "",
                "first_mentioned_cohort_brand": "",
                "total_citations": 0,
                "own_citations": 0,
                "competitor_citations": 0,
                "third_party_citations": 0,
                "top_third_party_root_domains": "",
                "query_fan_out_count": 0,
            },
            {
                "prompt_id": "P01",
                "prompt_intent": "best_list",
                "engine": "chatgpt",
                "brands_mentioned_in_cohort": "alpha",
                "first_mentioned_cohort_brand": "alpha",
                "total_citations": 5,
                "own_citations": 3,
                "competitor_citations": 1,
                "third_party_citations": 1,
                "top_third_party_root_domains": "reviews.example",
                "query_fan_out_count": 3,
            },
            {
                "prompt_id": "P01",
                "prompt_intent": "best_list",
                "engine": "gemini",
                "brands_mentioned_in_cohort": "",
                "first_mentioned_cohort_brand": "",
                "total_citations": 0,
                "own_citations": 0,
                "competitor_citations": 0,
                "third_party_citations": 0,
                "top_third_party_root_domains": "",
                "query_fan_out_count": 0,
            },
            {
                "prompt_id": "P01",
                "prompt_intent": "best_list",
                "engine": "perplexity",
                "brands_mentioned_in_cohort": "alpha",
                "first_mentioned_cohort_brand": "alpha",
                "total_citations": 5,
                "own_citations": 1,
                "competitor_citations": 0,
                "third_party_citations": 4,
                "top_third_party_root_domains": "reviews.example|blog.example",
                "query_fan_out_count": 0,
            },
        ],
    }
    res = compute_four_engine_citation_metrics(payload)
    aio = next(e for e in res["by_engine"] if e["engine"] == "google_aio")
    assert aio["triggered_responses"] == 0
    assert aio["third_party_share_pct"] is None
    assert res["pairwise_top1_agreement"]["google_aio_vs_chatgpt"]["agreement_pct"] is None
    assert res["pairwise_top1_agreement"]["chatgpt_vs_perplexity"]["agreement_pct"] == 100.0
    assert res["pairwise_domain_jaccard"]["chatgpt_vs_perplexity"]["jaccard_index"] == 0.5
    assert res["cohort_brands"][0]["google_aio_triggered_rate_pct"] is None
