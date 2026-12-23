"""Button platform for parameterless nymea actions."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity

from .entity import NymeaEntity, writable_state_map


async def async_setup_entry(hass, config_entry, async_add_entities) -> None:
    coordinator = config_entry.runtime_data
    entities = []
    for thing in coordinator.data or []:
        writable_action_ids = {
            action["id"] for action, _ in writable_state_map(thing).values()
        }
        for action in thing.get("thingClassDetails", {}).get("actionTypes", []):
            if (
                action.get("id")
                and action["id"] not in writable_action_ids
                and not action.get("paramTypes")
            ):
                entities.append(NymeaActionButton(coordinator, thing, action))
    async_add_entities(entities)


class NymeaActionButton(NymeaEntity, ButtonEntity):
    """A parameterless nymea action."""

    def __init__(self, coordinator, thing, action) -> None:
        super().__init__(coordinator, thing)
        self._action = action
        self._attr_name = action.get("displayName") or action.get("name")
        self._attr_unique_id = f"{thing['id']}_{action['id']}_action"

    async def async_press(self) -> None:
        await self._execute(self._action["id"])
