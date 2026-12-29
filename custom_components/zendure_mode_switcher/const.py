"""Constants of the integration."""

from datetime import timedelta

from .client import MODE_AUTO, MODE_CUSTOM, MODE_SELF_CONSUMPTION, MODE_TOU, MODE_ZENKI

DOMAIN = "zendure_mode_switcher"

CONF_SYSTEM_ID = "system_id"
CONF_TOKEN = "token"
CONF_BASE_URL = "base_url"

CONF_BATTERIES = "batteries"
CONF_SERIAL = "serial"

SERVICE_SET_CUSTOM_MODE = "set_custom_mode"
ATTR_POWER = "power"

SCAN_INTERVAL = timedelta(seconds=10)

# After an order, the batteries show the new mode within a few seconds.
CONFIRM_ATTEMPTS = 15
CONFIRM_DELAY_S = 2

LIMIT_CONFIRM_ATTEMPTS = 5

DEFAULT_MAX_POWER = 800

# Limits of the system, named as in `HemsState` and `BatteryState`. Ranges of app 7.3.0.
MIN_SOC = "min_soc"
MAX_SOC = "max_soc"
CHARGE_LIMIT = "charge_limit"
DISCHARGE_LIMIT = "discharge_limit"
LIMITS = (MIN_SOC, MAX_SOC, CHARGE_LIMIT, DISCHARGE_LIMIT)
SOC_RANGES = {MIN_SOC: (5, 50), MAX_SOC: (70, 100)}
MIN_POWER_LIMIT = 600

MODES = {
    "auto": MODE_AUTO,
    "self_consumption": MODE_SELF_CONSUMPTION,
    "tou": MODE_TOU,
    "custom": MODE_CUSTOM,
    "zenki": MODE_ZENKI,
}
