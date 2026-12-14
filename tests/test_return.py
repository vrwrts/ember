"""Devices and inputs that come back from unavailable or unknown, such as after a restart."""

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import async_fire_time_changed

from .conftest import (
    PASS_THROUGH,
    SWITCH,
    VALVE,
    Devices,
    add_thermostat,
    central,
    set_temperature,
    state,
)

# Kp only: the test room is 1 K below Eco, which gives 50 %.
OPTIONS = central(control={"kp": 50, "ki": 0, "kd": 0})


async def _wait(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def _opening(hass: HomeAssistant) -> float:
    return float(state(hass, "number.opening").state)


def _closing(hass: HomeAssistant) -> float:
    return float(state(hass, "number.closing").state)


async def test_trv_reporting_after_start_replaces_the_hand_back(
    hass: HomeAssistant, devices: Devices
) -> None:
    # After a restart Zigbee2MQTT shows the TRV as unknown until it reports,
    # and it still has the hand-back's 100/100.
    for entity_id in ("climate.trv", "number.opening", "number.closing"):
        hass.states.async_set(entity_id, "unknown")
    await add_thermostat(hass, VALVE, options=OPTIONS)
    assert devices.opening.calls == devices.closing.calls == []

    for entity in (devices.trv, devices.opening, devices.closing):
        entity.async_write_ha_state()
    await hass.async_block_till_done()
    assert state(hass, "climate.trv").attributes["temperature"] == 17
    assert _opening(hass) == 50
    assert _closing(hass) == 50


async def test_degree_entity_coming_back_gets_the_position(
    hass: HomeAssistant, devices: Devices
) -> None:
    hass.states.async_set("number.closing", "unknown")
    await add_thermostat(hass, VALVE, options=OPTIONS)
    assert _opening(hass) == 50

    devices.closing.async_write_ha_state()
    await hass.async_block_till_done()
    assert _closing(hass) == 50


async def test_switch_coming_back_joins_the_cycle(
    hass: HomeAssistant, devices: Devices
) -> None:
    hass.states.async_set("switch.heater", "unknown")
    handle = await add_thermostat(hass, SWITCH, options=OPTIONS)
    assert handle.thermostat.output == 50

    devices.heater.async_write_ha_state()
    await hass.async_block_till_done()
    assert state(hass, "switch.heater").state == "on"


async def test_external_input_coming_back_gets_the_room_temperature(
    hass: HomeAssistant, devices: Devices
) -> None:
    hass.states.async_set("number.external_input", "unknown")
    await add_thermostat(
        hass, PASS_THROUGH, external_temperature_input=["number.external_input"]
    )
    assert devices.external_input.calls == []

    devices.external_input.async_write_ha_state()
    await hass.async_block_till_done()
    assert devices.external_input.calls == [16.0]


async def test_room_sensor_coming_back_is_used_straight_away(
    hass: HomeAssistant, devices: Devices
) -> None:
    set_temperature(hass, "unknown")
    handle = await add_thermostat(hass, VALVE, options=OPTIONS)
    assert handle.thermostat.output == 20

    set_temperature(hass, 16)
    await hass.async_block_till_done()
    assert handle.thermostat.output == 50
    assert _opening(hass) == 50


async def test_unknown_sensor_gets_the_timeout_before_it_counts_as_broken(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    set_temperature(hass, "unknown")
    handle = await add_thermostat(hass, VALVE, options=OPTIONS)
    issue_id = f"stale_sensor_{handle.subentry_id}"
    # No reading yet, so the fallback output, but no repair issue.
    assert handle.thermostat.output == 20
    assert not handle.thermostat.stale
    assert ir.async_get(hass).async_get_issue("ember", issue_id) is None

    await _wait(hass, freezer, 121 * 60)
    assert handle.thermostat.stale
    assert ir.async_get(hass).async_get_issue("ember", issue_id) is not None


async def test_supply_sensor_coming_back_is_used_straight_away(
    hass: HomeAssistant, devices: Devices
) -> None:
    hass.states.async_set("sensor.supply", "unknown")
    handle = await add_thermostat(
        hass, VALVE, options=central(control=OPTIONS["control"], supply={"entity": "sensor.supply"})
    )
    assert handle.thermostat.output == 50

    # Colder than the 55 °C reference, so the room needs more output.
    hass.states.async_set("sensor.supply", "46", {"unit_of_measurement": "°C"})
    await hass.async_block_till_done()
    assert handle.thermostat.output > 50


async def test_trv_reporting_after_a_dropout_is_not_manual_control(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    handle = await add_thermostat(hass, VALVE, options=OPTIONS)
    await _wait(hass, freezer, 60)
    hass.states.async_set("climate.trv", "unknown")
    await hass.async_block_till_done()

    # A TRV often reports more than once as it comes back.
    devices.trv.external(native_target_temperature=17)
    await hass.async_block_till_done()
    devices.trv.external(native_target_temperature=35)
    await hass.async_block_till_done()
    assert not handle.thermostat.manual

    # It still notices a change made later.
    await _wait(hass, freezer, 60)
    devices.trv.external(native_target_temperature=22)
    await hass.async_block_till_done()
    assert handle.thermostat.manual
