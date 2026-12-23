"""Thermia heating curve number entities."""

from __future__ import annotations

import logging

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThermiaDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

REGISTER_GROUP = "REG_GROUP_HEATING_CURVE"

# Register names and labels are taken from the register group exposed by the
# Thermia API. Only registers reported as writable are added.
HEATING_CURVE_REGISTERS = {
    "REG_HEATING_HEAT_CURVE": "Heating Curve",
    "REG_HEATING_HEAT_CURVE_MIN": "Heating Curve Minimum",
    "REG_HEATING_HEAT_CURVE_MAX": "Heating Curve Maximum",
    "REG_HEATING_CURVE_PLUS5": "Heating Curve Correction +5 °C",
    "REG_HEATING_CURVE_0": "Heating Curve Correction 0 °C",
    "REG_HEATING_CURVE_MINUS5": "Heating Curve Correction -5 °C",
    "REG_HEATING_HEAT_STOP": "Heating Stop",
}


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up writable heating curve number entities."""
    coordinator: ThermiaDataUpdateCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities = []

    for idx, heat_pump in enumerate(coordinator.data.heat_pumps):
        for register_name, label in HEATING_CURVE_REGISTERS.items():
            register_data = await hass.async_add_executor_job(
                heat_pump.get_register_data_by_register_group_and_name,
                REGISTER_GROUP,
                register_name,
            )
            if register_data is None or register_data.get("isReadOnly", True):
                continue
            entities.append(
                ThermiaHeatingCurveNumber(
                    coordinator, idx, register_name, label, register_data
                )
            )

    async_add_entities(entities)


class ThermiaHeatingCurveNumber(
    CoordinatorEntity[ThermiaDataUpdateCoordinator], NumberEntity
):
    """A writable Thermia heating curve register."""

    _attr_mode = NumberMode.SLIDER
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:chart-bell-curve-cumulative"

    def __init__(
        self,
        coordinator: ThermiaDataUpdateCoordinator,
        idx: int,
        register_name: str,
        label: str,
        register_data: dict,
    ) -> None:
        super().__init__(coordinator)
        self.idx = idx
        self.register_name = register_name
        self._attr_name = label
        self._attr_unique_id = (
            f"{coordinator.data.heat_pumps[idx].id}_{register_name.lower()}"
        )
        self._attr_native_min_value = float(register_data["minValue"])
        self._attr_native_max_value = float(register_data["maxValue"])
        self._attr_native_step = float(register_data["step"])
        self._attr_native_value = float(register_data["value"])

    @property
    def available(self) -> bool:
        """Return whether the heat pump is online."""
        return self.coordinator.data.heat_pumps[self.idx].is_online

    @property
    def device_info(self):
        """Return Thermia device information."""
        heat_pump = self.coordinator.data.heat_pumps[self.idx]
        return {
            "identifiers": {(DOMAIN, heat_pump.id)},
            "name": heat_pump.name,
            "manufacturer": "Thermia",
            "model": heat_pump.model,
            "model_id": heat_pump.model_id,
        }

    @property
    def native_value(self) -> float | None:
        """Return the current register value."""
        # The API lookup performs synchronous network I/O. Keep the entity
        # value cached so Home Assistant never calls it from the event loop.
        return self._attr_native_value

    async def async_set_native_value(self, value: float) -> None:
        """Write a new register value to the heat pump."""
        heat_pump = self.coordinator.data.heat_pumps[self.idx]
        await self.hass.async_add_executor_job(
            lambda: heat_pump.set_register_data_by_register_group_and_name(
                REGISTER_GROUP, self.register_name, int(value)
            )
        )
        self._attr_native_value = float(value)
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()
