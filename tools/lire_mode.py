#!/usr/bin/env python3
"""Lit le mode actif, sans envoyer d'ordre. Demande le mot de passe et ne l'enregistre pas.

Attention : la connexion peut déconnecter l'app qui utilise le même compte.
"""

import asyncio
import sys
from getpass import getpass
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parent.parent
# En fin de liste : `select.py` de l'intégration masquerait sinon le module standard.
sys.path.append(str(ROOT / "custom_components" / "zendure_hems"))

from client import ApiError, ZendureHemsApi  # noqa: E402

NAMES = {9: "autoconsommation", 10: "TOU", 11: "perso", 12: "ZENKI"}


async def main(account: str, password: str) -> None:
    async with aiohttp.ClientSession() as http:
        api = ZendureHemsApi(http)
        await api.login(account, password)
        systems = await api.systems()
        print(f"Connexion réussie, {len(systems)} système(s).")
        for system_id in systems:
            state = await api.state(system_id)
            print(f"  checkMode={state.check_mode} ({NAMES.get(state.check_mode, 'inconnu')})")
            print(f"  puissance du mode perso={state.base_power} W")
            print(f"  plages horaires du mode perso : {'oui' if state.base_load else 'non'}")


if __name__ == "__main__":
    try:
        asyncio.run(main(input("Compte Zendure : ").strip(), getpass("Mot de passe : ")))
    except ApiError as err:
        sys.exit(f"Échec : {err}")
