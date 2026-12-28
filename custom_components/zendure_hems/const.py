"""Constantes de l'intégration."""

from datetime import timedelta

from .client import MODE_AUTO, MODE_CUSTOM, MODE_SELF_CONSUMPTION, MODE_TOU, MODE_ZENKI

DOMAIN = "zendure_hems"

CONF_SYSTEM_ID = "system_id"
CONF_TOKEN = "token"
CONF_BASE_URL = "base_url"

CONF_BATTERIES = "batteries"
CONF_SERIAL = "serial"

SCAN_INTERVAL = timedelta(seconds=10)

# Après un ordre, les batteries affichent le nouveau mode en quelques secondes.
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
