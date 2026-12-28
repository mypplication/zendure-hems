#!/usr/bin/env python3
"""Try a mode change through the cloud, checked locally on the batteries.

Usage: try_mode.py BATTERY_IP [BATTERY_IP...]

Reads first without changing anything. Every order requires typing YES. The password is
asked at startup and never stored.
"""

import asyncio
import sys
import time
from getpass import getpass
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parent.parent
# Last in the list: the integration's `select.py` would otherwise shadow the standard module.
sys.path.append(str(ROOT / "custom_components" / "zendure_mode_switcher"))

from client import ApiError, LocalBattery, LocalError, ZendureHemsApi  # noqa: E402

NAMES = {0: "Auto", 9: "Self-consumption", 10: "TOU", 11: "Custom", 12: "ZENKI"}


def name(mode: int | None) -> str:
    return f"{NAMES.get(mode, 'unknown')} ({mode})"


async def local_modes(batteries: list[LocalBattery]) -> list[int]:
    return [(await battery.state()).mode for battery in batteries]


async def order(api, system_id: int, batteries: list[LocalBattery], mode: int) -> bool:
    """Send an order and wait up to 30 s for every battery to follow it."""
    start = time.monotonic()
    await api.set_mode(system_id, mode)
    print("  Zendure accepted the order.")
    modes: list[int] = []
    while time.monotonic() - start < 30:
        modes = await local_modes(batteries)
        if all(value == mode for value in modes):
            print(f"  SUCCESS: batteries in {name(mode)} after {time.monotonic() - start:.0f} s.")
            return True
        await asyncio.sleep(2)
    print(f"  NOT FOLLOWED after 30 s: batteries in {', '.join(map(name, modes))}.")
    return False


def confirm(question: str) -> bool:
    return input(f"{question} Type YES to confirm: ").strip() == "YES"


async def main(hosts: list[str], account: str, password: str) -> None:
    async with aiohttp.ClientSession() as http:
        batteries = [LocalBattery(http, host) for host in hosts]
        for battery in batteries:
            await battery.identify()
        states = [await battery.state() for battery in batteries]

        api = ZendureHemsApi(http)
        await api.login(account, password)
        systems = await api.systems()
        print(f"Signed in, {len(systems)} visible system(s).")
        system_id = states[0].system_id
        if system_id not in systems or any(s.system_id != system_id for s in states):
            sys.exit("This account does not see the system of the batteries: pending invitation?")

        cloud = await api.state(system_id)
        before = states[0].mode
        print(f"  Mode in the cloud    : {name(cloud.check_mode)}")
        print(f"  Mode of the batteries: {', '.join(name(s.mode) for s in states)}")
        if any(s.mode != before for s in states) or cloud.check_mode != before:
            sys.exit("The modes do not match: no order sent.")

        target = 10 if before == 9 else 9
        if not confirm(f"\nSwitch to {name(target)}?"):
            sys.exit("No order sent.")
        await order(api, system_id, batteries, target)
        if confirm(f"\nRestore {name(before)}?"):
            await order(api, system_id, batteries, before)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        login = input("Zendure account: ").strip()
        asyncio.run(main(sys.argv[1:], login, getpass("Password: ")))
    except (ApiError, LocalError) as err:
        sys.exit(f"Failed: {err}")
