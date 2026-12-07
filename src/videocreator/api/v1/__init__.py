"""Versioned JSON REST API router (`/api/v1`)."""
from __future__ import annotations

from fastapi import APIRouter

from videocreator.api.v1.routes_ai_v1 import router as ai_v1_router
from videocreator.api.v1.routes_autopilot_v1 import router as autopilot_v1_router
from videocreator.api.v1.routes_batch_v1 import router as batch_v1_router
from videocreator.api.v1.routes_broll_v1 import router as broll_v1_router
from videocreator.api.v1.routes_campaigns_v1 import router as campaigns_v1_router
from videocreator.api.v1.routes_characters_v1 import router as characters_v1_router
from videocreator.api.v1.routes_comments_v1 import router as comments_v1_router
from videocreator.api.v1.routes_conversions_v1 import router as conversions_v1_router
from videocreator.api.v1.routes_cross_promo_v1 import router as cross_promo_v1_router
from videocreator.api.v1.routes_editor_v1 import router as editor_v1_router
from videocreator.api.v1.routes_jobs import router as jobs_router
from videocreator.api.v1.routes_localize_v1 import router as localize_v1_router
from videocreator.api.v1.routes_manual_v1 import router as manual_v1_router
from videocreator.api.v1.routes_models_v1 import router as models_v1_router
from videocreator.api.v1.routes_muse_admin_v1 import router as muse_admin_v1_router
from videocreator.api.v1.routes_muse_storyboards_v1 import router as muse_storyboards_v1_router
from videocreator.api.v1.routes_muse_v1 import router as muse_v1_router
from videocreator.api.v1.routes_muse_webhook_v1 import router as muse_webhook_v1_router
from videocreator.api.v1.routes_network_v1 import router as network_v1_router
from videocreator.api.v1.routes_news_v1 import router as news_v1_router
from videocreator.api.v1.routes_offer_scout_v1 import router as offer_scout_v1_router
from videocreator.api.v1.routes_offers_v1 import router as offers_v1_router
from videocreator.api.v1.routes_onboarding_v1 import router as onboarding_v1_router
from videocreator.api.v1.routes_papercraft_v1 import router as papercraft_v1_router
from videocreator.api.v1.routes_production import router as production_router
from videocreator.api.v1.routes_promotions_v1 import router as promotions_v1_router
from videocreator.api.v1.routes_publishing import router as publishing_router
from videocreator.api.v1.routes_resources import router as resources_router
from videocreator.api.v1.routes_series_v1 import router as series_v1_router
from videocreator.api.v1.routes_settings_v1 import router as settings_v1_router
from videocreator.api.v1.routes_specialized_v1 import router as specialized_v1_router
from videocreator.api.v1.routes_system import router as system_router
from videocreator.api.v1.routes_trends_v1 import router as trends_v1_router
from videocreator.api.v1.routes_workflows_v1 import router as workflows_v1_router
from videocreator.api.v1.routes_workspaces import router as workspaces_router

v1_router = APIRouter(prefix="/api/v1")
v1_router.include_router(system_router)
v1_router.include_router(workspaces_router)
v1_router.include_router(jobs_router)
v1_router.include_router(resources_router)
v1_router.include_router(production_router)
v1_router.include_router(trends_v1_router)
v1_router.include_router(publishing_router)
v1_router.include_router(settings_v1_router)
v1_router.include_router(models_v1_router)
v1_router.include_router(localize_v1_router)
v1_router.include_router(batch_v1_router)
v1_router.include_router(autopilot_v1_router)
v1_router.include_router(characters_v1_router)
v1_router.include_router(news_v1_router)
v1_router.include_router(editor_v1_router)
v1_router.include_router(workflows_v1_router)
v1_router.include_router(specialized_v1_router)
v1_router.include_router(onboarding_v1_router)
v1_router.include_router(broll_v1_router)
v1_router.include_router(manual_v1_router)
v1_router.include_router(ai_v1_router)
v1_router.include_router(muse_v1_router)
v1_router.include_router(muse_storyboards_v1_router)
v1_router.include_router(muse_admin_v1_router)
v1_router.include_router(muse_webhook_v1_router)
v1_router.include_router(offers_v1_router)
v1_router.include_router(campaigns_v1_router)
v1_router.include_router(conversions_v1_router)
v1_router.include_router(network_v1_router)
v1_router.include_router(series_v1_router)
v1_router.include_router(promotions_v1_router)
v1_router.include_router(cross_promo_v1_router)
v1_router.include_router(offer_scout_v1_router)
v1_router.include_router(comments_v1_router)
v1_router.include_router(papercraft_v1_router)
