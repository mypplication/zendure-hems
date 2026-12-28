"""Constantes de l'intégration."""

from datetime import timedelta

from .client import MODE_AUTO, MODE_CUSTOM, MODE_SELF_CONSUMPTION, MODE_TOU, MODE_ZENKI

DOMAIN = "zendure_hems"

CONF_SYSTEM_ID = "system_id"
CONF_TOKEN = "token"
CONF_BASE_URL = "base_url"

SCAN_INTERVAL = timedelta(seconds=60)

# Se reconnecter peut déconnecter l'app du téléphone : la lecture périodique ne le fait
# pas plus souvent que ça. Un ordre de l'utilisateur n'attend pas ce délai.
RELOGIN_MIN_S = 15 * 60

DEFAULT_MAX_POWER = 800

MODES = {
    "auto": MODE_AUTO,
    "self_consumption": MODE_SELF_CONSUMPTION,
    "tou": MODE_TOU,
    "custom": MODE_CUSTOM,
    "zenki": MODE_ZENKI,
}
