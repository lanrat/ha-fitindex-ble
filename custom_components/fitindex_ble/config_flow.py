"""Config flow for the FITINDEX BLE Scale integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS

from .const import COMPANY_ID, DOMAIN
from .protocol import is_fitindex_payload


def _is_supported(discovery_info: BluetoothServiceInfoBleak) -> bool:
    """Whether this advertisement really is a FITINDEX scale."""
    payload = discovery_info.manufacturer_data.get(COMPANY_ID)
    if payload is None:
        return False
    return is_fitindex_payload(bytes(payload), discovery_info.address)


def _title(discovery_info: BluetoothServiceInfoBleak) -> str:
    """Human-readable name; the scale advertises no local name of its own."""
    if discovery_info.name and discovery_info.name != discovery_info.address:
        return discovery_info.name
    return f"FITINDEX Scale {discovery_info.address}"


class FitindexConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for FITINDEX BLE Scale."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise the flow."""
        self._discovery_info: BluetoothServiceInfoBleak | None = None
        self._discovered: dict[str, BluetoothServiceInfoBleak] = {}

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a scale found by Home Assistant's Bluetooth discovery."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()

        if not _is_supported(discovery_info):
            return self.async_abort(reason="not_supported")

        self._discovery_info = discovery_info
        self.context["title_placeholders"] = {"name": _title(discovery_info)}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm adding a discovered scale."""
        assert self._discovery_info is not None
        discovery_info = self._discovery_info

        if user_input is not None:
            return self.async_create_entry(title=_title(discovery_info), data={})

        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": _title(discovery_info)},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick a scale from the ones Home Assistant can currently see."""
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=_title(self._discovered[address]), data={}
            )

        current_addresses = self._async_current_ids()
        for discovery_info in async_discovered_service_info(self.hass, False):
            address = discovery_info.address
            if address in current_addresses or address in self._discovered:
                continue
            if _is_supported(discovery_info):
                self._discovered[address] = discovery_info

        if not self._discovered:
            return self.async_abort(reason="no_devices_found")

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): vol.In(
                        {
                            address: _title(info)
                            for address, info in self._discovered.items()
                        }
                    )
                }
            ),
        )
