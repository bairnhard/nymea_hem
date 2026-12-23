"""Setup, entities, connection handling and config flow."""

from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

DOMAIN = "nymea_hem"


def _data(nymea, **changes):
    return {
        "host": "127.0.0.1",
        "port": nymea.port,
        "username": "me@example.com",
        "password": "secret",
        "ssl": False,
        "poll_interval": 60,
        **changes,
    }


async def _setup(hass, nymea, **changes):
    entry = MockConfigEntry(domain=DOMAIN, data=_data(nymea, **changes))
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _state(hass, unique_id, platform="sensor"):
    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, unique_id)
    return hass.states.get(entity_id)


async def test_entities_and_devices(hass, nymea, caplog):
    entry = await _setup(hass, nymea)
    assert entry.state is ConfigEntryState.LOADED

    expected = {
        "t-meter_m-power": ("power", "measurement"),
        "t-meter_m-volt": ("voltage", "measurement"),
        "t-meter_m-total": ("energy", "total_increasing"),
        "t-epex_e-price": (None, "measurement"),
        "t-epex_e-count": (None, "measurement"),
        "t-box_b-capacity": ("energy_storage", "measurement"),
    }
    for unique_id, (device_class, state_class) in expected.items():
        attributes = _state(hass, unique_id).attributes
        assert attributes.get("device_class") == device_class, unique_id
        assert attributes.get("state_class") == state_class, unique_id
    assert _state(hass, "t-meter_m-power").attributes["thing_name"] == "Zähler"

    devices = dr.async_get(hass)
    by_identifier = {
        identifier: device
        for device in dr.async_entries_for_config_entry(devices, entry.entry_id)
        for _, identifier in device.identifiers
    }
    for thing in ("t-meter", "t-epex", "t-box"):
        assert by_identifier[thing].via_device_id == by_identifier["server-1"].id
    assert "via_device" not in caplog.text
    assert "which is not a valid unit" not in caplog.text

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_actions(hass, nymea):
    await _setup(hass, nymea)
    switch = _state(hass, "t-box_b-power", "switch").entity_id
    number = _state(hass, "t-box_b-limit", "number").entity_id
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": switch}, blocking=True
    )
    await hass.services.async_call(
        "number", "set_value", {"entity_id": number, "value": 10}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(switch).state == "on"
    assert hass.states.get(number).state == "10.0"


async def test_reconnect_does_not_log_in_again(hass, nymea):
    entry = await _setup(hass, nymea)
    coordinator = entry.runtime_data
    nymea.drop_connections()
    await coordinator.async_refresh()
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert nymea.logins == 1


async def test_timeout_marks_unavailable_and_recovers(hass, nymea):
    entry = await _setup(hass, nymea)
    coordinator = entry.runtime_data
    coordinator.client._read_timeout = 0.2
    nymea.silent = True
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert _state(hass, "t-meter_m-power").state == "unavailable"
    nymea.silent = False
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert _state(hass, "t-meter_m-power").state == "512.5"
    assert nymea.logins == 1


async def test_rejected_password_stops_polling(hass, nymea):
    entry = await _setup(hass, nymea)
    nymea.tokens.clear()
    nymea.password = "changed"
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert nymea.logins == 2
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]

    result = await hass.config_entries.flow.async_configure(
        flows[0]["flow_id"], {"username": "me@example.com", "password": "changed"}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.state is ConfigEntryState.LOADED


async def test_server_offline_at_start_is_retried(hass, nymea):
    await nymea.stop()
    entry = await _setup(hass, nymea)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    await nymea.start()


async def test_config_and_reconfigure(hass, nymea):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _data(nymea, password="wrong")
    )
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _data(nymea)
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.unique_id == "server-1"
    await hass.async_block_till_done()

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _data(nymea, poll_interval=30)
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["poll_interval"] == 30
