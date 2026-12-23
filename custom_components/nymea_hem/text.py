"""Text platform for writable string nymea states."""

from __future__ import annotations

from homeassistant.components.text import TextEntity

from .entity import NymeaWritableStateEntity, state_types, writable_state_map


async def async_setup_entry(hass, config_entry, async_add_entities) -> None:
    coordinator = config_entry.runtime_data
    entities = []
    for thing in coordinator.data or []:
        types = state_types(thing)
        for state_id, (action, param) in writable_state_map(thing).items():
            state_type = types[state_id]
            if state_type.get("type") == "String" and not (
                state_type.get("possibleValues") or param.get("allowedValues")
            ):
                entities.append(
                    NymeaStateText(coordinator, thing, state_type, action, param)
                )
    async_add_entities(entities)


class NymeaStateText(NymeaWritableStateEntity, TextEntity):
    """A writable string state."""

    _attr_native_min = 0
    _attr_native_max = 255

    @property
    def native_value(self) -> str | None:
        value = self._value()
        return str(value) if value is not None else None

    async def async_set_value(self, value: str) -> None:
        await self._write(value)
