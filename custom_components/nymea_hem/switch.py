"""Switch platform for writable boolean nymea states."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity

from .entity import NymeaWritableStateEntity, state_types, writable_state_map


async def async_setup_entry(hass, config_entry, async_add_entities) -> None:
    coordinator = config_entry.runtime_data
    entities = []
    for thing in coordinator.data or []:
        types = state_types(thing)
        for state_id, (action, param) in writable_state_map(thing).items():
            state_type = types[state_id]
            if state_type.get("type") == "Bool" and not (
                state_type.get("possibleValues") or param.get("allowedValues")
            ):
                entities.append(
                    NymeaStateSwitch(coordinator, thing, state_type, action, param)
                )
    async_add_entities(entities)


class NymeaStateSwitch(NymeaWritableStateEntity, SwitchEntity):
    """A writable nymea boolean state."""

    @property
    def is_on(self) -> bool | None:
        value = self._value()
        return bool(value) if value is not None else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._write(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._write(False)
