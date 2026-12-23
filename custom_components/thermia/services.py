"""Thermia services setup class."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.service import async_extract_entity_ids

from .const import DEBUG_ACTION_NAME, DEFAULT_DEBUG_FILENAME, DOMAIN
from .coordinator import ThermiaDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)


class ThermiaServicesSetup:
    """Set up Thermia services."""

    def __init__(self, hass: HomeAssistant, coordinator: ThermiaDataUpdateCoordinator):
        self.hass = hass
        self.coordinator = coordinator
        self.setup_services()

    def setup_services(self) -> None:
        """Register Thermia services."""
        self.hass.services.async_register(
            DOMAIN, DEBUG_ACTION_NAME, self.async_handle_heat_pump_debug
        )

    async def async_handle_heat_pump_debug(self, call: ServiceCall) -> None:
        """Create a debug report for the selected heat pump."""
        # Home Assistant 2026.10+ takes ServiceCall only; hass is available
        # through call.hass.
        entity_ids = await async_extract_entity_ids(call)
        water_heater_ids = [
            entity_id
            for entity_id in entity_ids
            if entity_id.startswith("water_heater.")
        ]

        if len(water_heater_ids) != 1:
            raise ServiceValidationError(
                "Exactly one Thermia water heater entity must be provided"
            )

        entity_id = water_heater_ids[0]
        entity_registry = er.async_get(self.hass)
        device_registry = dr.async_get(self.hass)

        entity_entry = entity_registry.async_get(entity_id)
        if entity_entry is None or entity_entry.device_id is None:
            raise ServiceValidationError(
                f"Cannot find a registered device for entity {entity_id}"
            )

        device = device_registry.async_get(entity_entry.device_id)
        if device is None:
            raise ServiceValidationError(
                f"Cannot find a registered device for entity {entity_id}"
            )

        device_identifiers = list(device.identifiers or ())
        if (
            len(device_identifiers) != 1
            or len(device_identifiers[0]) != 2
            or device_identifiers[0][0] != DOMAIN
        ):
            raise ServiceValidationError(
                f"Invalid Thermia device identifiers for entity {entity_id}"
            )

        heat_pump_id = device_identifiers[0][1]
        heat_pump = next(
            (
                pump
                for pump in self.coordinator.data.heat_pumps
                if pump.id == heat_pump_id
            ),
            None,
        )
        if heat_pump is None:
            raise ServiceValidationError(
                f"Cannot find Thermia heat pump with identifier {heat_pump_id}"
            )

        try:
            debug_data = await self.hass.async_add_executor_job(heat_pump.debug)
            if not isinstance(debug_data, str):
                raise TypeError(
                    "ThermiaOnlineAPI heat_pump.debug() did not return text data"
                )

            # Add the status properties separately from the library's debug
            # output. getattr keeps this compatible with API versions/models
            # that do not expose every property.
            status_properties = (
                "running_operational_statuses",
                "available_operational_statuses",
                "running_power_statuses",
                "available_power_statuses",
            )
            status_lines = [
                "",
                "",
                "ThermiaOnlineAPI status property diagnostics",
                f"Heat pump model: {getattr(heat_pump, 'model', 'unknown')}",
                f"Heat pump model ID: {getattr(heat_pump, 'model_id', 'unknown')}",
            ]
            for property_name in status_properties:
                try:
                    property_value = getattr(heat_pump, property_name, "<not exposed>")
                except Exception as err:
                    property_value = f"<read error: {type(err).__name__}: {err}>"
                status_lines.append(f"{property_name}: {property_value!r}")
            debug_data += "\n".join(status_lines) + "\n"

            # The Thermia API exposes a separate historical-data register
            # catalog. Include its names in the debug report so supported
            # history channels (including possible energy data) can be
            # identified without dumping historical values or credentials.
            try:
                historical_registers = await self.hass.async_add_executor_job(
                    lambda: getattr(heat_pump, "historical_data_registers", [])
                )
                debug_data += "\nHistorical data registers:\n"
                debug_data += "\n".join(
                    f"- {register}" for register in historical_registers
                )
                debug_data += "\n"
            except Exception as err:
                debug_data += (
                    "\nHistorical data registers: "
                    f"<read error: {type(err).__name__}: {err}>\n"
                )
            debug_path = self.hass.config.path(DEFAULT_DEBUG_FILENAME)

            def write_debug_file() -> None:
                Path(debug_path).write_text(debug_data, encoding="utf-8")

            await self.hass.async_add_executor_job(write_debug_file)
        except Exception:
            _LOGGER.exception("Failed to create Thermia debug report")
            raise

        _LOGGER.info("Thermia debug report created at %s", debug_path)
