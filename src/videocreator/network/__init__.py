"""Channel network health tracking, reach/follower drop alerts, and follower readers (WP-3.1)."""
from __future__ import annotations

from videocreator.network.followers import fetch_follower_count
from videocreator.network.health import (
    collect_channel_stats,
    detect_follower_drop,
    detect_reach_drop,
    network_overview,
    send_network_alerts,
)

__all__ = [
    "collect_channel_stats",
    "detect_follower_drop",
    "detect_reach_drop",
    "fetch_follower_count",
    "network_overview",
    "send_network_alerts",
]
