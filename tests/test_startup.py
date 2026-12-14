"""The first state each entity writes after a restart."""

from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import mock_restore_cache_with_extra_data

from .conftest import CLIMATE, SWITCH, Devices, add_thermostat, central, state

OUTPUT = "sensor.living_room_output"
INTEGRAL = "sensor.living_room_integral"
# Without integral or derivative, the output is Kp times the 1 K below Eco.
NO_I = central(control={"kp": 50, "ki": 0, "kd": 0})


def _restore(hass: HomeAssistant, **extra: object) -> None:
    data = {
        "hvac_mode": "heat",
        "preset": "eco",
        "manual_target": None,
        "integral": 0,
        "manual_until": None,
        **extra,
    }
    mock_restore_cache_with_extra_data(hass, [(State(CLIMATE, data["hvac_mode"]), data)])


def _record_first(hass: HomeAssistant) -> dict[str, State]:
    first: dict[str, State] = {}

    @callback
    def record(event: Event[EventStateChangedData]) -> None:
        if (new := event.data["new_state"]) is not None:
            first.setdefault(event.data["entity_id"], new)

    hass.bus.async_listen(EVENT_STATE_CHANGED, record)
    return first


async def test_climate_first_state_is_restored(hass: HomeAssistant, devices: Devices) -> None:
    _restore(hass, preset="frost")
    first = _record_first(hass)
    await add_thermostat(hass, SWITCH)
    climate = first[CLIMATE]
    assert climate.state == "heat"
    assert climate.attributes["preset_mode"] == "frost"
    assert climate.attributes["temperature"] == state(hass).attributes["temperature"]
    assert climate.attributes["current_temperature"] == 16


async def test_climate_first_state_is_restored_off(hass: HomeAssistant, devices: Devices) -> None:
    _restore(hass, hvac_mode="off", preset=None, manual_target=21.5)
    first = _record_first(hass)
    await add_thermostat(hass, SWITCH)
    climate = first[CLIMATE]
    assert climate.state == "off"
    assert climate.attributes["preset_mode"] == "none"
    assert climate.attributes["temperature"] == 21.5


async def test_first_output_is_worked_out(hass: HomeAssistant, devices: Devices) -> None:
    _restore(hass)
    first = _record_first(hass)
    await add_thermostat(hass, SWITCH, options=NO_I)
    assert first[CLIMATE].attributes["output"] == 50
    assert first[OUTPUT].state == "50.0"


async def test_first_integral_is_restored(hass: HomeAssistant, devices: Devices) -> None:
    _restore(hass, integral=42)
    handle = await add_thermostat(hass, SWITCH, options=NO_I)
    er.async_get(hass).async_update_entity(INTEGRAL, disabled_by=None)
    # A reload restores the thermostat like a restart does.
    first = _record_first(hass)
    assert await hass.config_entries.async_reload(handle.entry.entry_id)
    await hass.async_block_till_done()
    assert first[INTEGRAL].state == "42.0"
