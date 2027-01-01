# `ai-seo`

**Open-source, zero-dependency Python toolkit and reproducible empirical benchmark for AI SEO, Generative Engine Optimization (GEO), Answer Engine Optimization (AEO), four-engine brand citation tracking, AI crawler `robots.txt` auditing, and `llms.txt` validation.**

[![License: MIT](https://img.shields.io/badge/Code-MIT-blue.svg)](LICENSE)
[![Data: CC BY 4.0](https://img.shields.io/badge/Data-CC%20BY%204.0-lightgrey.svg)](data/dataset_provenance.json)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Preprint DOI](https://img.shields.io/badge/Preprints.org-10.20944%2Fpreprints202612.3524.v1-orange.svg)](https://doi.org/10.20944/preprints202612.3524.v1)
[![Dataset DOI](https://img.shields.io/badge/Zenodo-10.5281%2Fzenodo.25788824-blue.svg)](https://doi.org/10.5281/zenodo.25788824)

`ai-seo` provides deterministic, auditable instrumentation for measuring **AI search visibility** across **ChatGPT Search**, **Perplexity**, **Google AI Overviews**, and **Google Gemini**—combining RFC 9309 `robots.txt` auditing across 14 search-grounding and model-training AI crawlers, `llmstxt.org` Markdown specification validation with soft-404 HTML detection, and exact non-parametric hypothesis tests built solely on the Python standard library.

---

## Key Capabilities

1. **14-Bot AI Crawler `robots.txt` Governance Auditor (`ai_seo.robots_ai_audit`)**
   - Full RFC 9309 longest-match & `Allow`-tie-break evaluation (UTF-8 BOM safe).
   - Explicitly partitions **6 AI Search Grounding / Live User-Fetch bots** (`OAI-SearchBot`, `ChatGPT-User`, `PerplexityBot`, `Perplexity-User`, `Claude-SearchBot`, `Claude-User`) from **8 AI Model Training crawlers** (`GPTBot`, `ClaudeBot`, `Google-Extended`, `CCBot`, `Bytespider`, `Meta-ExternalAgent`, `Amazonbot`, `Applebot-Extended`).
   - Classifies every domain into transparent policy archetypes (`open_all`, `selective_search_only`, `mixed_partial`, `block_all_ai`, `no_robots_txt`, `unverifiable_waf`, `unverifiable_error`).
2. **Deterministic `llmstxt.org` Validator & Soft-404 Detector (`ai_seo.llms_txt_validator`)**
   - Validates `/llms.txt` and `/llms-full.txt` structure (`# H1` title, `> blockquote` summary, `## H2` sections, Markdown `[title](url)` link lists, and `## Optional` sections).
   - Catches both **soft-404 HTML SPA fallbacks** masquerading as `HTTP 200` and **plain-text spec drift** (e.g., missing `# H1` or bare-URL lists).
3. **Null-Honest Four-Engine Brand Citation & Agreement Metrics (`ai_seo.citation_metrics`)**
   - Computes engine-level Mention Rate, Explicit Domain Citation Rate, Mention-to-Citation Gap, Third-Party vs. Vendor Citation Share, Pairwise Top-1 Brand Agreement, and Cited-Domain Jaccard Overlap.
   - Zero-denominator panels (such as untriggered Google AI Overviews) are reported strictly as `null` (`None`), never coerced to `0.0`.
   - Zero-dependency exact statistical tests: 95% Wilson score intervals, two-sided exact Fisher's test, exact McNemar binomial test, tie-corrected Mann-Whitney U with rank-biserial *r*, and tie-adjusted Spearman's *ρ*.
4. **Polite, SSRF-Safe Live Collector (`ai_seo.live_auditor`)**
   - Strict SSRF DNS guard (blocks loopback, private RFC 1918, link-local/metadata, CGNAT, and ULA ranges), bounded streaming `gzip`/`deflate` decompression (`<= 512 KiB`), and **zero WAF bypass** (`HTTP 403/429`/challenge responses are coded honestly as `waf_blocked` and excluded from allow/disallow denominators).

---

## Installation

```bash
pip install ai-seo
```

For local development and running the test suite:

```bash
git clone https://github.com/showinai/ai-seo.git
cd ai-seo
pip install -e ".[dev]"
pytest --cov=ai_seo
```

---

## CLI Quickstart

### 1. Audit a Domain's AI Crawler `robots.txt` and `/llms.txt`

```bash
ai-seo audit klaviyo.com
```

### 2. Validate `/llms.txt` (Local File or Live Domain)

```bash
# Offline validation (exits 0 if spec-compliant, 1 otherwise)
ai-seo llms-txt --file ./llms.txt

# Live HTTPS validation
ai-seo llms-txt --domain docs.stripe.com --endpoint /llms.txt
```

### 3. Deterministically Reproduce All Paper Tables & Statistics

```bash
ai-seo reproduce \
  --citation-data data/email_marketing_4engine_2026_12.json \
  --audit-data data/live_ai_crawler_llms_audit_2026_12.json \
  --out-json outputs/reproduce_results.json \
  --out-md outputs/paper_tables.md
```

---

## Python API Example

```python
from ai_seo import audit_robots_text, validate_llms_txt_content

robots = """
User-agent: GPTBot
Disallow: /

User-agent: OAI-SearchBot
Allow: /
"""
rob = audit_robots_text("example.com", robots)
print(rob.policy_archetype)               # "selective_search_only"
print(rob.bot_decisions["GPTBot"].allowed)         # False
print(rob.bot_decisions["OAI-SearchBot"].allowed)  # True

llms = validate_llms_txt_content(
    "example.com",
    "# Example\n\n> Concise product overview.\n\n## Docs\n- [API](https://example.com/api)\n",
)
print(llms.grade, llms.spec_compliant)    # "strict_pass" True
```

---

## Bundled Reproducible Empirical Datasets (December 2026)

All bundled datasets are 100% public, CC BY 4.0 licensed, SHA-256 checksummed in [`data/dataset_provenance.json`](data/dataset_provenance.json), and contain zero private customer telemetry:

- [`data/email_marketing_4engine_2026_12.json`](data/email_marketing_4engine_2026_12.json): Grounded four-engine AI citation benchmark (`N = 52` evaluations across ChatGPT Search, Perplexity, Google Gemini, and Google AI Overviews; `331` deduplicated citations; `6` email-marketing SaaS cohort brands; `89` unique third-party root domains).
- [`data/live_ai_crawler_llms_audit_2026_12.json`](data/live_ai_crawler_llms_audit_2026_12.json): Live polite HTTPS audit of **`98` public domains** (`54` B2B SaaS vendors spanning 9 industries / 8 category groups, `34` AI-cited third-party editorial/documentation publishers, and `10` major media/review/community authorities).

### Summary of Verified Empirical Findings (`outputs/paper_tables.md`)

| Finding | Verified Result | Exact Test / CI |
| :--- | :--- | :--- |
| **Perplexity vs. ChatGPT 3P Citation Share** | Perplexity **60.7%** (`91/150`) vs. ChatGPT **27.2%** (`44/162`) | Fisher `OR = 4.136`, `p = 2.25e-09` |
| **Google AI Overviews Commercial Triggering** | **0/10 (0.0%)** commercial buyer prompts triggered an AIO panel | Null-Honest `N/A (null)` |
| **Consensus Without Convergence** | Active-3 Top-1 Brand Agreement **76.9%–83.3%**, yet 3P Domain Jaccard Overlap **0.0250–0.0952** | Wilson 95% CIs in Table 2 |
| **Mention-to-Citation Gap** | Cohort brands exhibit **+3.9 pp to +30.7 pp** gaps between brand mentions and explicit domain links | Table 3 (`klaviyo.com`: `53.8%` vs. `23.1%`) |
| **Major Authorities vs. SaaS `GPTBot` Blocking** | Major Authorities **37.5%** (`3/8`) vs. B2B SaaS Vendors **0.0%** (`0/52`) | Fisher `p = 0.0016` |
| **Unidirectional Search-vs-Training Separation** | Across all 6 Search-vs-Training bot pairs (`n = 94` verifiable), **0 domains** blocked search bots while allowing training bots | Exact McNemar (`2–4` vs. `0`) |
| **Engine-Matched Crawler Hygiene (Cited Domains)** | ChatGPT-cited domains allow `OAI-SearchBot` in **20/20 (100.0%)**; Perplexity-cited allow `PerplexityBot` in **34/35 (97.1%)** | Table 6 (`n = 40` linked) |
| **`/llms.txt` Adoption & Spec Drift** | **64/92 (69.6%)** valid `/llms.txt` (`63` strict pass); **25/91 (27.5%)** valid `/llms-full.txt`; **0/71 (0.0%)** HTML soft-404s, **7/71 (9.9%)** HTTP-200 structural spec violations | Cited 3P (`78.8%`) vs. Authorities (`28.6%`), Fisher `p = 0.0175` |
| **Cross-Sectional `/llms.txt` Citation Lift (Null Finding)** | Linked domains with `/llms.txt` (`n = 31`, mean `4.32`) vs. absent (`n = 8`, mean `1.62`) show **no statistically significant difference** | Mann-Whitney `U = 148.5`, `r = 0.198`, `p = 0.3807` |

Full camera-ready tables are pre-rendered in [`outputs/paper_tables.md`](outputs/paper_tables.md) and machine-readable JSON in [`outputs/reproduce_results.json`](outputs/reproduce_results.json).

---

## Companion Preprint & Archival Dataset

- **Preprints.org Preprint**: Lucas Vance (2026), *"Generative Engine Optimization and Answer Engine Citation Dynamics: An Empirical Audit of `llms.txt` Adoption, AI Crawler `robots.txt` Governance, and Four-Engine Brand Visibility,"* Preprints.org, DOI: [`10.20944/preprints202612.3524.v1`](https://doi.org/10.20944/preprints202612.3524.v1) ([Manuscript page](https://www.preprints.org/manuscript/202612.3524/v1))
- **Zenodo Archival Dataset (CC BY 4.0)**: DOI [`10.5281/zenodo.25788824`](https://doi.org/10.5281/zenodo.25788824) ([Record 25788824](https://zenodo.org/records/25788824))
- **Hugging Face Dataset**: [`showinai/ai-seo-benchmark`](https://huggingface.co/datasets/showinai/ai-seo-benchmark)

## Citation

If you use `ai-seo` or its empirical datasets in research or engineering work, please cite the accompanying preprint and [`CITATION.cff`](CITATION.cff):

```bibtex
@article{vance2026geodynamics,
  author       = {Vance, Lucas},
  title        = {Generative Engine Optimization and Answer Engine Citation Dynamics: An Empirical Audit of llms.txt Adoption, AI Crawler robots.txt Governance, and Four-Engine Brand Visibility},
  journal      = {Preprints.org},
  year         = {2026},
  month        = dec,
  doi          = {10.20944/preprints202612.3524.v1},
  url          = {https://www.preprints.org/manuscript/202612.3524/v1}
}

@software{vance2026aiseo,
  author       = {Vance, Lucas},
  title        = {ai-seo: Reproducible AI SEO, Generative Engine Optimization (GEO), Four-Engine Citation Variance, AI Crawler robots.txt, and llms.txt Evaluation Toolkit},
  year         = {2026},
  month        = dec,
  version      = {0.1.1},
  publisher    = {ShowInAI Research},
  doi          = {10.5281/zenodo.25788824},
  url          = {https://github.com/showinai/ai-seo}
}
```

## License

- **Source code**: [MIT License](LICENSE) (Copyright © 2026 Lucas Vance, ShowInAI Research).
- **Bundled empirical datasets** (`data/*.json`): Creative Commons Attribution 4.0 International (**CC BY 4.0**).
