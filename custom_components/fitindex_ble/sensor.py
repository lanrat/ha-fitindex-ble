"""Sensors for the FITINDEX BLE Scale."""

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


def sensor_update_to_bluetooth_data_update(
    update: FitindexUpdate,
) -> PassiveBluetoothDataUpdate[float | int | None]:
    """Convert scale state into entity data."""
    _LOGGER.debug(
        "FITINDEX update: weight=%s kg rssi=%s", update.weight_kg, update.rssi
    )
    return PassiveBluetoothDataUpdate(
        # Maps to DeviceInfo, not a bare name: the base entity merges this with
        # the identifiers it builds, so a string here fails the merge.
        devices={
            None: DeviceInfo(
                manufacturer="FITINDEX",
                model="FT-26R",
                name=update.name,
            )
        },
        entity_descriptions=DESCRIPTIONS,
        entity_data={
            _WEIGHT_KEY: update.weight_kg,
            _RSSI_KEY: update.rssi,
        },
        entity_names={_WEIGHT_KEY: "Weight", _RSSI_KEY: "Signal strength"},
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
    entry.async_on_unload(
        processor.async_add_entities_listener(FitindexSensor, async_add_entities)
    )
    entry.async_on_unload(coordinator.async_register_processor(processor))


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
