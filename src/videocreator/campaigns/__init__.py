"""Campaigns, Content Items, Campaign Conductor, Telegram Digest, and Results (Phase P1–P2)."""
from __future__ import annotations

from videocreator.campaigns.conductor import ConductorBusy, derive_stage, run_conductor_tick
from videocreator.campaigns.cross_promo import (
    create_cross_promotion,
    due_cross_promotions,
    get_cross_promotion,
    list_cross_promotions,
    update_cross_promotion,
)
from videocreator.campaigns.crud import (
    TERMINAL_CONTENT_STAGES,
    VALID_BUDGET_KEYS,
    VALID_CAMPAIGN_STATUSES,
    VALID_CONTENT_STAGES,
    autonomy_level3_eligibility,
    campaign_hold_reason,
    create_campaign,
    end_campaign,
    get_campaign,
    has_active_campaign,
    list_campaign_items,
    list_campaigns,
    pause_campaign,
    update_campaign,
)
from videocreator.campaigns.digest import build_workspace_campaign_digest, send_campaign_digest
from videocreator.campaigns.results import campaign_results
from videocreator.campaigns.variants import (
    follow_chosen_video,
    resolve_variant_group,
    variant_group,
    variant_group_pending,
)

__all__ = [
    "ConductorBusy",
    "TERMINAL_CONTENT_STAGES",
    "VALID_BUDGET_KEYS",
    "VALID_CAMPAIGN_STATUSES",
    "VALID_CONTENT_STAGES",
    "autonomy_level3_eligibility",
    "build_workspace_campaign_digest",
    "campaign_hold_reason",
    "campaign_results",
    "create_campaign",
    "create_cross_promotion",
    "derive_stage",
    "due_cross_promotions",
    "end_campaign",
    "follow_chosen_video",
    "get_campaign",
    "get_cross_promotion",
    "has_active_campaign",
    "list_campaign_items",
    "list_campaigns",
    "list_cross_promotions",
    "pause_campaign",
    "resolve_variant_group",
    "run_conductor_tick",
    "send_campaign_digest",
    "update_campaign",
    "update_cross_promotion",
    "variant_group",
    "variant_group_pending",
]
