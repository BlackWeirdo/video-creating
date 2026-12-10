"""Channel profiles, stage transition rules, and AI channel bootstrap constants (WP-1.1, WP-1.4)."""
from __future__ import annotations

VALID_STAGES: tuple[str, ...] = ("launch", "growth", "monetize")
DEFAULT_DAILY_POST_CAP = 3

DEFAULT_GOAL_MIX: dict[str, dict[str, int]] = {
    "launch": {"growth": 95, "promo": 5},
    "growth": {"growth": 80, "promo": 20},
    "monetize": {"growth": 60, "promo": 40},
}

ALLOWED_PERSONA_KEYS: frozenset[str] = frozenset(
    {"voice", "audience", "visual_style", "do", "dont"}
)
PERSONA_STR_KEYS: frozenset[str] = frozenset({"voice", "audience", "visual_style"})
PERSONA_LIST_KEYS: frozenset[str] = frozenset({"do", "dont"})
ALLOWED_PATCH_KEYS: frozenset[str] = frozenset(
    {
        "stage",
        "persona",
        "goal_mix",
        "stage_rules",
        "daily_post_cap",
        "bio_ctas",
        "presenter_character_id",
        "papercraft_worlds",
    }
)
ALLOWED_STAGE_RULE_KEYS: frozenset[str] = frozenset({"min_posts", "min_followers"})
VALID_BIO_CTA_KINDS: tuple[str, ...] = ("zalo", "telegram", "email")
MAX_BIO_CTAS = 3
MAX_BIO_CTA_LABEL_LEN = 40

__all__ = [
    "ALLOWED_PATCH_KEYS",
    "ALLOWED_PERSONA_KEYS",
    "ALLOWED_STAGE_RULE_KEYS",
    "DEFAULT_DAILY_POST_CAP",
    "DEFAULT_GOAL_MIX",
    "MAX_BIO_CTAS",
    "MAX_BIO_CTA_LABEL_LEN",
    "PERSONA_LIST_KEYS",
    "PERSONA_STR_KEYS",
    "VALID_BIO_CTA_KINDS",
    "VALID_STAGES",
]
