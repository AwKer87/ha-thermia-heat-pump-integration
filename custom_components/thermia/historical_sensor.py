"""Sensors exposing the latest sample from Thermia historical registers."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .historical_coordinator import HISTORICAL_REGISTERS, ThermiaHistoricalCoordinator


class ThermiaHistoricalSensor(
    CoordinatorEntity[ThermiaHistoricalCoordinator], SensorEntity
):
    """Expose the latest historical sample as a normal Home Assistant sensor."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True

    def __init__(self, coordinator, device, index, register_name):
        super().__init__(coordinator, context=(index, register_name))
        self._device = device
        self._index = index
        self._register_name = register_name
        label, unit = HISTORICAL_REGISTERS[register_name]
        self._attr_name = label
        self._attr_unique_id = f"{device.id}_{register_name.lower()}_history"
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = "mdi:chart-line"
        self._attr_entity_registry_enabled_default = False

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self._device.id)},
            "name": self._device.name,
            "manufacturer": "Thermia",
            "model": self._device.model,
            "model_id": self._device.model_id,
        }

    @property
    def native_value(self):
        return self.coordinator.data.get(self._index, {}).get(self._register_name)
