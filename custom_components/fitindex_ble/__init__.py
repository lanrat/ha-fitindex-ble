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

from .const import DOMAIN
from .device import FitindexData

PLATFORMS: list[Platform] = [Platform.SENSOR]

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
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

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Only start after the platforms have had a chance to subscribe.
    entry.async_on_unload(coordinator.async_start())
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
