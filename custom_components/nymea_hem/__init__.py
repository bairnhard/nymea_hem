"""The Nymea HEM integration."""

from __future__ import annotations

from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import CONF_SSL, DEFAULT_PORT, DEFAULT_SSL, DOMAIN
from .coordinator import NymeaConfigEntry, NymeaCoordinator
from .entity import thing_device_info
from .nymea_client import NymeaClient

PLATFORMS = [
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TEXT,
]


async def async_setup_entry(hass: HomeAssistant, entry: NymeaConfigEntry) -> bool:
    """Set up Nymea HEM from a config entry."""
    client = NymeaClient(
        host=entry.data[CONF_HOST],
        port=entry.data.get(CONF_PORT, DEFAULT_PORT),
        username=entry.data[CONF_USERNAME],
        password=entry.data[CONF_PASSWORD],
        ssl_enabled=entry.data.get(CONF_SSL, DEFAULT_SSL),
    )
    coordinator = NymeaCoordinator(hass, entry, client)
    try:
        # Raises ConfigEntryNotReady (retried later) or ConfigEntryAuthFailed.
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await client.close_connection()
        raise

    entry.runtime_data = coordinator
    _register_devices(hass, entry, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _register_devices(
    hass: HomeAssistant, entry: NymeaConfigEntry, coordinator: NymeaCoordinator
) -> None:
    """Create the server device and hang every thing below it."""
    registry = dr.async_get(hass)
    info = coordinator.client.server_info
    server = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, coordinator.server_identifier)},
        name=info.get("name") or "Nymea Server",
        manufacturer="Nymea",
        model=info.get("server") or "Unknown Model",
        sw_version=info.get("version"),
    )
    for thing in coordinator.data:
        details = thing.get("thingClassDetails", {})
        if not thing.get("id") or not (
            details.get("stateTypes") or details.get("actionTypes")
        ):
            continue
        device = registry.async_get_or_create(
            config_entry_id=entry.entry_id, **thing_device_info(thing)
        )
        if device.id != server.id:
            # Set via the registry: `via_device` is deprecated and its
            # replacement does not exist in older Home Assistant versions.
            registry.async_update_device(device.id, via_device_id=server.id)


async def async_unload_entry(hass: HomeAssistant, entry: NymeaConfigEntry) -> bool:
    """Unload a config entry."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.client.close_connection()
    return unloaded
