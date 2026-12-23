"""Sensor platform for Nymea HEM."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfEnergy
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, UNIT_MAP
from .entity import NymeaEntity, state_types, writable_state_map

_LOGGER = logging.getLogger(__name__)

# The unit alone decides the device class: Home Assistant rejects a device class
# whose unit does not fit.
UNIT_DEVICE_CLASSES = {
    "°C": SensorDeviceClass.TEMPERATURE,
    "W": SensorDeviceClass.POWER,
    "V": SensorDeviceClass.VOLTAGE,
    "A": SensorDeviceClass.CURRENT,
    "Hz": SensorDeviceClass.FREQUENCY,
    "lx": SensorDeviceClass.ILLUMINANCE,
}
ENERGY_TOTAL_KEYWORDS = (
    "energy",
    "meter",
    "consumption",
    "production",
    "import",
    "export",
    "total",
)
METER_INTERFACES = {"energymeter", "smartmeter"}
DATETIME_KEYWORDS = ("time", "date")


def convert_value(value: Any, value_type: str) -> Any:
    """Convert value based on Nymea type."""
    type_converters = {
        "Bool": lambda x: bool(x),
        "Double": lambda x: float(x),
        "Int": lambda x: int(x),
        "Uint": lambda x: abs(int(x)),
        "String": lambda x: str(x),
        "Object": lambda x: x,
        "Color": lambda x: x,
    }

    converter = type_converters.get(value_type, lambda x: x)

    try:
        return converter(value)
    except (ValueError, TypeError):
        _LOGGER.warning("Could not convert %s to %s", value, value_type)
        return value


def is_numeric_value_type(value_type: str) -> bool:
    """Return True if the Nymea type is numeric."""
    return value_type in {"Double", "Int", "Uint"}


def classify(
    thing: dict[str, Any], state_type: dict[str, Any]
) -> tuple[SensorDeviceClass | None, SensorStateClass | None]:
    """Return device class and state class of a nymea state.

    Every number gets a state class, so it is recorded in the statistics and
    drawn as a line.
    """
    if not is_numeric_value_type(state_type.get("type", "String")):
        return None, None
    nymea_unit = state_type.get("unit")
    if nymea_unit == "UnitUnixTime":
        return None, None
    unit = UNIT_MAP.get(nymea_unit, nymea_unit)
    name = f"{state_type.get('name', '')} {state_type.get('displayName', '')}".lower()

    if unit == UnitOfEnergy.KILO_WATT_HOUR:
        if "capacity" in name:
            return SensorDeviceClass.ENERGY_STORAGE, SensorStateClass.MEASUREMENT
        interfaces = {str(i).lower() for i in thing.get("interfaces", [])}
        if interfaces & METER_INTERFACES or any(
            keyword in name for keyword in ENERGY_TOTAL_KEYWORDS
        ):
            return SensorDeviceClass.ENERGY, SensorStateClass.TOTAL_INCREASING
        return None, SensorStateClass.MEASUREMENT

    if not unit and any(keyword in name for keyword in DATETIME_KEYWORDS):
        return None, None
    return UNIT_DEVICE_CLASSES.get(unit), SensorStateClass.MEASUREMENT


async def async_setup_entry(hass, config_entry, async_add_entities) -> None:
    """Set up sensors for the Nymea integration."""
    coordinator = config_entry.runtime_data
    sensors: list[SensorEntity] = [NymeaServerInfoSensor(coordinator)]
    for thing in coordinator.data or []:
        if not thing.get("id"):
            continue
        types = state_types(thing)
        writable = writable_state_map(thing)
        for state in thing.get("states", []):
            state_type = types.get(state.get("stateTypeId"))
            if state_type and state_type["id"] not in writable:
                sensors.append(NymeaStateSensor(coordinator, thing, state_type))
    async_add_entities(sensors)


class NymeaStateSensor(NymeaEntity, SensorEntity):
    """A read-only nymea state."""

    _unrecorded_attributes = frozenset({"value_payload"})
    _max_state_len = 255

    def __init__(
        self, coordinator, thing: dict[str, Any], state_type: dict[str, Any]
    ) -> None:
        super().__init__(coordinator, thing)
        self._state_type = state_type
        self._value_type = state_type.get("type", "String")
        self._attr_name = (
            state_type.get("displayName") or state_type.get("name") or "Unknown"
        )
        self._attr_unique_id = f"{thing['id']}_{state_type['id']}"
        nymea_unit = state_type.get("unit")
        self._attr_native_unit_of_measurement = UNIT_MAP.get(nymea_unit, nymea_unit)
        self._attr_device_class, self._attr_state_class = classify(thing, state_type)
        if self._value_type == "Double":
            self._attr_suggested_display_precision = 2

    def _get_state_value(self) -> tuple[StateType, Any, bool]:
        """Return the safe state, raw value and whether it fits in the state."""
        state = self._state(self._state_type["id"])
        raw_value = state.get("value") if state else None
        value = (
            None if raw_value is None else convert_value(raw_value, self._value_type)
        )
        value_in_state = not isinstance(value, (dict, list, tuple, set)) and not (
            isinstance(value, str) and len(value) > self._max_state_len
        )
        return (value if value_in_state else None), raw_value, value_in_state

    @property
    def native_value(self) -> StateType:
        """Return the current value in a HA-safe shape."""
        return self._get_state_value()[0]

    @property
    def available(self) -> bool:
        """Unavailable while the server cannot be reached."""
        return super().available and self._state(self._state_type["id"]) is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional attributes."""
        thing = self._live_thing()
        _, raw_value, value_in_state = self._get_state_value()
        attributes: dict[str, Any] = {
            "state_type_id": self._state_type["id"],
            "state_name": self._state_type.get("name"),
            "state_value_type": self._value_type,
            "thing_id": self._thing.get("id"),
            "thing_name": thing.get("name"),
            "thing_class_id": thing.get("thingClassId"),
            "thing_class_name": thing.get("thingClassName"),
            "interfaces": thing.get("interfaces", []),
            "nymea_unit": self._state_type.get("unit"),
            "value_type": self._value_type,
            "value_in_state": value_in_state,
        }
        if not value_in_state:
            attributes["value_payload"] = raw_value
            if isinstance(raw_value, str):
                attributes["value_length"] = len(raw_value)
        return attributes


class NymeaServerInfoSensor(CoordinatorEntity, SensorEntity):
    """Sensor to expose Nymea server information."""

    _attr_has_entity_name = True
    _attr_name = "Server Info"
    _attr_icon = "mdi:server"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        identifier = coordinator.server_identifier
        self._attr_unique_id = f"{identifier}_server_info"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, identifier)})

    @property
    def native_value(self) -> str | None:
        """Return server version as sensor state."""
        return self.coordinator.client.server_info.get("version")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return server attributes."""
        info = self.coordinator.client.server_info
        return {
            "uuid": info.get("uuid"),
            "protocol_version": info.get("protocol_version"),
            "server_name": info.get("name"),
            "language": info.get("language"),
            "locale": info.get("locale"),
            "experiences": [
                exp.get("name")
                for exp in info.get("experiences") or []
                if isinstance(exp, dict)
            ],
            "authentication_required": info.get("authentication_required"),
            "initial_setup_required": info.get("initial_setup_required"),
        }
