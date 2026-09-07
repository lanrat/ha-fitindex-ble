"""Advertisement handling for the FitIndex BLE Scale.

Home Assistant splits this into two stages:

* the *coordinator* calls :meth:`FitindexData.update` for each advertisement and
  gets back a small state object;
* the *processor* turns that state object into entity data.

Keeping the scale's own state here (rather than in the processor callback) is
what lets the sensor hold the last completed weighing while the scale is asleep.
"""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.bluetooth import BluetoothServiceInfoBleak

from .const import COMPANY_ID
from .protocol import parse_settled_weight_kg


@dataclass(frozen=True)
class FitindexUpdate:
    """State after an advertisement.

    ``weight_kg`` is None until a settled measurement has been seen; once one
    has, it keeps the most recent value. ``rssi`` tracks every advertisement,
    settled or not, since its whole purpose is diagnosing reception.
    """

    name: str | None = None
    weight_kg: float | None = None
    rssi: int | None = None


class FitindexData:
    """Tracks the most recent settled weight for one scale."""

    def __init__(self) -> None:
        """Initialise with no measurement yet."""
        self._weight_kg: float | None = None
        self._name: str | None = None

    def update(self, service_info: BluetoothServiceInfoBleak) -> FitindexUpdate:
        """Handle one advertisement and return the resulting state.

        Frames that are not a finished weighing (the scale is still settling, or
        it is idling) leave the stored weight untouched, so the sensor keeps
        showing the last real measurement instead of dropping out.
        """
        self._name = service_info.name or self._name

        payload = service_info.manufacturer_data.get(COMPANY_ID)
        if payload is not None:
            weight = parse_settled_weight_kg(bytes(payload), service_info.address)
            if weight is not None:
                self._weight_kg = weight

        return FitindexUpdate(
            name=self._name,
            weight_kg=self._weight_kg,
            rssi=service_info.rssi,
        )
