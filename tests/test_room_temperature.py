"""Telling pass-through devices the room temperature: calibration and external input."""

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.ember.const import (
    CALIBRATION_SETTLE,
    EXTERNAL_INPUT_REFRESH,
    SUBENTRY_THERMOSTAT,
)

from .conftest import (
    PASS_THROUGH,
    SENSOR,
    SWITCH,
    VALVE,
    Devices,
    add_thermostat,
    same_device,
    set_temperature,
)

CALIBRATION = {"temperature_calibration": ["number.calibration"]}
EXTERNAL_INPUT = {"external_temperature_input": ["number.external_input"]}


async def test_calibration_makes_the_device_read_the_room(
    hass: HomeAssistant, devices: Devices
) -> None:
    devices.trv.external(current_temperature=17)
    same_device(hass, "climate.trv", "number.calibration")
    handle = await add_thermostat(hass, PASS_THROUGH, **CALIBRATION)
    assert devices.calibration.calls == [-1.0]

    # Until the device reports with the new offset, correcting again would count it twice.
    set_temperature(hass, 15)
    await handle.thermostat.async_control()
    assert devices.calibration.calls == [-1.0]

    devices.trv.external(current_temperature=16)
    await hass.async_block_till_done()
    await handle.thermostat.async_control()
    assert devices.calibration.calls == [-1.0, -2.0]
    # A new reading isn't an outside change of the target.
    assert not handle.thermostat.manual


async def test_calibration_is_corrected_again_if_the_device_never_reports(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    devices.trv.external(current_temperature=17)
    same_device(hass, "climate.trv", "number.calibration")
    handle = await add_thermostat(hass, PASS_THROUGH, **CALIBRATION)
    assert devices.calibration.calls == [-1.0]

    freezer.tick(timedelta(seconds=CALIBRATION_SETTLE + 1))
    set_temperature(hass, 15)
    await handle.thermostat.async_control()
    assert devices.calibration.calls == [-1.0, -3.0]


async def test_small_calibration_changes_are_not_written(
    hass: HomeAssistant, devices: Devices
) -> None:
    devices.trv.external(current_temperature=16.2)
    same_device(hass, "climate.trv", "number.calibration")
    await add_thermostat(hass, PASS_THROUGH, **CALIBRATION)
    assert devices.calibration.calls == []


async def test_calibration_on_another_device_is_ignored(
    hass: HomeAssistant, devices: Devices
) -> None:
    devices.trv.external(current_temperature=17)
    same_device(hass, "climate.trv2", "number.calibration")
    await add_thermostat(hass, PASS_THROUGH, **CALIBRATION)
    assert devices.calibration.calls == []


async def test_external_input_gets_the_room_temperature(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    handle = await add_thermostat(hass, PASS_THROUGH, **EXTERNAL_INPUT)
    assert devices.external_input.calls == [16.0]

    set_temperature(hass, 16.2)
    await handle.thermostat.async_control()
    assert devices.external_input.calls == [16.0]

    set_temperature(hass, 16.4)
    await handle.thermostat.async_control()
    assert devices.external_input.calls == [16.0, 16.4]

    # Written again unchanged, so a device that drops stale readings keeps it.
    freezer.tick(timedelta(seconds=EXTERNAL_INPUT_REFRESH + 1))
    set_temperature(hass, 16.4)
    await handle.thermostat.async_control()
    assert devices.external_input.calls == [16.0, 16.4, 16.4]


async def test_room_temperature_is_sent_under_manual_control(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    handle = await add_thermostat(hass, PASS_THROUGH, **EXTERNAL_INPUT)
    # Past the settle window, so the change counts as someone else's.
    freezer.tick(timedelta(seconds=60))
    devices.trv.external(native_target_temperature=21)
    await hass.async_block_till_done()
    assert handle.thermostat.manual
    devices.trv.calls.clear()

    set_temperature(hass, 17)
    await handle.thermostat.async_control()
    assert devices.external_input.calls == [16.0, 17.0]
    assert devices.trv.calls == []


async def test_nothing_is_sent_while_the_room_sensor_is_broken(
    hass: HomeAssistant, devices: Devices
) -> None:
    set_temperature(hass, "unavailable")
    handle = await add_thermostat(hass, PASS_THROUGH, **EXTERNAL_INPUT)
    await handle.thermostat.async_control()
    assert devices.external_input.calls == []


async def _start(hass: HomeAssistant) -> tuple[Any, dict[str, Any]]:
    handle = await add_thermostat(hass, SWITCH)
    result = await hass.config_entries.subentries.async_init(
        (handle.entry.entry_id, SUBENTRY_THERMOSTAT), context={"source": SOURCE_USER}
    )
    return handle, result


@pytest.mark.parametrize(
    ("values", "error"),
    [
        ({"heaters": ["switch.plug"], **CALIBRATION}, "room_temperature_needs_pass_through"),
        ({**VALVE, **EXTERNAL_INPUT}, "room_temperature_needs_pass_through"),
        ({**PASS_THROUGH, **{"temperature_calibration": ["number.opening"]}},
         "room_temperature_not_on_heater"),
        ({**PASS_THROUGH, **CALIBRATION, **EXTERNAL_INPUT}, "room_temperature_one_per_heater"),
    ],
)
async def test_validation(
    hass: HomeAssistant, devices: Devices, values: dict[str, Any], error: str
) -> None:
    same_device(hass, "climate.trv", "number.calibration", "number.external_input")
    _, result = await _start(hass)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "Study", "temperature_sensor": SENSOR, **values}
    )
    assert result["errors"] == {"base": error}


async def test_add_with_calibration(hass: HomeAssistant, devices: Devices) -> None:
    same_device(hass, "climate.trv", "number.calibration")
    handle, result = await _start(hass)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {"name": "Study", "temperature_sensor": SENSOR, **PASS_THROUGH, **CALIBRATION},
    )
    assert result["step_id"] == "settings"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {"central_heating": True, "use_central_presets": True, "use_central_control": True},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    subentry = list(handle.entry.subentries.values())[-1]
    assert subentry.data["temperature_calibration"] == ["number.calibration"]
