# FitIndex BLE Scale

Home Assistant integration for FitIndex Bluetooth bathroom scales that broadcast
their weight, with no cloud account and no vendor app.

Developed and tested against a **FitIndex FT-26R-W**.

## What it does

The scale is a *broadcast-only* device: it cannot be connected to over BLE, and
simply shouts its weight while somebody is standing on it. This integration
listens for that broadcast through Home Assistant's own Bluetooth stack, so it
works through **any** adapter or ESPHome Bluetooth proxy Home Assistant already
has — nothing to flash, no MQTT broker, no extra container.

| Entity | |
|---|---|
| **Weight** | The last completed weigh-in. Survives Home Assistant restarts. |
| **Signal strength** | RSSI of the last advertisement. Diagnostic, disabled by default. |

## Limitations

**Weight only.** The FT-26R has no bioimpedance electrodes, so there is no body
fat, water, muscle or bone measurement to read — the advertisement simply does
not contain one. BMI, if you want it, is computed by Home Assistant from your
own height, not measured by the scale.

**No battery level.** The scale does not broadcast one, and since it is
non-connectable there is no GATT Battery Service to read either. The low-battery
indicator on the scale's own display is the only signal.

**One measurement per weigh-in.** Intermediate readings while you are still
settling are deliberately ignored; only the final, stable value is published.

<!-- ha-marketplace:exclude-start -->
## Installation

### HACS

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=lanrat&repository=ha-fitindex-ble&category=integration)

1. Click the badge above, or search HACS for **FitIndex BLE Scale**
2. Install it, then restart Home Assistant

If it is not listed yet, add `https://github.com/lanrat/ha-fitindex-ble` under
HACS → ⋮ → **Custom repositories** as an **Integration** first.

### Manual

Copy `custom_components/fitindex_ble/` into your Home Assistant `config/custom_components/`
directory and restart.

<!-- ha-marketplace:exclude-end -->
## Setup

Step on the scale so it starts broadcasting. Home Assistant should discover it
within a few seconds — **Settings → Devices & Services** will show a *FitIndex
Scale* ready to configure. If it does not appear, add it manually with
**+ Add Integration → FitIndex BLE Scale** while the scale is awake.

The sensors are created as soon as the scale is added. Weight reads
*unavailable* until the first completed weigh-in.

### Enabling signal strength

The RSSI sensor is disabled by default. To turn it on, open the device page,
select the disabled *Signal strength* entity and enable it. It is useful for
working out which adapter or proxy is hearing the scale, and how well.

## Troubleshooting

**The scale is never discovered.** It only advertises while it is awake, which
means while somebody is standing on it. Step on it and try again — and check
that a Bluetooth adapter or proxy is actually in range; these scales are
low-powered and a weak signal is a common cause.

**The weight never updates.** Enable debug logging and step on the scale:

```yaml
logger:
  logs:
    custom_components.fitindex_ble: debug
```

Each advertisement is logged. `weight=None` means the reading had not settled
yet, which is normal while you are stepping on. If you only ever see `None`,
your scale may flag a settled measurement differently — please open an issue
with the logged payloads.

## Protocol

The scale advertises a 24-byte manufacturer payload under company ID `0xFFFF`
(the Bluetooth SIG reserved value, which many unrelated devices also use — hence
the extra checks below).

```
[0:2]   AA BB      magic header
[2:8]   MAC        the scale's own address, big-endian
[8]     counter    free-running; not measurement data
[12:15] FF FF FF   constant (the impedance slot on bioimpedance siblings)
[15]    status     bit 0 set = settled. Runs 0x14 while the weight moves,
                   latches to 0x15 once the display settles
[17:19] weight     little-endian uint16, 0.01 kg per count
```

A device is only claimed when the company ID, the `AA BB` magic **and** the MAC
echo in bytes 2–7 all match, so unrelated `0xFFFF` devices are not mistaken for
scales. The idle advertisement also sets the settled bit but carries a zero
weight, so it is rejected by a plausibility check.

Note that some scales in this family (the QN/Renpho lineage) instead signal a
settled measurement with bit 5 (`0x20`). Both encodings are accepted.

Bytes 19–23 were constant across every capture and remain undecoded.

## Credits

Protocol decoded from advertisements captured from a physical FT-26R-W.

## License

[MIT](LICENSE)

---

FitIndex is a trademark of its respective owner. This project is not affiliated
with, endorsed by, or supported by FitIndex; the logo is included only to
identify which devices the integration works with.
