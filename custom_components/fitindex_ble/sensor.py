"""Sensors for the FitIndex BLE Scale."""

from __future__ import annotations

import logging

from homeassistant.components.bluetooth.passive_update_processor import (
    PassiveBluetoothDataProcessor,
    PassiveBluetoothDataUpdate,
    PassiveBluetoothEntityKey,
    PassiveBluetoothProcessorCoordinator,
    PassiveBluetoothProcessorEntity,
)
from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfMass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .device import FitindexUpdate

_LOGGER = logging.getLogger(__name__)

_WEIGHT_KEY = PassiveBluetoothEntityKey(key="weight", device_id=None)
_RSSI_KEY = PassiveBluetoothEntityKey(key="rssi", device_id=None)

WEIGHT_DESCRIPTION = SensorEntityDescription(
    key="weight",
    translation_key="weight",
    device_class=SensorDeviceClass.WEIGHT,
    native_unit_of_measurement=UnitOfMass.KILOGRAMS,
    # MEASUREMENT rather than TOTAL: each weigh-in is a point sample, so
    # long-term statistics should average them rather than accumulate.
    state_class=SensorStateClass.MEASUREMENT,
    suggested_display_precision=2,
    icon="mdi:scale-bathroom",
)

RSSI_DESCRIPTION = SensorEntityDescription(
    key="rssi",
    translation_key="rssi",
    device_class=SensorDeviceClass.SIGNAL_STRENGTH,
    native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    state_class=SensorStateClass.MEASUREMENT,
    entity_category=EntityCategory.DIAGNOSTIC,
    # Off by default: this is for diagnosing reception (which adapter or proxy
    # is hearing the scale, and how well), not for everyday use.
    entity_registry_enabled_default=False,
)

DESCRIPTIONS = {
    _WEIGHT_KEY: WEIGHT_DESCRIPTION,
    _RSSI_KEY: RSSI_DESCRIPTION,
}

# Static: the scale reports no name, model or firmware of its own, so there is
# nothing here that has to wait for an advertisement to arrive.
DEVICE_INFO = DeviceInfo(manufacturer="FitIndex", model="FT-26R")


def sensor_update_to_bluetooth_data_update(
    update: FitindexUpdate,
) -> PassiveBluetoothDataUpdate[float | int | None]:
    """Convert scale state into entity data."""
    _LOGGER.debug(
        "FitIndex update: weight=%s kg rssi=%s", update.weight_kg, update.rssi
    )
    return PassiveBluetoothDataUpdate(
        # Maps to DeviceInfo, not a bare name: the base entity merges this with
        # the identifiers it builds, so a string here fails the merge.
        devices={None: DEVICE_INFO},
        entity_descriptions=DESCRIPTIONS,
        entity_data={
            _WEIGHT_KEY: update.weight_kg,
            _RSSI_KEY: update.rssi,
        },
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the scale's sensors."""
    coordinator: PassiveBluetoothProcessorCoordinator[FitindexUpdate] = hass.data[
        DOMAIN
    ][entry.entry_id]
    processor: PassiveBluetoothDataProcessor[float | int | None, FitindexUpdate] = (
        PassiveBluetoothDataProcessor(
            sensor_update_to_bluetooth_data_update, entry.entry_id
        )
    )

    # Register first: this is what initialises the processor's devices,
    # entity_data and entity_names attributes, which the entities below read.
    entry.async_on_unload(coordinator.async_register_processor(processor))

    # Seed the device info so the entities have it before any advertisement.
    processor.devices[None] = DEVICE_INFO

    # Create both entities up front rather than waiting for an advertisement.
    #
    # The usual passive-Bluetooth pattern (async_add_entities_listener) only
    # creates an entity when data first arrives. That is fine for a sensor that
    # broadcasts continuously, but this scale advertises only while somebody is
    # standing on it -- seconds a day. After a restart the entity would be in
    # the registry with nothing providing it, so Home Assistant marks it
    # "restored" and the UI warns that the entity is no longer provided by the
    # integration, which reads as though the device had been removed.
    #
    # Creating them here means they exist from setup, show their restored value
    # immediately, and simply update when the next weigh-in happens.
    async_add_entities(
        FitindexSensor(processor, entity_key, description)
        for entity_key, description in DESCRIPTIONS.items()
    )


class FitindexSensor(
    PassiveBluetoothProcessorEntity[
        PassiveBluetoothDataProcessor[float | int | None, FitindexUpdate]
    ],
    RestoreSensor,
):
    """A value derived from the scale's advertisements.

    Restores its previous value across a restart. Without that the sensor would
    read "unavailable" from every Home Assistant restart until the next
    weigh-in, because this scale sleeps and stops advertising when nobody is
    standing on it, so nothing arrives to repopulate the value. Core's
    eufylife_ble scale sensors restore for the same reason.
    """

    # Names come from strings.json via translation_key, which works from setup
    # time; processor.entity_names is empty until the first advertisement.
    _attr_has_entity_name = True

    _restored_value: float | int | None = None

    async def async_added_to_hass(self) -> None:
        """Pick up the value this entity had before the restart."""
        await super().async_added_to_hass()
        if (last_data := await self.async_get_last_sensor_data()) is not None:
            self._restored_value = last_data.native_value

    @property
    def native_value(self) -> float | int | None:
        """Return the latest value, falling back to the restored one."""
        value = self.processor.entity_data.get(self.entity_key)
        if value is not None:
            return value
        return self._restored_value

    @property
    def available(self) -> bool:
        """Report availability once there is a value to show.

        The scale sleeps between weigh-ins and stops advertising entirely, so
        the usual "have we heard from it recently" notion of availability would
        mark the weight unavailable most of the time and hide the last reading.
        Holding the value instead is the useful behaviour for weight, and it
        suits the RSSI sensor too: that keeps the signal strength of the most
        recent advertisement, which is exactly what you want when checking
        which adapter or proxy heard the last weigh-in.
        """
        return self.native_value is not None
