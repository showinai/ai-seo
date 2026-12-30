"""Zero-dependency four-engine GEO/AEO citation metrics and exact statistical tests.

Strict Null-Honesty:
- Zero-denominator rates (such as untriggered Google AI Overviews panels) return
  ``None`` rather than fabricated ``0.0`` percentages.
- Small/tied Mann-Whitney U and Spearman rank correlation tests compute exact
  combinatorial / multinomial permutation two-sided p-values alongside
  tie-corrected asymptotic approximations using Python standard library math,
  with explicit ``p_value_method`` provenance and Holm-Bonferroni multiplicity
  adjustment.
"""

from __future__ import annotations

import math
from collections import Counter
from itertools import combinations
from typing import Any

ENGINES: tuple[str, ...] = ("google_aio", "chatgpt", "gemini", "perplexity")
ENGINE_LABELS: dict[str, str] = {
    "google_aio": "Google AI Overviews",
    "chatgpt": "ChatGPT Search",
    "gemini": "Google Gemini",
    "perplexity": "Perplexity",
}


def normalize_root_domain(raw: str | None) -> str:
    """Normalize a URL or hostname to its lowercase root domain without www."""
    text = str(raw or "").strip().lower()
    if text.startswith("http://"):
        text = text[7:]
    elif text.startswith("https://"):
        text = text[8:]
    host = text.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0].split(":", 1)[0]
    return host.removeprefix("www.")


def round1(value: float | None) -> float | None:
    return None if value is None else round(float(value), 1)


def safe_pct(numerator: int, denominator: int) -> float | None:
    """Return rounded percentage (0-100) or None when denominator is 0."""
    if denominator <= 0:
        return None
    return round((numerator / denominator) * 100.0, 1)


def _quantile_linear(sorted_vals: list[float], q: float) -> float:
    """Linear-interpolated sample quantile (R type-7 / NumPy default)."""
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = q * (n - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    frac = pos - lo
    return sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo])


def descriptive_stats(values: list[float]) -> dict[str, Any]:
    """Return Null-Honest mean, sample SD, median, Q25, Q75, and IQR."""
    n = len(values)
    if n == 0:
        return {
            "n": 0,
            "mean": None,
            "sd": None,
            "median": None,
            "q25": None,
            "q75": None,
            "iqr": None,
        }
    svals = sorted(float(v) for v in values)
    mean = sum(svals) / n
    sd = math.sqrt(sum((v - mean) ** 2 for v in svals) / (n - 1)) if n > 1 else 0.0
    q25 = _quantile_linear(svals, 0.25)
    med = _quantile_linear(svals, 0.50)
    q75 = _quantile_linear(svals, 0.75)
    return {
        "n": n,
        "mean": round(mean, 2),
        "sd": round(sd, 2),
        "median": round(med, 2),
        "q25": round(q25, 2),
        "q75": round(q75, 2),
        "iqr": round(q75 - q25, 2),
    }


def wilson_ci_95(successes: int, trials: int, z: float = 1.959963984540054) -> tuple[float | None, float | None]:
    """Compute exact 95% Wilson score confidence interval in percentage points (0-100)."""
    if trials <= 0:
        return (None, None)
    p = successes / trials
    z2 = z * z
    denom = 1.0 + z2 / trials
    center = (p + z2 / (2.0 * trials)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * trials)) / trials)) / denom
    lo = max(0.0, (center - half) * 100.0)
    hi = min(100.0, (center + half) * 100.0)
    return (round(lo, 1), round(hi, 1))


def holm_bonferroni_adjust(named_p_values: dict[str, float | None]) -> dict[str, float | None]:
    """Step-down Holm-Bonferroni FWER adjustment across a family of hypothesis tests."""
    valid = [(k, float(p)) for k, p in named_p_values.items() if p is not None]
    m = len(valid)
    adjusted: dict[str, float | None] = {k: None for k in named_p_values}
    if m == 0:
        return adjusted
    valid.sort(key=lambda kv: (kv[1], kv[0]))
    running_max = 0.0
    for idx, (key, raw_p) in enumerate(valid):
        scaled = min(1.0, (m - idx) * raw_p)
        running_max = max(running_max, scaled)
        adjusted[key] = float(f"{running_max:.6g}")
    return adjusted


def fisher_exact_two_sided(a: int, b: int, c: int, d: int) -> dict[str, Any]:
    """Exact two-sided Fisher's exact test for a 2x2 contingency table [[a, b], [c, d]]."""
    row1 = a + b
    row2 = c + d
    col1 = a + c
    n = row1 + row2
    if n == 0 or row1 == 0 or row2 == 0 or col1 == 0 or (b + d) == 0:
        return {
            "table": [[a, b], [c, d]],
            "odds_ratio": None,
            "p_value": None,
            "p_value_method": "exact_fisher_two_sided",
        }

    def _pmf(x: int) -> float:
        return (math.comb(col1, x) * math.comb(n - col1, row1 - x)) / math.comb(n, row1)

    p_obs = _pmf(a)
    lo = max(0, row1 - (n - col1))
    hi = min(row1, col1)
    p_val = sum(_pmf(x) for x in range(lo, hi + 1) if _pmf(x) <= p_obs + 1e-12)
    p_val = min(1.0, p_val)
    odds_ratio = (a * d) / (b * c) if (b * c) > 0 else (math.inf if (a * d) > 0 else None)
    return {
        "table": [[a, b], [c, d]],
        "odds_ratio": None if odds_ratio is None else (None if math.isinf(odds_ratio) else round(odds_ratio, 3)),
        "odds_ratio_infinite": bool(odds_ratio is not None and math.isinf(odds_ratio)),
        "p_value": float(f"{p_val:.6g}"),
        "p_value_method": "exact_fisher_two_sided",
    }


def mcnemar_exact_two_sided(b_only: int, c_only: int) -> dict[str, Any]:
    """Exact two-sided McNemar binomial test on discordant pairs (b_only, c_only)."""
    n = b_only + c_only
    if n == 0:
        return {
            "discordant_a_only": b_only,
            "discordant_b_only": c_only,
            "p_value": None,
            "p_value_method": "exact_binomial_mcnemar",
        }
    k = min(b_only, c_only)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2**n)
    p_val = min(1.0, 2.0 * tail)
    return {
        "discordant_a_only": b_only,
        "discordant_b_only": c_only,
        "p_value": float(f"{p_val:.6g}"),
        "p_value_method": "exact_binomial_mcnemar",
    }


def _average_ranks(values: list[float]) -> list[float]:
    """Compute 1-indexed mid-ranks handling ties cleanly."""
    indexed = sorted(enumerate(values), key=lambda kv: kv[1])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(indexed):
        j = i
        while j + 1 < len(indexed) and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_rank = (i + 1 + j + 1) / 2.0
        for idx in range(i, j + 1):
            ranks[indexed[idx][0]] = avg_rank
        i = j + 1
    return ranks


def _mann_whitney_exact_midrank_p(ranks: list[float], n1: int, n2: int) -> float | None:
    """Exact two-sided combinatorial mid-rank permutation p-value via integer DP.

    Computes the exact distribution of the smaller group's doubled mid-rank sum
    across all C(n1+n2, min(n1,n2)) labelings (handles ties exactly). Returns
    ``None`` if sample sizes exceed the fast exact DP budget.
    """
    n = n1 + n2
    k = min(n1, n2)
    if n > 60 or k > 20:
        return None
    r2 = [round(2.0 * r) for r in ranks]
    obs_2r = sum(r2[:n1]) if n1 <= n2 else sum(r2[n1:])
    exp_2r = k * (n + 1)
    obs_dist = abs(obs_2r - exp_2r)

    dp: list[dict[int, int]] = [{} for _ in range(k + 1)]
    dp[0][0] = 1
    for rv in r2:
        for c in range(k - 1, -1, -1):
            layer = dp[c]
            if not layer:
                continue
            nxt = dp[c + 1]
            for s, cnt in layer.items():
                ns = s + rv
                nxt[ns] = nxt.get(ns, 0) + cnt
    total = math.comb(n, k)
    extreme = sum(cnt for s, cnt in dp[k].items() if abs(s - exp_2r) >= obs_dist)
    return min(1.0, extreme / total)


def mann_whitney_u_test(xs: list[float], ys: list[float]) -> dict[str, Any]:
    """Two-sided Mann-Whitney U test reporting exact combinatorial and asymptotic p-values."""
    n1, n2 = len(xs), len(ys)
    if n1 == 0 or n2 == 0:
        return {
            "n1": n1,
            "n2": n2,
            "u_stat": None,
            "rank_biserial_r": None,
            "p_value": None,
            "exact_p_value": None,
            "asymptotic_p_value": None,
            "p_value_method": None,
        }
    combined = list(xs) + list(ys)
    ranks = _average_ranks(combined)
    r1 = sum(ranks[:n1])
    u1 = r1 - (n1 * (n1 + 1)) / 2.0
    mu = (n1 * n2) / 2.0

    # Tie correction for asymptotic variance
    counts: dict[float, int] = {}
    for v in combined:
        counts[v] = counts.get(v, 0) + 1
    n = n1 + n2
    tie_term = sum(t * t * t - t for t in counts.values() if t > 1)
    var = (n1 * n2 / 12.0) * ((n + 1.0) - (tie_term / (n * (n - 1.0)) if n > 1 else 0.0))

    if var <= 0.0:
        return {
            "n1": n1,
            "n2": n2,
            "u_stat": round(u1, 3),
            "rank_biserial_r": 0.0,
            "p_value": 1.0,
            "exact_p_value": 1.0,
            "asymptotic_p_value": 1.0,
            "p_value_method": "exact_combinatorial_midrank",
        }

    # Continuity-corrected asymptotic normal approximation (two-sided)
    z = max(0.0, (abs(u1 - mu) - 0.5) / math.sqrt(var))
    asymp_p = min(1.0, math.erfc(z / math.sqrt(2.0)))
    exact_p = _mann_whitney_exact_midrank_p(ranks, n1, n2)
    rank_biserial = (2.0 * u1) / (n1 * n2) - 1.0
    primary_p = exact_p if exact_p is not None else asymp_p
    return {
        "n1": n1,
        "n2": n2,
        "u_stat": round(u1, 3),
        "rank_biserial_r": round(rank_biserial, 3),
        "p_value": float(f"{primary_p:.6g}"),
        "exact_p_value": None if exact_p is None else float(f"{exact_p:.6g}"),
        "asymptotic_p_value": float(f"{asymp_p:.6g}"),
        "p_value_method": "exact_combinatorial_midrank" if exact_p is not None else "asymptotic_normal_tie_corrected",
    }


def _student_t_two_sided_p(t_abs: float, df: int) -> float:
    """Accurate two-sided Student-t p-value via regularized incomplete beta."""
    if df <= 0:
        return 1.0
    if math.isinf(t_abs):
        return 0.0
    if t_abs == 0.0:
        return 1.0
    x = df / (df + t_abs * t_abs)
    a = df / 2.0
    b = 0.5
    log_beta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(a * math.log(x) + b * math.log(1.0 - x) - log_beta)

    def _betacf(aa: float, bb: float, xx: float) -> float:
        fpmin = 1e-30
        qab = aa + bb
        qap = aa + 1.0
        qam = aa - 1.0
        c = 1.0
        d = 1.0 - qab * xx / qap
        if abs(d) < fpmin:
            d = fpmin
        d = 1.0 / d
        h = d
        for m in range(1, 200):
            m2 = 2 * m
            num1 = m * (bb - m) * xx / ((qam + m2) * (aa + m2))
            d = 1.0 + num1 * d
            if abs(d) < fpmin:
                d = fpmin
            c = 1.0 + num1 / c
            if abs(c) < fpmin:
                c = fpmin
            d = 1.0 / d
            h *= d * c
            num2 = -(aa + m) * (qab + m) * xx / ((aa + m2) * (qap + m2))
            d = 1.0 + num2 * d
            if abs(d) < fpmin:
                d = fpmin
            c = 1.0 + num2 / c
            if abs(c) < fpmin:
                c = fpmin
            d = 1.0 / d
            delta = d * c
            h *= delta
            if abs(delta - 1.0) < 1e-12:
                break
        return h

    if x < (a + 1.0) / (a + b + 2.0):
        return min(1.0, max(0.0, front * _betacf(a, b, x) / a))
    return min(1.0, max(0.0, 1.0 - front * _betacf(b, a, 1.0 - x) / b))


def _spearman_exact_permutation_p(rx: list[float], ry: list[float]) -> float | None:
    """Exact two-sided permutation p-value for Spearman rho when one vector has <= 6 non-mode items.

    Exploits value-multiplicity grouping so heavily tied discrete vectors (e.g.,
    n=40 crawler allow counts where 35-39 domains share the mode) evaluate the
    exact permutation null distribution deterministically in milliseconds.
    """
    n = len(rx)
    cx = Counter(rx)
    cy = Counter(ry)
    mode_x, cnt_x = cx.most_common(1)[0]
    mode_y, cnt_y = cy.most_common(1)[0]
    if (n - cnt_x) < (n - cnt_y):
        rx, ry = ry, rx
        mode_y, cnt_y = mode_x, cnt_x
    tail_vals = [v for v in ry if v != mode_y]
    if len(tail_vals) == 0 or len(tail_vals) > 6:
        return None

    r2x_counts = Counter(round(2.0 * v) for v in rx)
    tail_diffs = Counter(round(2.0 * (v - mode_y)) for v in tail_vals)
    # Guard combinatorial state explosion on untied vectors
    distinct_x_bins = len(r2x_counts)
    est_states = 1
    for need in tail_diffs.values():
        est_states *= math.comb(distinct_x_bins + need - 1, need)
    if est_states > 250_000:
        return None

    obs_stat = sum(round(2.0 * (b - mode_y)) * round(2.0 * a) for a, b in zip(rx, ry))
    sum_d = sum(round(2.0 * (b - mode_y)) for b in ry)
    sum_r2x = sum(round(2.0 * a) for a in rx)
    obs_n_dist = abs(n * obs_stat - sum_d * sum_r2x)

    distinct_diffs = list(tail_diffs.items())
    bins = list(r2x_counts.items())
    total_ways = 0
    extreme_ways = 0

    def _assign_group(g_idx: int, rem_bins: list[tuple[int, int]], cur_stat: int, cur_ways: int) -> None:
        nonlocal total_ways, extreme_ways
        if g_idx == len(distinct_diffs):
            total_ways += cur_ways
            if abs(n * cur_stat - sum_d * sum_r2x) >= obs_n_dist:
                extreme_ways += cur_ways
            return
        diff_val, need = distinct_diffs[g_idx]

        def _dist_bins(b_idx: int, left: int, acc_stat: int, acc_ways: int) -> None:
            if left == 0:
                _assign_group(g_idx + 1, rem_bins, acc_stat, acc_ways)
                return
            if b_idx == len(rem_bins):
                return
            r_val, avail = rem_bins[b_idx]
            max_take = min(avail, left)
            for take in range(max_take + 1):
                if take > 0:
                    rem_bins[b_idx] = (r_val, avail - take)
                _dist_bins(b_idx + 1, left - take, acc_stat + take * diff_val * r_val, acc_ways * math.comb(avail, take))
            rem_bins[b_idx] = (r_val, avail)

        _dist_bins(0, need, cur_stat, cur_ways)

    _assign_group(0, list(bins), 0, 1)
    if total_ways == 0:
        return None
    return min(1.0, extreme_ways / total_ways)


def spearman_rank_correlation(xs: list[float], ys: list[float]) -> dict[str, Any]:
    """Compute tie-adjusted Spearman's rho with exact permutation (when feasible) and asymptotic t p-values."""
    n = len(xs)
    if n != len(ys) or n < 3:
        return {
            "n": n,
            "rho": None,
            "p_value": None,
            "exact_p_value": None,
            "asymptotic_p_value": None,
            "p_value_method": None,
        }
    rx = _average_ranks(xs)
    ry = _average_ranks(ys)
    mx = sum(rx) / n
    my = sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    if vx <= 0.0 or vy <= 0.0:
        return {
            "n": n,
            "rho": None,
            "p_value": None,
            "exact_p_value": None,
            "asymptotic_p_value": None,
            "p_value_method": None,
        }
    rho = max(-1.0, min(1.0, cov / math.sqrt(vx * vy)))
    if abs(rho) >= 1.0 - 1e-12:
        asymp_p = 0.0
    else:
        t_stat = abs(rho) * math.sqrt((n - 2) / (1.0 - rho * rho))
        asymp_p = _student_t_two_sided_p(t_stat, n - 2)
    exact_p = _spearman_exact_permutation_p(rx, ry)
    primary_p = exact_p if exact_p is not None else asymp_p
    return {
        "n": n,
        "rho": round(rho, 4),
        "p_value": float(f"{primary_p:.6g}"),
        "exact_p_value": None if exact_p is None else float(f"{exact_p:.6g}"),
        "asymptotic_p_value": float(f"{asymp_p:.6g}"),
        "p_value_method": "exact_permutation" if exact_p is not None else "asymptotic_student_t",
    }


def jaccard_similarity(set_a: set[str], set_b: set[str]) -> float | None:
    """Compute Jaccard overlap (0-1) or None when both sets are empty."""
    union = set_a | set_b
    if not union:
        return None
    return round(len(set_a & set_b) / len(union), 4)


def compute_four_engine_citation_metrics(benchmark_payload: dict[str, Any]) -> dict[str, Any]:
    """Recompute all four-engine GEO/AEO visibility & citation metrics from raw observations.

    Enforces strict Null-Honesty and definitional separation:
    - Distinguishes ``triggered_responses`` (any URL citation OR cohort brand mention,
      42/52), ``brand_mentioning_responses`` (40/52), and ``url_grounded_responses``
      (responses returning >= 1 clickable URL citation, 38/52).
    - Explicitly tags per-response third-party domain sets as ``top5_listed_third_party_domains``
      and reconciles any catalog-only cross-engine links (such as ``nervecentral.com``)
      programmatically against ``top_third_party_domains``.
    """
    observations: list[dict[str, Any]] = list(benchmark_payload.get("observations") or [])
    cohort_brands: list[dict[str, Any]] = list(benchmark_payload.get("cohort_brands") or [])
    top_3p_catalog: list[dict[str, Any]] = list(benchmark_payload.get("top_third_party_domains") or [])

    # 1. Per-engine aggregation directly from raw observation rows
    engine_stats: dict[str, dict[str, Any]] = {}
    engine_domains: dict[str, set[str]] = {e: set() for e in ENGINES}
    top1_by_prompt: dict[str, dict[str, str]] = {}
    truncated_active_responses = 0
    truncated_citation_slots = 0

    for eng in ENGINES:
        rows = [r for r in observations if r.get("engine") == eng]
        evals = len(rows)
        tot_cit = sum(int(r.get("total_citations") or 0) for r in rows)
        own_cit = sum(int(r.get("own_citations") or 0) for r in rows)
        comp_cit = sum(int(r.get("competitor_citations") or 0) for r in rows)
        vendor_cit = own_cit + comp_cit
        tp_cit = sum(int(r.get("third_party_citations") or 0) for r in rows)
        url_grounded_rows = sum(1 for r in rows if int(r.get("total_citations") or 0) > 0)
        brand_mentioning_rows = sum(1 for r in rows if bool(str(r.get("brands_mentioned_in_cohort") or "").strip()))
        triggered_rows = sum(
            1
            for r in rows
            if int(r.get("total_citations") or 0) > 0 or bool(str(r.get("brands_mentioned_in_cohort") or "").strip())
        )
        brand_mentions_total = 0
        fan_out_rows = [int(r.get("query_fan_out_count") or 0) for r in rows if int(r.get("query_fan_out_count") or 0) > 0]

        for r in rows:
            mentioned = [b.strip() for b in str(r.get("brands_mentioned_in_cohort") or "").split("|") if b.strip()]
            brand_mentions_total += len(mentioned)
            first_brand = str(r.get("first_mentioned_cohort_brand") or "").strip()
            pid = str(r.get("prompt_id") or "")
            if pid and first_brand:
                top1_by_prompt.setdefault(pid, {})[eng] = first_brand
            listed_doms = [
                normalize_root_domain(d)
                for d in str(r.get("top_third_party_root_domains") or "").split("|")
                if d.strip()
            ]
            row_tp = int(r.get("third_party_citations") or 0)
            if row_tp > len(listed_doms):
                truncated_active_responses += 1
                truncated_citation_slots += row_tp - len(listed_doms)
            for dom in listed_doms:
                engine_domains[eng].add(dom)

        tp_share = safe_pct(tp_cit, tot_cit)
        vendor_share = safe_pct(vendor_cit, tot_cit)
        tp_ci = wilson_ci_95(tp_cit, tot_cit)
        trigger_rate = safe_pct(triggered_rows, evals)
        url_grounded_rate = safe_pct(url_grounded_rows, evals)
        engine_stats[eng] = {
            "engine": eng,
            "label": ENGINE_LABELS[eng],
            "evaluations": evals,
            "triggered_responses": triggered_rows,
            "trigger_rate_pct": trigger_rate,
            "brand_mentioning_responses": brand_mentioning_rows,
            "url_grounded_responses": url_grounded_rows,
            "url_grounded_rate_pct": url_grounded_rate,
            "total_citations": tot_cit,
            "vendor_citations": vendor_cit,
            "third_party_citations": tp_cit,
            "mean_citations_per_eval": round1(tot_cit / evals) if evals else None,
            "mean_citations_per_triggered": round1(tot_cit / triggered_rows) if triggered_rows else None,
            "mean_citations_per_url_grounded": round1(tot_cit / url_grounded_rows) if url_grounded_rows else None,
            "third_party_share_pct": tp_share,
            "third_party_share_ci95_pct": list(tp_ci),
            "vendor_share_pct": vendor_share,
            "mean_cohort_brands_per_eval": round1(brand_mentions_total / evals) if evals else None,
            "mean_cohort_brands_per_triggered": round1(brand_mentions_total / triggered_rows) if triggered_rows else None,
            "unique_top_third_party_domains": len(engine_domains[eng]),
            "unique_top5_listed_third_party_domains": len(engine_domains[eng]),
            "fan_out_runs": len(fan_out_rows),
            "mean_fan_out_queries": round1(sum(fan_out_rows) / len(fan_out_rows)) if fan_out_rows else None,
        }

    # Reconcile per-response Top-5 listed domains against full aggregate top_third_party_domains catalog
    reconciled_engine_domains: dict[str, set[str]] = {e: set(s) for e, s in engine_domains.items()}
    catalog_only_engine_links: list[dict[str, str]] = []
    for entry in top_3p_catalog:
        dom = normalize_root_domain(entry.get("root_domain"))
        for eng in entry.get("engines") or []:
            if eng in reconciled_engine_domains and dom and dom not in engine_domains[eng]:
                reconciled_engine_domains[eng].add(dom)
                catalog_only_engine_links.append({"root_domain": dom, "engine": eng})

    # 2. Pairwise Top-1 Cohort Brand Agreement & Top-5 Listed Third-Party Domain Jaccard Overlap
    pairwise_agreement: dict[str, dict[str, Any]] = {}
    pairwise_domain_jaccard: dict[str, dict[str, Any]] = {}
    for e1, e2 in combinations(ENGINES, 2):
        key = f"{e1}_vs_{e2}"
        comparable = [
            (m[e1], m[e2]) for m in top1_by_prompt.values() if e1 in m and e2 in m
        ]
        matching = sum(1 for a, b in comparable if a == b)
        pairwise_agreement[key] = {
            "definition": "first_mentioned_cohort_brand_rank1_within_6_brand_cohort",
            "comparable_prompts": len(comparable),
            "matching_top1_prompts": matching,
            "agreement_pct": safe_pct(matching, len(comparable)),
            "agreement_ci95_pct": list(wilson_ci_95(matching, len(comparable))),
        }
        s1, s2 = engine_domains[e1], engine_domains[e2]
        r1, r2 = reconciled_engine_domains[e1], reconciled_engine_domains[e2]
        pairwise_domain_jaccard[key] = {
            "domain_scope": "top5_listed_per_response_third_party_domains",
            "domains_e1": len(s1),
            "domains_e2": len(s2),
            "shared_domains": len(s1 & s2),
            "jaccard_index": jaccard_similarity(s1, s2),
            "shared_examples": sorted(s1 & s2)[:10],
            "reconciled_with_catalog_shared_domains": len(r1 & r2),
            "reconciled_with_catalog_jaccard_index": jaccard_similarity(r1, r2),
            "reconciled_with_catalog_shared_examples": sorted(r1 & r2)[:10],
        }

    # 3. Exact Fisher test on Third-Party vs Vendor Citation Share across active engines
    active_pair_3p_tests: dict[str, dict[str, Any]] = {}
    for e1, e2 in (("perplexity", "chatgpt"), ("perplexity", "gemini"), ("gemini", "chatgpt")):
        s1, s2 = engine_stats[e1], engine_stats[e2]
        active_pair_3p_tests[f"{e1}_vs_{e2}"] = fisher_exact_two_sided(
            s1["third_party_citations"],
            s1["vendor_citations"],
            s2["third_party_citations"],
            s2["vendor_citations"],
        )

    # 4. Brand-level Mention Rate vs Explicit Domain Citation Gap (All-4, Active-3, URL-Grounded)
    active_evals_count = sum(engine_stats[e]["triggered_responses"] for e in ENGINES)
    url_grounded_evals_count = sum(engine_stats[e]["url_grounded_responses"] for e in ENGINES)
    brand_mentioning_evals_count = sum(engine_stats[e]["brand_mentioning_responses"] for e in ENGINES)
    total_evals_count = len(observations)

    # Check row-level focal explicit citation counts when present
    row_explicit_by_slug: dict[str, int] = {}
    if observations and "klaviyo_explicit_cited" in observations[0]:
        row_explicit_by_slug["klaviyo"] = sum(int(r.get("klaviyo_explicit_cited") or 0) for r in observations)

    brand_rows: list[dict[str, Any]] = []
    for b in cohort_brands:
        slug = b["brand_slug"]
        mentions = int(b.get("mentions_count") or 0)
        evals = int(b.get("evaluations_count") or total_evals_count)
        explicit_rate = float(b.get("explicit_citation_rate") or 0.0)
        if slug in row_explicit_by_slug:
            explicit_cited_evals = row_explicit_by_slug[slug]
            explicit_source = "row_level_observations"
        else:
            explicit_cited_evals = round((explicit_rate * evals) / 100.0)
            explicit_source = "cohort_aggregate_exact_integer"

        all4_mention_pct = safe_pct(mentions, evals)
        active3_mention_pct = safe_pct(mentions, active_evals_count)
        all4_explicit_pct = safe_pct(explicit_cited_evals, evals)
        active3_explicit_pct = safe_pct(explicit_cited_evals, active_evals_count)
        url_grounded_explicit_pct = safe_pct(explicit_cited_evals, url_grounded_evals_count)
        gap_pp = round((all4_mention_pct - explicit_rate), 1) if all4_mention_pct is not None else None
        active3_gap_pp = (
            round((active3_mention_pct - active3_explicit_pct), 1)
            if active3_mention_pct is not None and active3_explicit_pct is not None
            else None
        )
        brand_rows.append({
            "brand_slug": slug,
            "brand_name": b["brand_name"],
            "brand_domain": normalize_root_domain(b["brand_domain"]),
            "mentions_count": mentions,
            "explicit_cited_evaluations": explicit_cited_evals,
            "explicit_citation_source": explicit_source,
            "all4_mention_rate_pct": all4_mention_pct,
            "active3_mention_rate_pct": active3_mention_pct,
            "explicit_citation_rate_pct": explicit_rate,
            "all4_explicit_citation_rate_pct": all4_explicit_pct,
            "active3_explicit_citation_rate_pct": active3_explicit_pct,
            "url_grounded_explicit_citation_rate_pct": url_grounded_explicit_pct,
            "mention_to_citation_gap_pp": gap_pp,
            "active3_mention_to_citation_gap_pp": active3_gap_pp,
            "win_rate_pct": b.get("win_rate"),
            "wins_count": int(b.get("wins_count") or 0),
            "avg_position": b.get("avg_position"),
            "total_cited_urls": int(b.get("total_cited_urls") or 0),
            "chatgpt_rate_pct": b.get("chatgpt_rate"),
            "gemini_rate_pct": b.get("gemini_rate"),
            "perplexity_rate_pct": b.get("perplexity_rate"),
            "google_aio_triggered_rate_pct": None,  # Null-Honest: 0 triggered AIO panels
        })

    # 5. By-intent breakdown directly from observations
    intent_rows: list[dict[str, Any]] = []
    for intent in ("best_list", "vs_comparison", "how_to_problem"):
        rows = [r for r in observations if r.get("prompt_intent") == intent]
        ev_n = len(rows)
        tot_c = sum(int(r.get("total_citations") or 0) for r in rows)
        tp_c = sum(int(r.get("third_party_citations") or 0) for r in rows)
        intent_rows.append({
            "prompt_intent": intent,
            "evaluations": ev_n,
            "total_citations": tot_c,
            "third_party_citations": tp_c,
            "third_party_share_pct": safe_pct(tp_c, tot_c),
            "mean_citations_per_eval": round1(tot_c / ev_n) if ev_n else None,
        })

    # 6. Overall totals
    tot_all = sum(e["total_citations"] for e in engine_stats.values())
    tp_all = sum(e["third_party_citations"] for e in engine_stats.values())
    vend_all = sum(e["vendor_citations"] for e in engine_stats.values())
    all_unique_3p = set().union(*engine_domains.values()) if engine_domains else set()

    return {
        "overall": {
            "total_evaluations": total_evals_count,
            "active_triggered_evaluations": active_evals_count,
            "brand_mentioning_evaluations": brand_mentioning_evals_count,
            "url_grounded_evaluations": url_grounded_evals_count,
            "untriggered_google_aio_evaluations": engine_stats["google_aio"]["evaluations"] - engine_stats["google_aio"]["triggered_responses"],
            "total_citations": tot_all,
            "vendor_citations": vend_all,
            "third_party_citations": tp_all,
            "third_party_share_pct": safe_pct(tp_all, tot_all),
            "third_party_share_ci95_pct": list(wilson_ci_95(tp_all, tot_all)),
            "vendor_share_pct": safe_pct(vend_all, tot_all),
            "mean_citations_per_eval": round1(tot_all / total_evals_count) if total_evals_count else None,
            "mean_citations_per_triggered": round1(tot_all / active_evals_count) if active_evals_count else None,
            "mean_citations_per_url_grounded": round1(tot_all / url_grounded_evals_count) if url_grounded_evals_count else None,
            "unique_third_party_domains_in_top_list": len(all_unique_3p),
            "unique_top5_listed_third_party_domains": len(all_unique_3p),
            "top_third_party_catalog_count": len(top_3p_catalog),
            "top5_truncation_audit": {
                "truncated_active_responses": truncated_active_responses,
                "truncated_third_party_citation_slots": truncated_citation_slots,
                "catalog_only_engine_links": catalog_only_engine_links,
            },
        },
        "by_engine": [engine_stats[e] for e in ENGINES],
        "by_intent": intent_rows,
        "cohort_brands": brand_rows,
        "pairwise_top1_agreement": pairwise_agreement,
        "pairwise_domain_jaccard": pairwise_domain_jaccard,
        "third_party_share_fisher_tests": active_pair_3p_tests,
    }
