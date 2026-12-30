"""RFC 9309 robots.txt parser and 14-bot AI crawler governance auditor.

Explicitly separates AI Search Grounding / User-Fetch bots (which power live
retrieval-augmented answer engines) from AI Model Training crawlers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ai_seo.models import (
    BotAccessStatus,
    BotDecision,
    CrawlerCategory,
    CrawlerSpec,
    RobotsAuditResult,
    RobotsPolicyArchetype,
)

AI_CRAWLERS: tuple[CrawlerSpec, ...] = (
    # --- AI Search Grounding & Live User-Fetch Bots (6) ---
    CrawlerSpec("OAI-SearchBot", "OpenAI", CrawlerCategory.SEARCH_GROUNDING, "ChatGPT Search web index"),
    CrawlerSpec("ChatGPT-User", "OpenAI", CrawlerCategory.SEARCH_GROUNDING, "ChatGPT on-demand user browse"),
    CrawlerSpec("PerplexityBot", "Perplexity", CrawlerCategory.SEARCH_GROUNDING, "Perplexity Search web index"),
    CrawlerSpec("Perplexity-User", "Perplexity", CrawlerCategory.SEARCH_GROUNDING, "Perplexity on-demand user fetch"),
    CrawlerSpec("Claude-SearchBot", "Anthropic", CrawlerCategory.SEARCH_GROUNDING, "Claude Search web index"),
    CrawlerSpec("Claude-User", "Anthropic", CrawlerCategory.SEARCH_GROUNDING, "Claude on-demand user fetch"),
    # --- AI Model Training & Bulk Corpus Crawlers (8) ---
    CrawlerSpec("GPTBot", "OpenAI", CrawlerCategory.TRAINING, "OpenAI foundation model training"),
    CrawlerSpec("ClaudeBot", "Anthropic", CrawlerCategory.TRAINING, "Anthropic model training"),
    CrawlerSpec("Google-Extended", "Google", CrawlerCategory.TRAINING, "Gemini / Vertex AI training control"),
    CrawlerSpec("CCBot", "Common Crawl", CrawlerCategory.TRAINING, "Common Crawl open web archive"),
    CrawlerSpec("Bytespider", "ByteDance", CrawlerCategory.TRAINING, "ByteDance AI training crawler"),
    CrawlerSpec("Meta-ExternalAgent", "Meta", CrawlerCategory.TRAINING, "Meta AI training & indexing"),
    CrawlerSpec("Amazonbot", "Amazon", CrawlerCategory.TRAINING, "Amazon AI / Alexa web crawler"),
    CrawlerSpec("Applebot-Extended", "Apple", CrawlerCategory.TRAINING, "Apple Intelligence training control"),
)


@dataclass(frozen=True)
class _Rule:
    directive: str  # "allow" or "disallow"
    pattern: str


@dataclass
class _Group:
    agents: list[str]
    rules: list[_Rule]


def parse_robots_txt(content: str) -> tuple[list[_Group], list[str]]:
    """Parse robots.txt text into RFC 9309 user-agent groups and sitemap URLs."""
    groups: list[_Group] = []
    sitemaps: list[str] = []
    current_group: _Group | None = None
    seen_rule_in_group = False

    for raw_line in content.lstrip("\ufeff").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if ":" not in line:
            continue
        field_name, raw_val = line.split(":", 1)
        key = field_name.strip().lower()
        val = raw_val.strip()

        if key == "sitemap":
            if val and val not in sitemaps:
                sitemaps.append(val)
            continue

        if key == "user-agent":
            agent = val.lower()
            if not agent:
                continue
            if current_group is None or seen_rule_in_group:
                current_group = _Group(agents=[agent], rules=[])
                groups.append(current_group)
                seen_rule_in_group = False
            else:
                current_group.agents.append(agent)
            continue

        if key in {"allow", "disallow"}:
            if current_group is None:
                continue
            seen_rule_in_group = True
            current_group.rules.append(_Rule(directive=key, pattern=val))

    return groups, sitemaps


def _pattern_matches(pattern: str, target_path: str) -> bool:
    """Match an RFC 9309 path pattern (supporting ``*`` and trailing ``$``)."""
    if pattern == "":
        return False
    anchored_end = pattern.endswith("$")
    core = pattern[:-1] if anchored_end else pattern
    parts = [re.escape(part) for part in core.split("*")]
    regex_str = "^" + ".*".join(parts) + ("$" if anchored_end else "")
    return re.match(regex_str, target_path) is not None


def _evaluate_rules_for_path(rules: list[_Rule], target_path: str) -> _Rule | None:
    """Select the winning RFC 9309 rule by longest pattern length (Allow wins ties)."""
    winning: _Rule | None = None
    best_len = -1
    for rule in rules:
        if rule.directive == "disallow" and rule.pattern == "":
            # RFC 9309: empty Disallow directive matches nothing (equivalent to allow all).
            continue
        if not _pattern_matches(rule.pattern, target_path):
            continue
        plen = len(rule.pattern)
        if plen > best_len or (plen == best_len and winning is not None and winning.directive == "disallow" and rule.directive == "allow"):
            best_len = plen
            winning = rule
    return winning


def evaluate_bot_access(
    groups: list[_Group],
    bot_spec: CrawlerSpec,
    target_path: str = "/",
) -> BotDecision:
    """Evaluate RFC 9309 access for ``bot_spec`` against parsed robots.txt groups."""
    bot_lower = bot_spec.name.lower()

    # RFC 9309 §2.2.1: Exact product-token match takes precedence over wildcard '*'.
    # If multiple groups match the same agent, their rules are combined.
    specific_rules: list[_Rule] = []
    wildcard_rules: list[_Rule] = []
    matched_specific_agent: str | None = None

    for grp in groups:
        if bot_lower in grp.agents:
            matched_specific_agent = bot_spec.name
            specific_rules.extend(grp.rules)
        elif "*" in grp.agents:
            wildcard_rules.extend(grp.rules)

    if matched_specific_agent is not None:
        win = _evaluate_rules_for_path(specific_rules, target_path)
        if win is None:
            status = BotAccessStatus.EXPLICIT_ALLOW
            matched_rule = None
        elif win.directive == "disallow":
            status = BotAccessStatus.EXPLICIT_DISALLOW
            matched_rule = f"Disallow: {win.pattern}"
        else:
            status = BotAccessStatus.EXPLICIT_ALLOW
            matched_rule = f"Allow: {win.pattern}"
        return BotDecision(
            bot=bot_spec.name,
            operator=bot_spec.operator,
            category=bot_spec.category.value,
            status=status.value,
            allowed=status.is_allowed,
            matched_group=matched_specific_agent,
            matched_rule=matched_rule,
        )

    if wildcard_rules:
        win = _evaluate_rules_for_path(wildcard_rules, target_path)
        if win is None:
            status = BotAccessStatus.WILDCARD_ALLOW
            matched_rule = None
        elif win.directive == "disallow":
            status = BotAccessStatus.WILDCARD_DISALLOW
            matched_rule = f"Disallow: {win.pattern}"
        else:
            status = BotAccessStatus.WILDCARD_ALLOW
            matched_rule = f"Allow: {win.pattern}"
        return BotDecision(
            bot=bot_spec.name,
            operator=bot_spec.operator,
            category=bot_spec.category.value,
            status=status.value,
            allowed=status.is_allowed,
            matched_group="*",
            matched_rule=matched_rule,
        )

    return BotDecision(
        bot=bot_spec.name,
        operator=bot_spec.operator,
        category=bot_spec.category.value,
        status=BotAccessStatus.DEFAULT_ALLOW.value,
        allowed=True,
        matched_group=None,
        matched_rule=None,
    )


def classify_policy_archetype(
    decisions: dict[str, BotDecision],
    fetch_outcome: str,
) -> RobotsPolicyArchetype:
    """Classify a domain's overall AI crawler robots.txt posture."""
    if fetch_outcome == "waf_blocked":
        return RobotsPolicyArchetype.UNVERIFIABLE_WAF
    if fetch_outcome == "fetch_error":
        return RobotsPolicyArchetype.UNVERIFIABLE_ERROR
    if fetch_outcome == "not_found":
        return RobotsPolicyArchetype.NO_ROBOTS_TXT

    search_vals = [d.allowed for d in decisions.values() if d.category == CrawlerCategory.SEARCH_GROUNDING.value]
    train_vals = [d.allowed for d in decisions.values() if d.category == CrawlerCategory.TRAINING.value]

    search_blocked = sum(1 for v in search_vals if v is False)
    train_blocked = sum(1 for v in train_vals if v is False)

    if search_blocked == 0 and train_blocked == 0:
        return RobotsPolicyArchetype.OPEN_ALL
    if search_blocked == 0 and train_blocked > 0:
        return RobotsPolicyArchetype.SELECTIVE_SEARCH_ONLY
    if search_blocked == len(search_vals) and train_blocked == len(train_vals):
        return RobotsPolicyArchetype.BLOCK_ALL_AI
    return RobotsPolicyArchetype.MIXED_PARTIAL


def audit_robots_text(
    domain: str,
    robots_text: str | None,
    *,
    url: str | None = None,
    http_status: int | None = 200,
    fetch_outcome: str = "ok",
    content_type: str | None = "text/plain",
    target_path: str = "/",
    error_detail: str | None = None,
) -> RobotsAuditResult:
    """Audit raw robots.txt text (or honest non-200 fetch outcome) across all 14 AI crawlers."""
    canonical_url = url or f"https://{domain}/robots.txt"
    search_total = sum(1 for c in AI_CRAWLERS if c.category == CrawlerCategory.SEARCH_GROUNDING)
    train_total = sum(1 for c in AI_CRAWLERS if c.category == CrawlerCategory.TRAINING)

    # Detect HTML returned instead of robots.txt (soft-404 or WAF challenge page)
    effective_outcome = fetch_outcome
    if fetch_outcome == "ok" and robots_text is not None:
        head = robots_text.lstrip()[:200].lower()
        ct_lower = (content_type or "").lower()
        if "text/html" in ct_lower or head.startswith(("<!doctype html", "<html", "<head")):
            if any(k in robots_text.lower()[:2000] for k in ("just a moment", "attention required", "cloudflare", "access denied", "captcha")):
                effective_outcome = "waf_blocked"
            else:
                effective_outcome = "not_found"

    if effective_outcome in {"waf_blocked", "fetch_error"}:
        status_enum = BotAccessStatus.WAF_BLOCKED if effective_outcome == "waf_blocked" else BotAccessStatus.FETCH_ERROR
        decisions = {
            spec.name: BotDecision(
                bot=spec.name,
                operator=spec.operator,
                category=spec.category.value,
                status=status_enum.value,
                allowed=None,
                matched_group=None,
                matched_rule=None,
            )
            for spec in AI_CRAWLERS
        }
        return RobotsAuditResult(
            domain=domain,
            url=canonical_url,
            http_status=http_status,
            fetch_outcome=effective_outcome,
            content_type=content_type,
            byte_length=len((robots_text or "").encode("utf-8")),
            sitemaps=[],
            policy_archetype=classify_policy_archetype(decisions, effective_outcome).value,
            search_bots_allowed=None,
            search_bots_total=search_total,
            training_bots_allowed=None,
            training_bots_total=train_total,
            bot_decisions=decisions,
            error_detail=error_detail,
        )

    if effective_outcome == "not_found" or robots_text is None:
        decisions = {
            spec.name: BotDecision(
                bot=spec.name,
                operator=spec.operator,
                category=spec.category.value,
                status=BotAccessStatus.ROBOTS_MISSING.value,
                allowed=True,
                matched_group=None,
                matched_rule=None,
            )
            for spec in AI_CRAWLERS
        }
        return RobotsAuditResult(
            domain=domain,
            url=canonical_url,
            http_status=http_status,
            fetch_outcome="not_found",
            content_type=content_type,
            byte_length=0,
            sitemaps=[],
            policy_archetype=RobotsPolicyArchetype.NO_ROBOTS_TXT.value,
            search_bots_allowed=search_total,
            search_bots_total=search_total,
            training_bots_allowed=train_total,
            training_bots_total=train_total,
            bot_decisions=decisions,
            error_detail=error_detail,
        )

    groups, sitemaps = parse_robots_txt(robots_text)
    decisions = {spec.name: evaluate_bot_access(groups, spec, target_path=target_path) for spec in AI_CRAWLERS}
    search_allowed = sum(
        1 for d in decisions.values() if d.category == CrawlerCategory.SEARCH_GROUNDING.value and d.allowed is True
    )
    train_allowed = sum(
        1 for d in decisions.values() if d.category == CrawlerCategory.TRAINING.value and d.allowed is True
    )
    archetype = classify_policy_archetype(decisions, "ok")

    return RobotsAuditResult(
        domain=domain,
        url=canonical_url,
        http_status=http_status,
        fetch_outcome="ok",
        content_type=content_type,
        byte_length=len(robots_text.encode("utf-8")),
        sitemaps=sitemaps[:20],
        policy_archetype=archetype.value,
        search_bots_allowed=search_allowed,
        search_bots_total=search_total,
        training_bots_allowed=train_allowed,
        training_bots_total=train_total,
        bot_decisions=decisions,
        error_detail=error_detail,
    )
