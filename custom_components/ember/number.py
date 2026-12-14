"""The preset temperatures of each thermostat with its own presets."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import EmberConfigEntry
from .const import AWAY_SUFFIX, DOMAIN, MAX_TEMP, MIN_TEMP, PRESETS, TEMP_STEP
from .thermostat import Thermostat

KEYS = [key for preset in PRESETS for key in (preset, f"{preset}{AWAY_SUFFIX}")]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EmberConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a number per preset temperature to each thermostat with its own presets."""
    registry = er.async_get(hass)
    for subentry_id, thermostat in entry.runtime_data.items():
        if thermostat.own_presets:
            async_add_entities(
                [PresetTemperature(thermostat, key) for key in KEYS],
                config_subentry_id=subentry_id,
            )
            continue
        # Back on the central presets: remove the numbers instead of leaving them unavailable.
        for key in KEYS:
            if entity_id := registry.async_get_entity_id(
                "number", DOMAIN, f"{subentry_id}_{key}"
            ):
                registry.async_remove(entity_id)


class PresetTemperature(NumberEntity):
    """One of a thermostat's own preset temperatures; changing it doesn't restart anything."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = MIN_TEMP
    _attr_native_max_value = MAX_TEMP
    _attr_native_step = TEMP_STEP

    def __init__(self, thermostat: Thermostat, key: str) -> None:
        """Initialise."""
        self.thermostat = thermostat
        self.key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{thermostat.subentry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, thermostat.subentry_id)})
        self._refresh()

    async def async_added_to_hass(self) -> None:
        """Follow the thermostat."""
        self.async_on_remove(self.thermostat.add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self._refresh()
        self.async_write_ha_state()

    def _refresh(self) -> None:
        self._attr_native_value = float(self.thermostat.presets[self.key])

    async def async_set_native_value(self, value: float) -> None:
        """Change the temperature for the running thermostat and in its settings."""
        await self.thermostat.async_set_preset_temperature(self.key, value)
