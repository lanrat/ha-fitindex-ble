"""Parser for the FITINDEX/QN "AABB" broadcast advertisement.

Pure functions over the advertisement bytes; no Home Assistant imports, so this
can be unit tested on its own.

The FT-26R is a weight-only scale: it has no BIA electrodes, so the payload
carries no impedance and no body composition. It is also non-connectable
(ADV_NONCONN_IND), so the advertisement is the only source of data.

Payload layout (24 bytes, as handed over by bleak with the company id stripped),
decoded from a physical FT-26R-W:

    [0:2]   AA BB      magic header
    [2:8]   MAC        the scale's own address, big-endian
    [8]     counter    free-running, not measurement data
    [12:15] FF FF FF   constant (impedance slot on BIA siblings; unused here)
    [15]    status     bit 0 = settled. Runs 0x14 while the weight is moving
                       and latches to 0x15 once the display settles. Note this
                       model never sets bit 5 (0x20), which other QN/Renpho
                       scales use for the same purpose -- both are accepted.
    [17:19] weight     little-endian uint16, 0.01 kg per count

Bytes [19:24] were constant across every capture and are left undecoded.
"""

from __future__ import annotations

from typing import Final

MAGIC: Final = b"\xaa\xbb"
_MIN_LENGTH: Final = 19

_STATUS_IDX: Final = 15
# Two encodings seen in the wild for "measurement settled".
_FLAG_STABLE_BIT: Final = 0x20  # ES-CS20M variant
_FLAG_STABLE_BIT_ALT: Final = 0x01  # FITINDEX FT-26R / FT-30D

_WEIGHT_IDX: Final = 17

# The scale reports 3-180 kg; anything outside a sane band is a malformed or
# idle frame. The idle advertisement sets the stable bit but carries zero
# weight, so this range check is what keeps it from publishing a bogus reading.
_WEIGHT_MIN_KG: Final = 1.0
_WEIGHT_MAX_KG: Final = 250.0


def _mac_to_bytes(address: str) -> bytes | None:
    """Convert "AA:BB:CC:DD:EE:FF" to bytes, or None if it isn't a MAC.

    On some platforms the address is a CoreBluetooth UUID rather than a MAC, in
    which case the echo cannot be checked.
    """
    octets = address.split(":")
    if len(octets) != 6:
        return None
    try:
        return bytes(int(octet, 16) for octet in octets)
    except ValueError:
        return None


def is_fitindex_payload(payload: bytes, address: str) -> bool:
    """Whether this manufacturer payload really comes from a FITINDEX scale.

    Company id 0xFFFF is the Bluetooth SIG reserved value and is used by plenty
    of unrelated devices, so identification rests on two further checks: the
    AABB magic, and the scale echoing its own address inside the payload.
    """
    if len(payload) < _MIN_LENGTH:
        return False
    if not payload.startswith(MAGIC):
        return False

    expected = _mac_to_bytes(address)
    if expected is None:
        # Can't verify the echo on this platform; magic alone has to do.
        return True
    return payload[2:8] == expected


def is_stable(payload: bytes) -> bool:
    """Whether the payload reports a settled measurement."""
    if len(payload) <= _STATUS_IDX:
        return False
    status = payload[_STATUS_IDX]
    return bool(status & (_FLAG_STABLE_BIT | _FLAG_STABLE_BIT_ALT))


def parse_weight_kg(payload: bytes) -> float | None:
    """Return the weight in kg, or None if the payload carries no usable one."""
    if len(payload) < _MIN_LENGTH:
        return None
    raw = int.from_bytes(payload[_WEIGHT_IDX : _WEIGHT_IDX + 2], "little")
    weight = raw / 100.0
    if not _WEIGHT_MIN_KG <= weight <= _WEIGHT_MAX_KG:
        return None
    return round(weight, 2)


def parse_settled_weight_kg(payload: bytes, address: str) -> float | None:
    """Return the weight in kg only for a valid, settled measurement.

    None means "nothing to publish": a foreign device, a frame while the user is
    still stepping on, or the idle advertisement.
    """
    if not is_fitindex_payload(payload, address):
        return None
    if not is_stable(payload):
        return None
    return parse_weight_kg(payload)
