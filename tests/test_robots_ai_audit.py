"""Unit tests for RFC 9309 robots.txt parsing and 14-bot AI crawler auditing."""

from __future__ import annotations

from ai_seo.models import BotAccessStatus, CrawlerCategory, RobotsPolicyArchetype
from ai_seo.robots_ai_audit import AI_CRAWLERS, audit_robots_text, parse_robots_txt


def test_crawler_taxonomy_has_6_search_and_8_training_bots() -> None:
    search = [c for c in AI_CRAWLERS if c.category == CrawlerCategory.SEARCH_GROUNDING]
    train = [c for c in AI_CRAWLERS if c.category == CrawlerCategory.TRAINING]
    assert len(AI_CRAWLERS) == 14
    assert len(search) == 6
    assert len(train) == 8


def test_selective_search_only_policy_allows_oai_search_but_blocks_gptbot() -> None:
    robots = """
    # Selective two-tier AI crawler policy
    User-agent: GPTBot
    User-agent: ClaudeBot
    User-agent: CCBot
    Disallow: /

    User-agent: OAI-SearchBot
    Allow: /

    User-agent: *
    Disallow: /admin/
    Allow: /

    Sitemap: https://example.com/sitemap.xml
    """
    res = audit_robots_text("example.com", robots)
    assert res.fetch_outcome == "ok"
    assert res.policy_archetype == RobotsPolicyArchetype.SELECTIVE_SEARCH_ONLY.value
    assert res.sitemaps == ["https://example.com/sitemap.xml"]
    assert res.bot_decisions["GPTBot"].status == BotAccessStatus.EXPLICIT_DISALLOW.value
    assert res.bot_decisions["GPTBot"].allowed is False
    assert res.bot_decisions["ClaudeBot"].allowed is False
    assert res.bot_decisions["CCBot"].allowed is False
    assert res.bot_decisions["OAI-SearchBot"].status == BotAccessStatus.EXPLICIT_ALLOW.value
    assert res.bot_decisions["OAI-SearchBot"].allowed is True
    assert res.bot_decisions["PerplexityBot"].status == BotAccessStatus.WILDCARD_ALLOW.value
    assert res.bot_decisions["PerplexityBot"].allowed is True
    assert res.search_bots_allowed == 6
    assert res.training_bots_allowed == 5


def test_rfc9309_longest_match_and_allow_tie_break() -> None:
    robots = """
    User-agent: PerplexityBot
    Disallow: /
    Allow: /

    User-agent: GPTBot
    Disallow: /blog
    Allow: /blog/public$
    """
    res_root = audit_robots_text("example.com", robots, target_path="/")
    assert res_root.bot_decisions["PerplexityBot"].allowed is True

    res_pub = audit_robots_text("example.com", robots, target_path="/blog/public")
    assert res_pub.bot_decisions["GPTBot"].allowed is True

    res_priv = audit_robots_text("example.com", robots, target_path="/blog/private")
    assert res_priv.bot_decisions["GPTBot"].allowed is False


def test_empty_disallow_means_allow_and_wildcard_disallow_blocks_all() -> None:
    robots_open = """
    User-agent: *
    Disallow:
    """
    res_open = audit_robots_text("open.example", robots_open)
    assert res_open.policy_archetype == RobotsPolicyArchetype.OPEN_ALL.value
    assert res_open.search_bots_allowed == 6
    assert res_open.training_bots_allowed == 8

    robots_closed = """
    User-agent: *
    Disallow: /
    """
    res_closed = audit_robots_text("closed.example", robots_closed)
    assert res_closed.policy_archetype == RobotsPolicyArchetype.BLOCK_ALL_AI.value
    assert res_closed.search_bots_allowed == 0
    assert res_closed.training_bots_allowed == 0


def test_mixed_partial_and_default_allow() -> None:
    robots_mixed = """
    User-agent: PerplexityBot
    Disallow: /
    """
    res = audit_robots_text("mixed.example", robots_mixed)
    assert res.policy_archetype == RobotsPolicyArchetype.MIXED_PARTIAL.value
    assert res.bot_decisions["PerplexityBot"].allowed is False
    assert res.bot_decisions["GPTBot"].status == BotAccessStatus.DEFAULT_ALLOW.value
    assert res.bot_decisions["GPTBot"].allowed is True


def test_waf_blocked_missing_and_html_challenge_null_honesty() -> None:
    res_waf = audit_robots_text("waf.example", None, http_status=403, fetch_outcome="waf_blocked")
    assert res_waf.policy_archetype == RobotsPolicyArchetype.UNVERIFIABLE_WAF.value
    assert res_waf.search_bots_allowed is None
    assert res_waf.training_bots_allowed is None
    assert res_waf.bot_decisions["GPTBot"].allowed is None

    res_html_waf = audit_robots_text(
        "cf.example",
        "<!DOCTYPE html><html><head><title>Just a moment...</title></head><body>Cloudflare</body></html>",
        http_status=200,
        fetch_outcome="ok",
        content_type="text/html",
    )
    assert res_html_waf.fetch_outcome == "waf_blocked"
    assert res_html_waf.search_bots_allowed is None

    res_404 = audit_robots_text("missing.example", None, http_status=404, fetch_outcome="not_found")
    assert res_404.policy_archetype == RobotsPolicyArchetype.NO_ROBOTS_TXT.value
    assert res_404.search_bots_allowed == 6
    assert res_404.training_bots_allowed == 8

    res_err = audit_robots_text("err.example", None, http_status=None, fetch_outcome="fetch_error")
    assert res_err.policy_archetype == RobotsPolicyArchetype.UNVERIFIABLE_ERROR.value
    assert res_err.training_bots_allowed is None

    groups, sitemaps = parse_robots_txt("MalformedLineWithoutColon\nDisallow: /ignored\nUser-agent:\n")
    assert groups == []
    assert sitemaps == []


def test_utf8_bom_prefix_in_robots_txt_is_handled() -> None:
    bom_robots = "\ufeffUser-agent: GPTBot\nDisallow: /\nUser-agent: *\nAllow: /\n"
    res = audit_robots_text("bom.example", bom_robots)
    assert res.bot_decisions["GPTBot"].allowed is False
    assert res.bot_decisions["OAI-SearchBot"].allowed is True
    assert res.policy_archetype == RobotsPolicyArchetype.SELECTIVE_SEARCH_ONLY.value
