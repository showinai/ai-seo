"""ai-seo: Open-source AI SEO, Generative Engine Optimization (GEO),
Answer Engine Optimization (AEO), AI search visibility, 4-engine brand citation,
AI crawler robots.txt, and llms.txt evaluation toolkit.

Author: Lucas Vance (ShowInAI Research, https://www.showinai.com/)
License: MIT
"""

from __future__ import annotations

__version__ = "0.1.0"

from ai_seo.citation_metrics import (
    ENGINE_LABELS,
    ENGINES,
    compute_four_engine_citation_metrics,
    fisher_exact_two_sided,
    jaccard_similarity,
    mann_whitney_u_test,
    mcnemar_exact_two_sided,
    normalize_root_domain,
    safe_pct,
    spearman_rank_correlation,
    wilson_ci_95,
)
from ai_seo.live_auditor import audit_domain_corpus, audit_single_domain, validate_public_domain
from ai_seo.llms_txt_validator import is_html_payload, validate_llms_txt_content
from ai_seo.models import (
    BotAccessStatus,
    BotDecision,
    CrawlerCategory,
    CrawlerSpec,
    DomainAuditRecord,
    LlmsTxtGrade,
    LlmsTxtValidationResult,
    RobotsAuditResult,
    RobotsPolicyArchetype,
)
from ai_seo.paper_reproducer import (
    compute_crawler_and_llms_statistics,
    render_paper_tables_markdown,
    reproduce_paper_artifacts,
)
from ai_seo.robots_ai_audit import AI_CRAWLERS, audit_robots_text, parse_robots_txt

__all__ = [
    "AI_CRAWLERS",
    "ENGINES",
    "ENGINE_LABELS",
    "BotAccessStatus",
    "BotDecision",
    "CrawlerCategory",
    "CrawlerSpec",
    "DomainAuditRecord",
    "LlmsTxtGrade",
    "LlmsTxtValidationResult",
    "RobotsAuditResult",
    "RobotsPolicyArchetype",
    "__version__",
    "audit_domain_corpus",
    "audit_robots_text",
    "audit_single_domain",
    "compute_crawler_and_llms_statistics",
    "compute_four_engine_citation_metrics",
    "fisher_exact_two_sided",
    "is_html_payload",
    "jaccard_similarity",
    "mann_whitney_u_test",
    "mcnemar_exact_two_sided",
    "normalize_root_domain",
    "parse_robots_txt",
    "render_paper_tables_markdown",
    "reproduce_paper_artifacts",
    "safe_pct",
    "spearman_rank_correlation",
    "validate_llms_txt_content",
    "validate_public_domain",
    "wilson_ci_95",
]
