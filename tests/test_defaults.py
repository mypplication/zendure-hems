"""State right after the setup, before any setting."""

from .test_entities import CODE, POWER, setup


async def test_default_state(hass, cloud, entry):
    await setup(hass, entry)
    assert hass.states.get(CODE) is None
    assert hass.states.get(POWER).state == "0"
    assert cloud.calls == []
