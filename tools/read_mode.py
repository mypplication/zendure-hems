#!/usr/bin/env python3
"""Read the active mode without sending any order. Asks for the password and never stores it.

Note: signing in may sign out the app using the same account.
"""

import asyncio
import sys
from getpass import getpass
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parent.parent
# Last in the list: the integration's `select.py` would otherwise shadow the standard module.
sys.path.append(str(ROOT / "custom_components" / "zendure_mode_switcher"))

from client import ApiError, ZendureHemsApi  # noqa: E402

NAMES = {0: "Auto", 9: "Self-consumption", 10: "TOU", 11: "Custom", 12: "ZENKI"}


async def main(account: str, password: str) -> None:
    async with aiohttp.ClientSession() as http:
        api = ZendureHemsApi(http)
        await api.login(account, password)
        systems = await api.systems()
        print(f"Signed in, {len(systems)} system(s).")
        for system_id in systems:
            state = await api.state(system_id)
            print(f"  checkMode={state.check_mode} ({NAMES.get(state.check_mode, 'unknown')})")
            print(f"  custom mode power={state.base_power} W")
            print(f"  custom mode schedule: {'yes' if state.base_load else 'no'}")


if __name__ == "__main__":
    try:
        asyncio.run(main(input("Zendure account: ").strip(), getpass("Password: ")))
    except ApiError as err:
        sys.exit(f"Failed: {err}")
