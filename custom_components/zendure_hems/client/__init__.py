"""Client du cloud Zendure, sans dépendance à Home Assistant."""

from .api import (
    MODE_AUTO,
    MODE_CUSTOM,
    MODE_SELF_CONSUMPTION,
    MODE_TOU,
    MODE_ZENKI,
    ApiError,
    AuthError,
    HemsState,
    Session,
    ZendureHemsApi,
)
from .local import BatteryState, LocalBattery, LocalError

__all__ = [
    "MODE_AUTO",
    "MODE_CUSTOM",
    "MODE_SELF_CONSUMPTION",
    "MODE_TOU",
    "MODE_ZENKI",
    "ApiError",
    "BatteryState",
    "LocalBattery",
    "LocalError",
    "AuthError",
    "HemsState",
    "Session",
    "ZendureHemsApi",
]
