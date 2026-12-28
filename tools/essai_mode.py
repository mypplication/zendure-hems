#!/usr/bin/env python3
"""Essaie un changement de mode par le cloud, vérifié en local sur les batteries.

Usage : essai_mode.py IP_BATTERIE [IP_BATTERIE…]

Lit d'abord sans rien changer. Chaque ordre demande de taper OUI. Le mot de passe est
demandé au lancement et n'est pas enregistré.
"""

import asyncio
import sys
import time
from getpass import getpass
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parent.parent
# En fin de liste : `select.py` de l'intégration masquerait sinon le module standard.
sys.path.append(str(ROOT / "custom_components" / "zendure_hems"))

from client import ApiError, LocalBattery, LocalError, ZendureHemsApi  # noqa: E402

NAMES = {0: "Auto", 9: "Autoconsommation", 10: "TOU", 11: "Perso", 12: "ZENKI"}


def name(mode: int | None) -> str:
    return f"{NAMES.get(mode, 'inconnu')} ({mode})"


async def local_modes(batteries: list[LocalBattery]) -> list[int]:
    return [(await battery.state()).mode for battery in batteries]


async def order(api, system_id: int, batteries: list[LocalBattery], mode: int) -> bool:
    """Envoie un ordre et attend 30 s au plus que toutes les batteries le suivent."""
    start = time.monotonic()
    await api.set_mode(system_id, mode)
    print("  Zendure a accepté l'ordre.")
    modes: list[int] = []
    while time.monotonic() - start < 30:
        modes = await local_modes(batteries)
        if all(value == mode for value in modes):
            print(f"  RÉUSSI : batteries en {name(mode)} après {time.monotonic() - start:.0f} s.")
            return True
        await asyncio.sleep(2)
    print(f"  NON SUIVI après 30 s : batteries en {', '.join(map(name, modes))}.")
    return False


def confirm(question: str) -> bool:
    return input(f"{question} Taper OUI pour confirmer : ").strip() == "OUI"


async def main(hosts: list[str], account: str, password: str) -> None:
    async with aiohttp.ClientSession() as http:
        batteries = [LocalBattery(http, host) for host in hosts]
        for battery in batteries:
            await battery.identify()
        states = [await battery.state() for battery in batteries]

        api = ZendureHemsApi(http)
        await api.login(account, password)
        systems = await api.systems()
        print(f"Connexion réussie, {len(systems)} système(s) visible(s).")
        system_id = states[0].system_id
        if system_id not in systems or any(s.system_id != system_id for s in states):
            sys.exit("Ce compte ne voit pas le système des batteries : invitation à accepter ?")

        cloud = await api.state(system_id)
        before = states[0].mode
        print(f"  Mode dans le cloud  : {name(cloud.check_mode)}")
        print(f"  Mode des batteries  : {', '.join(name(s.mode) for s in states)}")
        if any(s.mode != before for s in states) or cloud.check_mode != before:
            sys.exit("Les modes ne concordent pas : aucun ordre envoyé.")

        target = 10 if before == 9 else 9
        if not confirm(f"\nPasser en {name(target)} ?"):
            sys.exit("Aucun ordre envoyé.")
        await order(api, system_id, batteries, target)
        if confirm(f"\nRemettre {name(before)} ?"):
            await order(api, system_id, batteries, before)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        login = input("Compte Zendure : ").strip()
        asyncio.run(main(sys.argv[1:], login, getpass("Mot de passe : ")))
    except (ApiError, LocalError) as err:
        sys.exit(f"Échec : {err}")
