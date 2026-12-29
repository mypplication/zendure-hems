"""Fake Zendure cloud: no real network call."""

import json

import pytest
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

from custom_components.zendure_mode_switcher.const import DOMAIN
from custom_components.zendure_mode_switcher.discovery import FoundBattery

LOGIN = "https://app.zendure.tech/v2/auth/app/token"
BASE = "https://region.example/eu/"
SYSTEM = 4242
LEFT, RIGHT = "192.0.2.1", "192.0.2.2"
BATTERIES = [{"host": LEFT, "serial": "SN-1"}, {"host": RIGHT, "serial": "SN-2"}]


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations, mock_async_zeroconf):
    """Enable the integration of this repository, without network access."""


@pytest.fixture(autouse=True)
def found(monkeypatch) -> list[FoundBattery]:
    """Batteries found on the network: none by default."""
    items: list[FoundBattery] = []

    async def discover(hass, system_id):
        assert system_id == SYSTEM
        return items

    monkeypatch.setattr(
        "custom_components.zendure_mode_switcher.config_flow.async_discover", discover
    )
    return items


class FakeCloud:
    """Keeps the state and records the requests."""

    def __init__(self) -> None:
        self.detail = {
            "checkMode": 10,
            "modeType": 10,
            "basePower": 100,
            "baseLoad": "",
            "chargeLimit": 2000,
            "dischargeLimit": 5000,
            "minSoc": 200,
            "socSet": 920,
            "psSwitch": 0,
            "psReserve": 0,
        }
        self.systems = [{"id": SYSTEM, "name": "Home"}]
        self.token = "token-1"
        self.logins = 0
        self.login_code = 200
        self.submit_code = 200
        self.apply = True
        self.calls: list[tuple[str, dict]] = []
        # Batteries: mode shown, or None if silent.
        self.modes: dict[str, int | None] = {LEFT: 10, RIGHT: 10}
        self.local_system = SYSTEM
        self.follow = True
        self.charge_limit: int | None = 2000
        self.local_methods: set[str] = set()

    @property
    def orders(self) -> list[tuple[str, dict]]:
        """Requests, except the reads of the state."""
        return [call for call in self.calls if call[0] != "hems/system/detail"]

    @property
    def submits(self) -> list[dict]:
        return [body for path, body in self.calls if path == "hems/system/submit"]

    async def handle(self, method, url, data) -> AiohttpClientMockResponse:
        url = str(url)
        body = json.loads(data)

        def reply(code, content=None):
            return AiohttpClientMockResponse(
                method, url, json={"code": code, "data": content, "msg": "x"}
            )

        if url == LOGIN:
            self.logins += 1
            if self.login_code != 200:
                return reply(self.login_code)
            self.token = f"token-{self.logins + 1}"
            return reply(200, {"accessToken": self.token, "serverNodeUrl": BASE})
        assert url.startswith(BASE)
        path = url.removeprefix(BASE)
        self.calls.append((path, body))
        if self.current_token() != self.token:
            return reply(401)
        if path == "hems/system/list":
            return reply(200, self.systems)
        assert body["id"] == SYSTEM
        if path == "hems/system/detail":
            return reply(200, self.detail)
        assert path == "hems/system/submit"
        if self.submit_code == 200 and self.apply:
            self.detail.update({k: v for k, v in body.items() if k != "id"})
            if self.follow and "checkMode" in body:
                self.modes = dict.fromkeys(self.modes, body["checkMode"])
        return reply(self.submit_code, SYSTEM)

    async def battery(self, method, url, data) -> AiohttpClientMockResponse:
        if self.modes[url.host] is None:
            raise TimeoutError
        serial = next(b["serial"] for b in BATTERIES if b["host"] == url.host)
        if url.path == "/properties/report":
            return AiohttpClientMockResponse(method, url, json={"sn": serial})
        self.local_methods.add(data["method"])
        assert data["sn"] == serial
        content = {
            "hemsId": self.local_system,
            "modeType": self.modes[url.host],
            "checkMode": 0,
            "chargeLimit": self.charge_limit and self.detail["chargeLimit"],
            "dischargeLimit": self.detail["dischargeLimit"],
            "minSoc": self.detail["minSoc"],
            "maxSoc": self.detail["socSet"],
        }
        return AiohttpClientMockResponse(method, url, json=content)

    def current_token(self) -> str:
        headers = self.mock.mock_calls[-1][3]
        return headers["Blade-Auth"].removeprefix("bearer ")


@pytest.fixture
def cloud(aioclient_mock) -> FakeCloud:
    fake = FakeCloud()
    fake.mock = aioclient_mock
    for url in (LOGIN, *(f"{BASE}hems/system/{p}" for p in ("list", "detail", "submit"))):
        aioclient_mock.post(url, side_effect=fake.handle)
    for host in (LEFT, RIGHT):
        aioclient_mock.get(f"http://{host}/properties/report", side_effect=fake.battery)
        aioclient_mock.post(f"http://{host}/rpc", side_effect=fake.battery)
    return fake


@pytest.fixture(autouse=True)
def _no_delay(monkeypatch):
    monkeypatch.setattr("custom_components.zendure_mode_switcher.coordinator.CONFIRM_DELAY_S", 0)


@pytest.fixture
def entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Home",
        unique_id=str(SYSTEM),
        data={
            CONF_USERNAME: "a@example.com",
            CONF_PASSWORD: "secret",
            "token": "token-1",
            "base_url": BASE,
            "system_id": SYSTEM,
            "batteries": BATTERIES,
        },
    )
    entry.add_to_hass(hass)
    return entry
