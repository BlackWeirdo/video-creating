"""Asset Resolver package: public constants and Muse Gateway downstream hook registration."""
from __future__ import annotations

ASSET_RESOLVER_PURPOSE = "asset_resolver"
FIDELITY_UNCHECKED_PREFIX = "fidelity_unchecked:"
MAX_FIDELITY_ATTEMPTS = 2  # 1 initial generation + at most 1 fidelity retry
MAX_GENERATED_SCENES_PER_SUGGESTION = 4
RESOLVE_ASSETS_JOB_KIND = "resolve_assets"

from videocreator.muse_gateway.dispatcher import register_muse_downstream_hook  # noqa: E402
from videocreator.pipeline.assets.muse_hooks import on_muse_task_finished  # noqa: E402

register_muse_downstream_hook(on_muse_task_finished)

__all__ = [
    "ASSET_RESOLVER_PURPOSE",
    "FIDELITY_UNCHECKED_PREFIX",
    "MAX_FIDELITY_ATTEMPTS",
    "MAX_GENERATED_SCENES_PER_SUGGESTION",
    "RESOLVE_ASSETS_JOB_KIND",
]
