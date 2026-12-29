# Zendure Mode Switcher for Home Assistant

**English** | [Français](README.fr.md)

Changes the **operating mode** of a Zendure energy system from Home Assistant, as the app does.
The mode is **read locally** from the batteries; the cloud is only used to change it. Designed for
installations with a Power Hub, where the hub overrides local commands sent to the batteries.

> **Test version.** Verified on one real installation (Power Hub 1P and two SolarFlow 4000 Mix
> Pro): Custom → Self-consumption → Custom. The other modes and the power setting have not been
> tried from this integration yet.
> Unofficial project, not affiliated with Zendure. The API it uses is undocumented and may change.

## Entities

| Entity | Purpose |
|---|---|
| Mode | Auto, Self-consumption, TOU, Custom or ZENKI (AI) |
| Custom mode power | Power stored by Zendure, in W: positive to discharge, negative to charge (also from the grid). Setting it does not change the mode. |
| Minimum / maximum charge level | Reserve (5 to 50 %) and level not to exceed (70 to 100 %) |
| Maximum charge / discharge power | Limits of the system, in W, from 600 W |
| Last order (diagnostic) | Success or Failed; attributes: order, value, time and cause. Kept over restarts. |
| Mode code (diagnostic, disabled by default) | Raw value, with per-battery details: 0, 9, 10, 11 or 12 |

- Names follow the language of HA (English or French); entity IDs are always in
  English and end with the system name, for example `number.hems_custom_mode_power_home`.
- The custom mode power is read from the cloud at startup, when custom mode becomes active and after
  an order. Another change made in the app is not seen here. If it cannot be read, the last known
  value is shown, or 0. This read never signs in again, so it does not sign the app out.
- The mode is read from the batteries every 10 s, without an account or Internet access.
- After an order, HA waits up to 30 s for every battery to show the new mode. Otherwise the action
  fails with a message.
- If the batteries disagree, or if the mode is not in the list, it is shown as "unknown".
- Nothing is ever written to the batteries: with a Power Hub, a local order does not change the
  system mode.
- The four limits are read from the batteries and changed through the cloud, as the app does.
- **A minimum level above the current charge makes the batteries charge at once, at high power, from
  the grid** (4000 W measured).
- The maximum powers cannot exceed the highest limit HA has already seen: above a threshold that
  depends on the country, the app asks for a signed safety agreement. To go higher, set the limit in
  the app first.
- Starting, stopping or reloading the integration sends no order.
- The custom mode schedule set in the app is kept.
- Switching to custom mode immediately applies the last stored power: set the power first, then
  the mode.
- The app requires a meter for self-consumption, a configured tariff for TOU, and a meter, a tariff
  and the home location for ZENKI. Set these up in the app before using those modes here.

## Account

- **Home Assistant: the account that owns the system.** A guest account is not allowed to change
  the mode.
- **Phone: a guest account**, to view the system (in the app: manage the system > family members >
  invite members).

According to the [zendure_cloud](https://github.com/Ebenhoeh80/zendure_cloud) project, signing in
closes the other session of the same account. You can still sign in to the app with the owner
account to change a setting: at the next order, HA signs in again and the app is signed out.
Reading the mode is not affected, since it is local.

Home Assistant stores the password and the token in its configuration, in plain text, as it does
for other integrations.

## Installation

**With HACS:** menu > Custom repositories, add `https://github.com/mypplication/zendure-mode-switcher`
(type Integration), then download **Zendure Mode Switcher**.

**Without HACS:** copy `custom_components/zendure_mode_switcher` into the `custom_components` folder of
Home Assistant.

Then restart, and add **Zendure Mode Switcher** in Settings > Devices & services. The batteries of the
system are searched for on the network and suggested in a list. If one is missing, type its IP
address (not the hub's). If a battery changes address later,
HA follows it automatically; otherwise use **Reconfigure**.

Home Assistant 2026.10 or later is required.

## Example

```yaml
action: select.select_option
target:
  entity_id: select.hems_mode_home
data:
  option: self_consumption  # or auto, tou, custom, zenki
```

To switch to custom mode at a given power, use the dedicated action. It sets the power first, so
the previous one is never applied by the switch:

```yaml
action: zendure_mode_switcher.set_custom_mode
target:
  entity_id: select.hems_mode_home
data:
  power: 300
```

## Check access without Home Assistant

Read-only, no order is sent:

```bash
python3 -m venv .venv && .venv/bin/pip install aiohttp && .venv/bin/python tools/read_mode.py
```

## Releases

Actions > **Release** > Run workflow, then choose `patch`, `minor` or `major`. The workflow runs
the checks, updates the version, creates the tag and publishes the archive used by HACS.

## Development

```bash
pip install -r requirements-test.txt && pytest
```

## License

Apache 2.0. The client and the request signature come from
[Ebenhoeh80/zendure_cloud](https://github.com/Ebenhoeh80/zendure_cloud) (Apache 2.0), modified.

The icon is based on the Zendure logo, which belongs to Zendure.
