"""Constants for the FITINDEX BLE integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "fitindex_ble"

# Bluetooth SIG reserved/test company id. Many unrelated vendors use it, so a
# match on this alone means nothing -- see protocol.py for the checks that
# actually identify the scale.
COMPANY_ID: Final = 0xFFFF
