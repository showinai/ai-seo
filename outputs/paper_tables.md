# Reproducible Empirical Tables — `ai-seo` v0.1.0

> Generated deterministically by `ai-seo reproduce`. Zero synthetic imputation; all unavailable/untriggered/WAF-blocked denominators are reported honestly as `N/A (null)`.

## Table 1. Four-Engine AI Search Grounding & Citation Asymmetry (Email Marketing Benchmark, N=52)

| Engine | Evals | Triggered (%) | Total Citations | Mean Cit/Eval | 3P Citations | 3P Share (95% Wilson CI) | Vendor Share | Unique Top-3P Domains |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Google AI Overviews | 10 | 0/10 (0.0%) | 0 | 0.0 | 0 | N/A (null) | N/A (null) | 0 |
| ChatGPT Search | 15 | 15/15 (100.0%) | 162 | 10.8 | 44 | 27.2% ([20.9%, 34.5%]) | 72.8% | 34 |
| Google Gemini | 12 | 12/12 (100.0%) | 19 | 1.6 | 8 | 42.1% ([23.1%, 63.7%]) | 57.9% | 7 |
| Perplexity | 15 | 15/15 (100.0%) | 150 | 10.0 | 91 | 60.7% ([52.7%, 68.1%]) | 39.3% | 58 |
| **All 4 Engines Combined** | **52** | **42/52** | **331** | **6.4** | **143** | **43.2% ([38.0%, 48.6%])** | **56.8%** | **89** |

- **Exact Fisher's Tests on 3P vs Vendor Share**: Perplexity vs ChatGPT `OR=4.136`, `p=2.25e-09`; Perplexity vs Gemini `OR=2.121`, `p=0.1422`; Gemini vs ChatGPT `OR=1.95`, `p=0.1868`.

## Table 2. Cross-Engine Top-1 Brand Agreement vs. Cited-Domain Jaccard Overlap

| Engine Pair | Comparable Prompts | Matching #1 | Top-1 Agreement (95% CI) | Shared 3P Domains | Jaccard Overlap |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `google_aio_vs_chatgpt` | 0 | 0 | N/A (null) | 0 / (0, 34) | 0.0000 |
| `google_aio_vs_gemini` | 0 | 0 | N/A (null) | 0 / (0, 7) | 0.0000 |
| `google_aio_vs_perplexity` | 0 | 0 | N/A (null) | 0 / (0, 58) | 0.0000 |
| `chatgpt_vs_gemini` | 12 | 10 | 83.3% ([55.2%, 95.3%]) | 1 / (34, 7) | 0.0250 |
| `chatgpt_vs_perplexity` | 13 | 10 | 76.9% ([49.7%, 91.8%]) | 8 / (34, 58) | 0.0952 |
| `gemini_vs_perplexity` | 11 | 9 | 81.8% ([52.3%, 94.9%]) | 2 / (7, 58) | 0.0317 |

## Table 3. Brand Mention Rate vs. Explicit Domain Citation Gap (N=52 All / N=42 Triggered)

| Brand | Domain | Mentions | All-4 Mention Rate | Active-3 Mention Rate | Explicit Citation Rate | Mention-to-Citation Gap | Win Rate | ChatGPT | Gemini | Perplexity | Google AIO |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Klaviyo | `klaviyo.com` | 28 | 53.8% | 66.7% | 23.1% | +30.7 pp | 28.8% | 73.3% | 66.7% | 60.0% | N/A (0/10) |
| Customer.io | `customer.io` | 20 | 38.5% | 47.6% | 11.5% | +27.0 pp | 19.2% | 46.7% | 58.3% | 40.0% | N/A (0/10) |
| ActiveCampaign | `activecampaign.com` | 19 | 36.5% | 45.2% | 15.4% | +21.1 pp | 15.4% | 33.3% | 41.7% | 60.0% | N/A (0/10) |
| Brevo | `brevo.com` | 19 | 36.5% | 45.2% | 15.4% | +21.1 pp | 7.7% | 40.0% | 33.3% | 60.0% | N/A (0/10) |
| Mailchimp | `mailchimp.com` | 12 | 23.1% | 28.6% | 5.8% | +17.3 pp | 0.0% | 20.0% | 25.0% | 40.0% | N/A (0/10) |
| Kit | `kit.com` | 3 | 5.8% | 7.1% | 1.9% | +3.9 pp | 5.8% | 6.7% | 8.3% | 6.7% | N/A (0/10) |

## Table 4. Live `robots.txt` AI Crawler Governance Matrix (Verifiable n=94 / 98 Public Domains)

| Bot | Operator | Category | Allowed | Blocked (Explicit / Wildcard) | Block Rate (95% Wilson CI) |
| :--- | :--- | :--- | ---: | ---: | ---: |
| `OAI-SearchBot` | OpenAI | `search_grounding` | 91/94 | 3 (2 / 1) | 3.2% ([1.1%, 9.0%]) |
| `ChatGPT-User` | OpenAI | `search_grounding` | 91/94 | 3 (2 / 1) | 3.2% ([1.1%, 9.0%]) |
| `PerplexityBot` | Perplexity | `search_grounding` | 91/94 | 3 (2 / 1) | 3.2% ([1.1%, 9.0%]) |
| `Perplexity-User` | Perplexity | `search_grounding` | 92/94 | 2 (1 / 1) | 2.1% ([0.6%, 7.4%]) |
| `Claude-SearchBot` | Anthropic | `search_grounding` | 92/94 | 2 (1 / 1) | 2.1% ([0.6%, 7.4%]) |
| `Claude-User` | Anthropic | `search_grounding` | 92/94 | 2 (1 / 1) | 2.1% ([0.6%, 7.4%]) |
| `GPTBot` | OpenAI | `training` | 89/94 | 5 (4 / 1) | 5.3% ([2.3%, 11.9%]) |
| `ClaudeBot` | Anthropic | `training` | 90/94 | 4 (3 / 1) | 4.3% ([1.7%, 10.4%]) |
| `Google-Extended` | Google | `training` | 91/94 | 3 (2 / 1) | 3.2% ([1.1%, 9.0%]) |
| `CCBot` | Common Crawl | `training` | 87/94 | 7 (6 / 1) | 7.4% ([3.7%, 14.6%]) |
| `Bytespider` | ByteDance | `training` | 83/94 | 11 (10 / 1) | 11.7% ([6.7%, 19.8%]) |
| `Meta-ExternalAgent` | Meta | `training` | 89/94 | 5 (4 / 1) | 5.3% ([2.3%, 11.9%]) |
| `Amazonbot` | Amazon | `training` | 86/94 | 8 (7 / 1) | 8.5% ([4.4%, 15.9%]) |
| `Applebot-Extended` | Apple | `training` | 89/94 | 5 (4 / 1) | 5.3% ([2.3%, 11.9%]) |

- **Robots Fetch Outcomes**: `{"ok": 92, "waf_blocked": 4, "not_found": 2}`
- **Policy Archetypes**: `{"open_all": 78, "selective_search_only": 10, "mixed_partial": 3, "unverifiable_waf": 4, "no_robots_txt": 2, "block_all_ai": 1}`
- **Paired Search-vs-Training Exact McNemar Tests**:
  - `OAI-SearchBot_vs_GPTBot`: Search-Allowed & Training-Blocked = **2**, Search-Blocked & Training-Allowed = **0**, exact `p=0.5000`
  - `ChatGPT-User_vs_GPTBot`: Search-Allowed & Training-Blocked = **2**, Search-Blocked & Training-Allowed = **0**, exact `p=0.5000`
  - `Claude-SearchBot_vs_ClaudeBot`: Search-Allowed & Training-Blocked = **2**, Search-Blocked & Training-Allowed = **0**, exact `p=0.5000`
  - `Claude-User_vs_ClaudeBot`: Search-Allowed & Training-Blocked = **2**, Search-Blocked & Training-Allowed = **0**, exact `p=0.5000`
  - `PerplexityBot_vs_CCBot`: Search-Allowed & Training-Blocked = **4**, Search-Blocked & Training-Allowed = **0**, exact `p=0.1250`
  - `PerplexityBot_vs_GPTBot`: Search-Allowed & Training-Blocked = **2**, Search-Blocked & Training-Allowed = **0**, exact `p=0.5000`

## Table 5. `/llms.txt` Adoption, Spec Compliance & Soft-404 HTML Trap Across Verticals & Roles (n=98)

| Role / Vertical Group | Total | Robots Verifiable | GPTBot Block % | Selective Search-Only % | `/llms.txt` Verifiable | Valid `/llms.txt` (%) | Soft-404 HTML |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **All SaaS Vendors (9 Industries)** | 54 | 52 | 0.0% | 7.7% | 52 | 36/52 (69.2%) | 0 |
| **Cited 3P Editorial/Docs** | 34 | 34 | 5.9% | 8.8% | 33 | 26/33 (78.8%) | 0 |
| **Major Review/Community Authorities** | 10 | 8 | 37.5% | 37.5% | 7 | 2/7 (28.6%) | 0 |
| Commerce & Fintech (Biz) | 6 | 6 | 0.0% | 16.7% | 6 | 3/6 (50.0%) | — |
| Data & AI (Tech) | 6 | 6 | 0.0% | 0.0% | 6 | 6/6 (100.0%) | — |
| Design & Collaboration (Biz) | 6 | 6 | 0.0% | 16.7% | 6 | 3/6 (50.0%) | — |
| Developer & Cloud (Tech) | 6 | 5 | 0.0% | 0.0% | 5 | 3/5 (60.0%) | — |
| Marketing & Growth (Biz) | 12 | 11 | 0.0% | 9.1% | 11 | 6/11 (54.5%) | — |
| Operations & HR (Biz) | 6 | 6 | 0.0% | 0.0% | 6 | 6/6 (100.0%) | — |
| Sales & RevOps (Biz) | 6 | 6 | 0.0% | 16.7% | 6 | 4/6 (66.7%) | — |
| Security & Compliance (Tech) | 6 | 6 | 0.0% | 0.0% | 6 | 5/6 (83.3%) | — |

- **Overall `/llms.txt`**: Valid = **64/92 (69.6%)**, Strict Spec Pass = **63**, `/llms-full.txt` Valid = **25/91 (27.5%)**.
- **HTTP 200 Spec-Drift & Soft-404 Audit**: Out of **71** domains returning `HTTP 200` on `/llms.txt`, **0 (0.0%)** served HTML SPA soft-404s, while **7 (9.9%)** returned plain/Markdown text failing `llmstxt.org` structure (missing `# H1` or Markdown `[title](url)` links).
- **Major Authorities vs. B2B SaaS Vendors `GPTBot` Blocking (Fisher Exact)**: Authorities `3/8 (37.5%)` vs SaaS `0/52 (0.0%)`, `p=0.0016`.
- **Major Authorities vs. SaaS & Cited-3P `/llms.txt` Adoption (Fisher Exact)**: Authorities `2/7 (28.6%)` vs SaaS `36/52 (69.2%)` (`OR=0.178`, `p=0.0853`) and vs Cited-3P `26/33 (78.8%)` (`OR=0.108`, `p=0.0175`).
- **Technical SaaS vs. Business SaaS `/llms.txt` Fisher Exact Test**: Tech `14/17 (82.4%)` vs Biz `22/35 (62.9%)`, `OR=2.758`, `p=0.2075`.
- **All SaaS Vendors vs. All 3P Publishers+Authorities Pooled `/llms.txt` Fisher Exact Test**: SaaS `36/52 (69.2%)` vs Pooled 3P `28/40 (70.0%)`, `OR=0.964`, `p=1.0000`.

## Table 6. Joint Statistical Linkage: 4-Engine Citations vs. `robots.txt` & `/llms.txt` (Benchmark-Linked n=40)

| Hypothesis Test | Metric / Sample | Statistic | Exact p-value |
| :--- | :--- | :--- | ---: |
| Citations vs. Search Bots Allowed (Spearman) | n=40 verifiable | rho=-0.0291 | 0.8584 |
| Citations vs. Training Bots Allowed (Spearman) | n=40 verifiable | rho=-0.222 | 0.1686 |
| Citations: Valid `/llms.txt` vs. Absent (Mann-Whitney U) | n1=31 (mean=4.32), n2=8 (mean=1.62) | U=148.5, r=0.198 | 0.3807 |
| Citations: Blocks >=1 Training Bot vs. Open (Mann-Whitney U) | n1=5 (mean=5.0), n2=35 (mean=3.54) | U=121.0, r=0.383 | 0.1565 |
| Multi-Engine Cited (>=2) vs. Valid `/llms.txt` (Fisher Exact) | table=[[11, 4], [20, 4]] | OR=0.55 | 0.6857 |

- **Engine-Matched Crawler Allow Rates Among Cited Domains**: ChatGPT-cited domains allow `OAI-SearchBot` in **20/20 (100.0%)** and `GPTBot` in **19/20 (95.0%)**; Perplexity-cited domains allow `PerplexityBot` in **34/35 (97.1%)**.
