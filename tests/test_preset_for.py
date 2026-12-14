"""The ember.set_preset_mode_for action: a preset for a while."""

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest

from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    async_fire_time_changed,
    mock_restore_cache_with_extra_data,
)

from .conftest import (
    CLIMATE,
    PASS_THROUGH,
    VALVE,
    Devices,
    add_thermostat,
    call,
    central,
    state,
)


async def _wait(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def _set_for(hass: HomeAssistant, preset: str = "boost", **data: Any) -> None:
    await hass.services.async_call(
        "ember",
        "set_preset_mode_for",
        {"entity_id": CLIMATE, "preset_mode": preset, "duration": {"minutes": 15}, **data},
        blocking=True,
    )
    await hass.async_block_till_done()


def _trv_target(hass: HomeAssistant) -> float:
    return state(hass, "climate.trv").attributes["temperature"]


async def test_sets_preset_and_goes_back(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    handle = await add_thermostat(hass, PASS_THROUGH)
    await _set_for(hass)
    assert state(hass).attributes["preset_mode"] == "boost"
    assert _trv_target(hass) == 23
    until = dt_util.utcnow() + timedelta(minutes=15)
    assert state(hass).attributes["preset_until"] == until.isoformat()

    await _wait(hass, freezer, 14 * 60)
    assert handle.thermostat.preset == "boost"
    await _wait(hass, freezer, 61)
    assert state(hass).attributes["preset_mode"] == "eco"
    assert state(hass).attributes["preset_until"] is None
    assert _trv_target(hass) == 17


async def test_goes_back_to_manual_temperature(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    await add_thermostat(hass, PASS_THROUGH)
    await call(hass, "set_temperature", temperature=19.5)
    await _set_for(hass, duration="00:15:00")
    assert _trv_target(hass) == 23

    await _wait(hass, freezer, 15 * 60 + 1)
    assert state(hass).attributes["preset_mode"] == "none"
    assert state(hass).attributes["temperature"] == 19.5
    assert _trv_target(hass) == 19.5


async def test_off_stays_off(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    await add_thermostat(hass, PASS_THROUGH)
    await call(hass, "set_hvac_mode", hvac_mode="off")
    await _set_for(hass)
    assert state(hass).state == "off"
    assert state(hass).attributes["preset_mode"] == "boost"
    await _wait(hass, freezer, 15 * 60 + 1)
    assert state(hass).state == "off"
    assert state(hass).attributes["preset_mode"] == "eco"


async def test_second_call_keeps_the_first_way_back(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    handle = await add_thermostat(hass, PASS_THROUGH)
    await _set_for(hass, "comfort")
    await _wait(hass, freezer, 10 * 60)
    await _set_for(hass, "boost")
    assert _trv_target(hass) == 23

    # The first call's end has passed, the second's hasn't.
    await _wait(hass, freezer, 10 * 60)
    assert handle.thermostat.preset == "boost"
    await _wait(hass, freezer, 5 * 60 + 1)
    assert handle.thermostat.preset == "eco"
    assert _trv_target(hass) == 17


@pytest.mark.parametrize(
    ("service", "data", "preset"),
    [
        ("set_preset_mode", {"preset_mode": "comfort"}, "comfort"),
        ("set_temperature", {"temperature": 21}, None),
        ("set_hvac_mode", {"hvac_mode": "off"}, "boost"),
    ],
)
async def test_change_on_ember_ends_the_hold(
    hass: HomeAssistant,
    devices: Devices,
    freezer: FrozenDateTimeFactory,
    service: str,
    data: dict[str, Any],
    preset: str | None,
) -> None:
    handle = await add_thermostat(hass, PASS_THROUGH)
    await _set_for(hass)
    await call(hass, service, **data)
    assert state(hass).attributes["preset_until"] is None

    await _wait(hass, freezer, 15 * 60 + 1)
    assert handle.thermostat.preset == preset


async def test_device_change_goes_back_straight_away(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    handle = await add_thermostat(hass, PASS_THROUGH)
    await _set_for(hass)
    await _wait(hass, freezer, 60)
    devices.trv.external(native_target_temperature=24)
    await hass.async_block_till_done()
    assert handle.thermostat.manual
    assert state(hass).attributes["preset_mode"] == "eco"
    assert state(hass).attributes["preset_until"] is None
    assert _trv_target(hass) == 24

    # When manual control ends, Ember resumes the setting from before the hold.
    await _wait(hass, freezer, 3600)
    assert not handle.thermostat.manual
    assert _trv_target(hass) == 17


async def test_valve_entity_goes_back_straight_away(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    handle = await add_thermostat(hass, VALVE)
    await _set_for(hass)
    await hass.services.async_call(
        "valve",
        "set_valve_position",
        {"entity_id": "valve.living_room_valve", "position": 40},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert handle.thermostat.manual
    assert handle.thermostat.preset == "eco"
    assert handle.thermostat.preset_until is None


async def test_action_needs_a_target(hass: HomeAssistant, devices: Devices) -> None:
    await add_thermostat(hass, PASS_THROUGH)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "ember",
            "set_preset_mode_for",
            {"preset_mode": "boost", "duration": {"minutes": 15}},
            blocking=True,
        )


def _restore(hass: HomeAssistant, until: timedelta) -> None:
    data = {
        "hvac_mode": "heat",
        "preset": "boost",
        "manual_target": None,
        "integral": 0,
        "manual_until": None,
        "preset_until": (dt_util.utcnow() + until).isoformat(),
        "return_preset": "comfort",
        "return_target": None,
    }
    mock_restore_cache_with_extra_data(hass, [(State(CLIMATE, "heat"), data)])


async def test_hold_survives_restart(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    _restore(hass, timedelta(minutes=10))
    handle = await add_thermostat(hass, PASS_THROUGH)
    assert handle.thermostat.preset == "boost"
    assert _trv_target(hass) == 23

    await _wait(hass, freezer, 10 * 60 + 1)
    assert handle.thermostat.preset == "comfort"
    assert _trv_target(hass) == 20


async def test_hold_that_ran_out_while_stopped_goes_back(
    hass: HomeAssistant, devices: Devices
) -> None:
    _restore(hass, timedelta(minutes=-1))
    handle = await add_thermostat(hass, PASS_THROUGH)
    assert handle.thermostat.preset == "comfort"
    assert handle.thermostat.preset_until is None
    assert _trv_target(hass) == 20


async def test_hold_survives_a_settings_change(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    handle = await add_thermostat(hass, PASS_THROUGH)
    await _set_for(hass)
    until = handle.thermostat.preset_until
    old = handle.thermostat
    hass.config_entries.async_update_entry(
        handle.entry, options=central(manual_control={"timeout": 30})
    )
    await hass.async_block_till_done()
    assert handle.thermostat is not old
    assert handle.thermostat.preset == "boost"
    assert handle.thermostat.preset_until == until

    await _wait(hass, freezer, 15 * 60 + 1)
    assert handle.thermostat.preset == "eco"
    assert _trv_target(hass) == 17
