"""Constants for the Nymea HEM integration."""

from homeassistant.const import (
    PERCENTAGE,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)

DOMAIN = "nymea_hem"

CONF_SSL = "ssl"
CONF_POLL_INTERVAL = "poll_interval"

DEFAULT_PORT = 2222
DEFAULT_SSL = True
DEFAULT_POLL_INTERVAL = 60
MIN_POLL_INTERVAL = 5
MAX_POLL_INTERVAL = 3600

UNIT_MAP: dict[str, str | None] = {
    "UnitAmpere": UnitOfElectricCurrent.AMPERE,
    "UnitDegreeCelsius": UnitOfTemperature.CELSIUS,
    "UnitEuroCentPerKiloWattHour": "ct/kWh",
    "UnitHertz": UnitOfFrequency.HERTZ,
    "UnitHours": UnitOfTime.HOURS,
    "UnitKiloWattHour": UnitOfEnergy.KILO_WATT_HOUR,
    "UnitLux": "lx",
    "UnitMinutes": UnitOfTime.MINUTES,
    "UnitNone": None,
    "UnitOhm": "Ω",
    "UnitPartsPerMillion": "ppm",
    "UnitPercentage": PERCENTAGE,
    "UnitSeconds": UnitOfTime.SECONDS,
    "UnitUnixTime": None,
    "UnitVolt": UnitOfElectricPotential.VOLT,
    "UnitVoltAmpereReactive": "var",
    "UnitWatt": UnitOfPower.WATT,
}
