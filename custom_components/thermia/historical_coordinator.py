"""Coordinator for Thermia historical register samples."""

from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

HISTORICAL_REGISTERS = {
    "REG_OPER_DATA_OUTDOOR_TEMP_MA_SA": ("Outdoor Temperature (History)", "°C"),
    "REG_OPER_DATA_SUPPLY_MA_SA": ("Supply Line Temperature (History)", "°C"),
    "REG_DESIRED_SUPPLY_LINE_TEMP": ("Desired Supply Temperature (History)", "°C"),
    "REG_HOT_WATER_TEMPERATURE": ("Hot Water Temperature (History)", "°C"),
    "REG_OPER_TIME_COMPRESSOR": ("Compressor Runtime (History)", "h"),
    "REG_OPER_TIME_HEATING": ("Heating Runtime (History)", "h"),
    "REG_OPER_TIME_HOT_WATER": ("Hot Water Runtime (History)", "h"),
    "REG_OPER_TIME_IMM1": ("Auxiliary Heater 1 Runtime (History)", "h"),
    "REG_OPER_TIME_IMM2": ("Auxiliary Heater 2 Runtime (History)", "h"),
}


class ThermiaHistoricalCoordinator(DataUpdateCoordinator[dict]):
    """Fetch selected Thermia historical registers at a low frequency."""

    def __init__(self, hass, thermia):
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_historical",
            update_interval=timedelta(hours=6),
        )
        self.thermia = thermia

    async def _async_update_data(self):
        """Fetch the newest sample for each supported historical register."""
        end_time = dt_util.now().replace(tzinfo=None)
        start_time = end_time - timedelta(hours=6)

        def fetch():
            results = {}
            heat_pumps = self.thermia.heat_pumps
            for index, heat_pump in enumerate(heat_pumps):
                results[index] = {}
                for register_name in HISTORICAL_REGISTERS:
                    try:
                        samples = heat_pump.get_historical_data_for_register(
                            register_name, start_time, end_time
                        ) or []
                        valid = [
                            sample for sample in samples
                            if isinstance(sample, dict)
                            and isinstance(sample.get("value"), (int, float))
                        ]
                        if valid:
                            latest = max(valid, key=lambda sample: sample.get("time"))
                            results[index][register_name] = latest["value"]
                    except Exception:
                        _LOGGER.debug(
                            "Unable to fetch Thermia historical register %s",
                            register_name,
                            exc_info=True,
                        )
            return results

        try:
            return await self.hass.async_add_executor_job(fetch)
        except Exception as err:
            raise UpdateFailed(f"Unable to fetch Thermia historical data: {err}") from err
