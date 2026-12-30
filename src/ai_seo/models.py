"""Typed domain models for ai-seo.

Strict Null-Honesty: unavailable, untriggered, or WAF-blocked measurements are
represented explicitly as ``None`` or typed status enums rather than coerced to 0.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class CrawlerCategory(str, Enum):
    """Distinguishes AI search grounding bots from model training crawlers."""

    SEARCH_GROUNDING = "search_grounding"
    TRAINING = "training"


class BotAccessStatus(str, Enum):
    """RFC 9309 evaluation outcome for a single bot against a domain's robots.txt."""

    EXPLICIT_ALLOW = "explicit_allow"
    EXPLICIT_DISALLOW = "explicit_disallow"
    WILDCARD_ALLOW = "wildcard_allow"
    WILDCARD_DISALLOW = "wildcard_disallow"
    DEFAULT_ALLOW = "default_allow"
    ROBOTS_MISSING = "robots_missing"
    WAF_BLOCKED = "waf_blocked"
    FETCH_ERROR = "fetch_error"

    @property
    def is_allowed(self) -> bool | None:
        """Return True if permitted, False if blocked, None if unverifiable."""
        if self in {
            BotAccessStatus.EXPLICIT_ALLOW,
            BotAccessStatus.WILDCARD_ALLOW,
            BotAccessStatus.DEFAULT_ALLOW,
            BotAccessStatus.ROBOTS_MISSING,
        }:
            return True
        if self in {BotAccessStatus.EXPLICIT_DISALLOW, BotAccessStatus.WILDCARD_DISALLOW}:
            return False
        return None


class RobotsPolicyArchetype(str, Enum):
    """High-level AI crawler governance posture for a domain."""

    OPEN_ALL = "open_all"
    SELECTIVE_SEARCH_ONLY = "selective_search_only"
    BLOCK_ALL_AI = "block_all_ai"
    MIXED_PARTIAL = "mixed_partial"
    NO_ROBOTS_TXT = "no_robots_txt"
    UNVERIFIABLE_WAF = "unverifiable_waf"
    UNVERIFIABLE_ERROR = "unverifiable_error"


class LlmsTxtGrade(str, Enum):
    """Specification compliance classification for /llms.txt and /llms-full.txt."""

    STRICT_PASS = "strict_pass"
    MINIMAL_PASS = "minimal_pass"
    NON_COMPLIANT_TEXT = "non_compliant_text"
    SOFT_404_HTML = "soft_404_html"
    ABSENT_404 = "absent_404"
    WAF_BLOCKED = "waf_blocked"
    FETCH_ERROR = "fetch_error"

    @property
    def is_deployed_valid(self) -> bool | None:
        """Return True if valid Markdown llms.txt exists, False if absent/invalid, None if blocked/error."""
        if self in {LlmsTxtGrade.STRICT_PASS, LlmsTxtGrade.MINIMAL_PASS}:
            return True
        if self in {LlmsTxtGrade.NON_COMPLIANT_TEXT, LlmsTxtGrade.SOFT_404_HTML, LlmsTxtGrade.ABSENT_404}:
            return False
        return None


@dataclass(frozen=True)
class CrawlerSpec:
    """Metadata for a tracked AI crawler user-agent token."""

    name: str
    operator: str
    category: CrawlerCategory
    role_summary: str


@dataclass(frozen=True)
class BotDecision:
    """Per-bot RFC 9309 access decision."""

    bot: str
    operator: str
    category: str
    status: str
    allowed: bool | None
    matched_group: str | None
    matched_rule: str | None


@dataclass(frozen=True)
class RobotsAuditResult:
    """Complete robots.txt AI crawler audit for one root domain."""

    domain: str
    url: str
    http_status: int | None
    fetch_outcome: str
    content_type: str | None
    byte_length: int
    sitemaps: list[str]
    policy_archetype: str
    search_bots_allowed: int | None
    search_bots_total: int
    training_bots_allowed: int | None
    training_bots_total: int
    bot_decisions: dict[str, BotDecision]
    error_detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class LlmsTxtValidationResult:
    """Deterministic llmstxt.org specification audit result for a single endpoint."""

    domain: str
    endpoint: str
    url: str
    http_status: int | None
    fetch_outcome: str
    content_type: str | None
    grade: str
    spec_compliant: bool | None
    is_soft_404_html: bool
    has_h1_title: bool
    h1_title: str | None
    has_blockquote_summary: bool
    h2_section_count: int
    markdown_link_count: int
    valid_https_link_count: int
    has_optional_section: bool
    byte_length: int
    line_count: int
    estimated_tokens: int
    error_detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DomainAuditRecord:
    """Combined live audit record for one public domain."""

    domain: str
    stratum: str
    vertical_group: str
    industry_slug: str
    role: str
    captured_at_utc: str
    robots: RobotsAuditResult
    llms_txt: LlmsTxtValidationResult
    llms_full_txt: LlmsTxtValidationResult
    benchmark_citations_total: int | None = None
    benchmark_engines_cited: list[str] = field(default_factory=list)
    benchmark_source_category: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
