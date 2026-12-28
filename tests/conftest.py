"""Faux cloud Zendure : aucun appel réseau réel."""

import json

import pytest
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

from custom_components.zendure_hems.const import DOMAIN

LOGIN = "https://app.zendure.tech/v2/auth/app/token"
BASE = "https://region.example/eu/"
SYSTEM = 4242


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Autorise l'intégration du dépôt."""


class FakeCloud:
    """Garde l'état et note les requêtes."""

    def __init__(self) -> None:
        self.detail = {
            "checkMode": 10,
            "modeType": 10,
            "basePower": 100,
            "baseLoad": "",
            "dischargeLimit": 5000,
        }
        self.systems = [{"id": SYSTEM, "name": "Maison"}]
        self.token = "jeton-1"
        self.logins = 0
        self.login_code = 200
        self.submit_code = 200
        self.apply = True
        self.calls: list[tuple[str, dict]] = []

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
            self.token = f"jeton-{self.logins + 1}"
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
        return reply(self.submit_code, SYSTEM)

    def current_token(self) -> str:
        headers = self.mock.mock_calls[-1][3]
        return headers["Blade-Auth"].removeprefix("bearer ")


@pytest.fixture
def cloud(aioclient_mock) -> FakeCloud:
    fake = FakeCloud()
    fake.mock = aioclient_mock
    for url in (LOGIN, *(f"{BASE}hems/system/{p}" for p in ("list", "detail", "submit"))):
        aioclient_mock.post(url, side_effect=fake.handle)
    return fake


@pytest.fixture
def entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Maison",
        unique_id=str(SYSTEM),
        data={
            CONF_USERNAME: "a@example.com",
            CONF_PASSWORD: "secret",
            "token": "jeton-1",
            "base_url": BASE,
            "system_id": SYSTEM,
        },
    )
    entry.add_to_hass(hass)
    return entry
