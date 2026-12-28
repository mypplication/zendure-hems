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

DEFAULT_MAX_POWER = 800

MODES = {
    "auto": MODE_AUTO,
    "self_consumption": MODE_SELF_CONSUMPTION,
    "tou": MODE_TOU,
    "custom": MODE_CUSTOM,
    "zenki": MODE_ZENKI,
}
