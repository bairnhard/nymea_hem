"""Polling coordinator for the Nymea HEM integration."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL, DOMAIN
from .nymea_client import NymeaAuthError, NymeaClient

_LOGGER = logging.getLogger(__name__)

type NymeaConfigEntry = ConfigEntry[NymeaCoordinator]


class NymeaCoordinator(DataUpdateCoordinator[list[dict[str, Any]]]):
    """Fetch all things, with their class metadata, from the server."""

    config_entry: NymeaConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: NymeaConfigEntry, client: NymeaClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.data.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
            ),
        )
        self.client = client
        self._thing_classes: dict[str, dict[str, Any]] = {}

    @property
    def server_identifier(self) -> str:
        """Return the identifier of the server device."""
        return self.client.server_info.get("uuid") or (
            f"unknown_{self.config_entry.entry_id}"
        )

    async def _async_update_data(self) -> list[dict[str, Any]]:
        try:
            things = await self.client.get_things()
            for thing in things:
                if not (class_id := thing.get("thingClassId")):
                    continue
                if class_id not in self._thing_classes:
                    details = await self.client.get_thing_class_details(class_id)
                    if not details:
                        continue
                    self._thing_classes[class_id] = details[0]
                details = self._thing_classes[class_id]
                thing["thingClassDetails"] = details
                thing.setdefault(
                    "thingClassName",
                    details.get("displayName") or details.get("name"),
                )
        except NymeaAuthError as err:
            # Stops polling and asks for new credentials instead of retrying.
            raise ConfigEntryAuthFailed(str(err)) from err
        except Exception as err:
            raise UpdateFailed(f"Error updating Nymea data: {err}") from err
        return things
