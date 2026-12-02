"""The FitIndex BLE Scale integration.

The scale is non-connectable: it broadcasts its weight and nothing else, so the
integration never opens a GATT connection. It listens to advertisements through
Home Assistant's Bluetooth stack, which means every adapter and ESPHome
Bluetooth proxy Home Assistant knows about can feed it.
"""

from __future__ import annotations

import logging

from homeassistant.components.bluetooth import BluetoothScanningMode
from homeassistant.components.bluetooth.passive_update_processor import (
    PassiveBluetoothProcessorCoordinator,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .device import FitindexData, FitindexUpdate

PLATFORMS: list[Platform] = [Platform.SENSOR]

_LOGGER = logging.getLogger(__name__)

type FitindexConfigEntry = ConfigEntry[
    PassiveBluetoothProcessorCoordinator[FitindexUpdate]
]


async def async_setup_entry(hass: HomeAssistant, entry: FitindexConfigEntry) -> bool:
    """Set up FitIndex BLE Scale from a config entry."""
    address = entry.unique_id
    assert address is not None

    data = FitindexData()
    coordinator = PassiveBluetoothProcessorCoordinator(
        hass,
        _LOGGER,
        address=address,
        # The scale advertises unprompted while someone is standing on it, so
        # passive listening is enough and costs nothing extra.
        mode=BluetoothScanningMode.PASSIVE,
        update_method=data.update,
    )

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Only start after the platforms have had a chance to subscribe.
    entry.async_on_unload(coordinator.async_start())
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FitindexConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
