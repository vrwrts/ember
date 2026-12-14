"""A thermostat's own preset temperatures as number entities, and its own presence entity."""

from datetime import timedelta

import pytest

from freezegun.api import FrozenDateTimeFactory

from homeassistant.config_entries import SOURCE_RECONFIGURE
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.ember.const import DEFAULT_PRESETS, SUBENTRY_THERMOSTAT

from .conftest import (
    PASS_THROUGH,
    SENSOR,
    Devices,
    Handle,
    add_thermostat,
    call,
    central,
    state,
)

FROST = "number.living_room_frost_temperature"
FROST_AWAY = "number.living_room_frost_away_temperature"


def trv_target(hass: HomeAssistant) -> float:
    return state(hass, "climate.trv").attributes["temperature"]


async def _own_presets(hass: HomeAssistant, **kwargs: object) -> Handle:
    return await add_thermostat(
        hass, PASS_THROUGH, use_central_presets=False, presets=dict(DEFAULT_PRESETS), **kwargs
    )


async def _set(hass: HomeAssistant, entity_id: str, value: float) -> None:
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": value}, blocking=True
    )
    await hass.async_block_till_done()


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_numbers_for_own_presets(hass: HomeAssistant, devices: Devices) -> None:
    await _own_presets(hass)
    for preset in ("frost", "eco", "comfort", "boost"):
        home = state(hass, f"number.living_room_{preset}_temperature")
        away = state(hass, f"number.living_room_{preset}_away_temperature")
        assert float(home.state) == DEFAULT_PRESETS[preset]
        assert float(away.state) == DEFAULT_PRESETS[f"{preset}_away"]
    attributes = state(hass, FROST).attributes
    assert (attributes["min"], attributes["max"], attributes["step"]) == (5, 30, 0.5)
    assert attributes["unit_of_measurement"] == "°C"


async def test_numbers_are_disabled_by_default(hass: HomeAssistant, devices: Devices) -> None:
    await _own_presets(hass)
    entity = er.async_get(hass).async_get(FROST)
    assert entity is not None
    assert entity.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert entity.entity_category is EntityCategory.CONFIG
    assert hass.states.get(FROST) is None


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_no_numbers_with_central_presets(hass: HomeAssistant, devices: Devices) -> None:
    await add_thermostat(hass, PASS_THROUGH)
    assert hass.states.async_entity_ids("number") == [
        "number.opening",
        "number.closing",
        "number.calibration",
        "number.external_input",
    ]


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_number_change_applies_without_restart(
    hass: HomeAssistant, devices: Devices
) -> None:
    handle = await _own_presets(hass)
    thermostat = handle.thermostat
    await call(hass, "set_preset_mode", preset_mode="frost")
    assert trv_target(hass) == 7

    await _set(hass, FROST, 15)
    assert handle.thermostat is thermostat
    assert trv_target(hass) == 15
    assert state(hass).attributes["temperature"] == 15
    assert float(state(hass, FROST).state) == 15
    assert handle.entry.subentries[handle.subentry_id].data["presets"] == {
        **DEFAULT_PRESETS,
        "frost": 15,
    }


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_number_change_keeps_manual_control(
    hass: HomeAssistant, devices: Devices, freezer: FrozenDateTimeFactory
) -> None:
    handle = await _own_presets(hass)
    freezer.tick(timedelta(seconds=60))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    devices.trv.external(native_target_temperature=22)
    await hass.async_block_till_done()
    thermostat = handle.thermostat
    assert thermostat.manual
    devices.trv.calls.clear()

    await _set(hass, "number.living_room_eco_temperature", 19)
    assert handle.thermostat is thermostat
    assert thermostat.manual
    assert devices.trv.calls == []
    assert trv_target(hass) == 22
    # The new temperature is the target once manual control ends.
    assert state(hass).attributes["temperature"] == 19


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_number_change_keeps_preset_for_a_while(
    hass: HomeAssistant, devices: Devices
) -> None:
    handle = await _own_presets(hass)
    await hass.services.async_call(
        "ember",
        "set_preset_mode_for",
        {"entity_id": "climate.living_room", "preset_mode": "boost", "duration": "01:00:00"},
        blocking=True,
    )
    await hass.async_block_till_done()
    thermostat = handle.thermostat
    await _set(hass, "number.living_room_boost_temperature", 24)
    assert handle.thermostat is thermostat
    assert thermostat.preset_until is not None
    assert trv_target(hass) == 24


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_number_value_survives_restart(hass: HomeAssistant, devices: Devices) -> None:
    handle = await _own_presets(hass)
    await _set(hass, FROST_AWAY, 12.5)
    assert await hass.config_entries.async_reload(handle.entry.entry_id)
    await hass.async_block_till_done()
    assert handle.thermostat.presets["frost_away"] == 12.5
    assert float(state(hass, FROST_AWAY).state) == 12.5

    # Reconfigure shows the value too.
    result = await hass.config_entries.subentries.async_init(
        (handle.entry.entry_id, SUBENTRY_THERMOSTAT),
        context={"source": SOURCE_RECONFIGURE, "subentry_id": handle.subentry_id},
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "Living room", "temperature_sensor": SENSOR, **PASS_THROUGH}
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {"central_heating": True, "use_central_presets": False, "use_central_control": True},
    )
    assert result["step_id"] == "presets"
    frost = next(k for k in result["data_schema"].schema if str(k) == "frost")
    section = result["data_schema"].schema[frost].schema.schema
    assert {str(k): k.default() for k in section} == {"home": 7, "away": 12.5}


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_switching_to_central_presets_removes_numbers(
    hass: HomeAssistant, devices: Devices
) -> None:
    handle = await _own_presets(hass)
    registry = er.async_get(hass)
    assert registry.async_get(FROST) is not None

    subentry = handle.entry.subentries[handle.subentry_id]
    data = {k: v for k, v in subentry.data.items() if k != "presets"}
    hass.config_entries.async_update_subentry(
        handle.entry, subentry, data={**data, "use_central_presets": True}
    )
    await hass.async_block_till_done()
    assert registry.async_get(FROST) is None
    assert hass.states.get(FROST) is None

    subentry = handle.entry.subentries[handle.subentry_id]
    hass.config_entries.async_update_subentry(
        handle.entry,
        subentry,
        data={**subentry.data, "use_central_presets": False, "presets": dict(DEFAULT_PRESETS)},
    )
    await hass.async_block_till_done()
    assert float(state(hass, FROST).state) == 7


async def test_other_changes_still_restart(hass: HomeAssistant, devices: Devices) -> None:
    handle = await _own_presets(hass)
    thermostat = handle.thermostat
    subentry = handle.entry.subentries[handle.subentry_id]
    hass.config_entries.async_update_subentry(
        handle.entry,
        subentry,
        data={
            **subentry.data,
            "presets": {**DEFAULT_PRESETS, "eco": 18},
            "window_sensor": "binary_sensor.window",
        },
    )
    await hass.async_block_till_done()
    assert handle.thermostat is not thermostat
    assert handle.thermostat.presets["eco"] == 18


async def test_own_presence_overrides_central(hass: HomeAssistant, devices: Devices) -> None:
    hass.states.async_set("person.anna", "home")
    hass.states.async_set("binary_sensor.studio_in_use", "off")
    await add_thermostat(
        hass,
        PASS_THROUGH,
        options=central(presence={"entity": "person.anna"}),
        presence_entity="binary_sensor.studio_in_use",
    )
    assert trv_target(hass) == 15

    hass.states.async_set("binary_sensor.studio_in_use", "on")
    await hass.async_block_till_done()
    assert trv_target(hass) == 17

    # The central presence no longer counts for this thermostat.
    hass.states.async_set("person.anna", "not_home")
    await hass.async_block_till_done()
    assert trv_target(hass) == 17

    hass.states.async_set("binary_sensor.studio_in_use", "unavailable")
    await hass.async_block_till_done()
    assert trv_target(hass) == 17


async def test_own_presence_without_central(hass: HomeAssistant, devices: Devices) -> None:
    hass.states.async_set("binary_sensor.studio_in_use", "off")
    await add_thermostat(hass, PASS_THROUGH, presence_entity="binary_sensor.studio_in_use")
    assert trv_target(hass) == 15
