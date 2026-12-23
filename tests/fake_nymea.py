"""A small nymea JSON-RPC server for the tests."""

import asyncio
import json


def _state_type(ident, name, value_type, unit="UnitNone"):
    return {
        "id": ident,
        "name": name,
        "displayName": name,
        "type": value_type,
        "unit": unit,
    }


THING_CLASSES = {
    "meter": {
        "id": "meter",
        "displayName": "Smart meter",
        "stateTypes": [
            _state_type("m-power", "Current power", "Double", "UnitWatt"),
            _state_type("m-volt", "Voltage phase A", "Double", "UnitVolt"),
            _state_type(
                "m-total", "Total energy consumed", "Double", "UnitKiloWattHour"
            ),
            _state_type("m-connected", "Connected", "Bool"),
        ],
        "actionTypes": [],
    },
    "epex": {
        "id": "epex",
        "displayName": "EPEX",
        "stateTypes": [
            _state_type(
                "e-price",
                "Current market price",
                "Double",
                "UnitEuroCentPerKiloWattHour",
            ),
            _state_type("e-count", "Valid slots", "Uint"),
        ],
        "actionTypes": [],
    },
    "box": {
        "id": "box",
        "displayName": "Wallbox",
        "stateTypes": [
            _state_type("b-power", "Charging enabled", "Bool"),
            _state_type("b-limit", "Charging limit", "Uint", "UnitAmpere"),
            _state_type("b-capacity", "Battery capacity", "Double", "UnitKiloWattHour"),
        ],
        "actionTypes": [
            {
                "id": "b-power",
                "name": "power",
                "paramTypes": [{"id": "p1", "type": "Bool"}],
            },
            {
                "id": "b-limit",
                "name": "limit",
                "paramTypes": [{"id": "p2", "type": "Uint"}],
            },
            {
                "id": "b-restart",
                "name": "Restart",
                "displayName": "Restart",
                "paramTypes": [],
            },
        ],
    },
}


def _thing(ident, class_id, name, interfaces, values):
    return {
        "id": ident,
        "thingClassId": class_id,
        "name": name,
        "interfaces": interfaces,
        "states": [{"stateTypeId": k, "value": v} for k, v in values.items()],
    }


class FakeNymea:
    """Serve things and record logins."""

    def __init__(self) -> None:
        self.password = "secret"
        self.logins = 0
        self.tokens: set[str] = set()
        self.writers: list[asyncio.StreamWriter] = []
        self.silent = False
        self.tasks: set[asyncio.Task] = set()
        self.things = [
            _thing(
                "t-meter",
                "meter",
                "Zähler",
                ["smartmeter"],
                {
                    "m-power": 512.5,
                    "m-volt": 231.0,
                    "m-total": 1234.5,
                    "m-connected": True,
                },
            ),
            _thing(
                "t-epex",
                "epex",
                "EPEX data source",
                [],
                {"e-price": 8.7, "e-count": 24},
            ),
            _thing(
                "t-box",
                "box",
                "Wallbox",
                [],
                {"b-power": False, "b-limit": 16, "b-capacity": 10.0},
            ),
        ]
        self.server = None
        self.port = 0

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._serve, "127.0.0.1", self.port)
        self.port = self.server.sockets[0].getsockname()[1]

    def drop_connections(self) -> None:
        for writer in self.writers:
            writer.close()
        self.writers.clear()

    async def stop(self) -> None:
        self.drop_connections()
        self.server.close()
        if self.tasks:
            await asyncio.wait(self.tasks)
        self.tasks.clear()
        await self.server.wait_closed()

    async def _serve(self, reader, writer) -> None:
        self.writers.append(writer)
        self.tasks.add(asyncio.current_task())
        while line := await reader.readline():
            request = json.loads(line)
            if self.silent:
                continue
            reply = {
                "id": request["id"],
                "status": "success",
                "params": self._handle(request),
            }
            if reply["params"] is None:
                reply = {
                    "id": request["id"],
                    "status": "unauthorized",
                    "error": "Forbidden",
                }
            data = (json.dumps(reply, ensure_ascii=False) + "\n").encode()
            # Split inside a multi-byte character, as TCP may do.
            cut = data.find("ä".encode()) + 1
            for part in (data[:cut], data[cut:]) if cut else (data,):
                writer.write(part)
                await writer.drain()
                await asyncio.sleep(0.01)

    def _handle(self, request):
        method, params = request["method"], request.get("params", {})
        if method == "JSONRPC.Hello":
            return {
                "uuid": "server-1",
                "name": "Leaflet",
                "server": "nymea",
                "version": "1.11",
            }
        if method == "JSONRPC.Authenticate":
            self.logins += 1
            if params["password"] != self.password:
                return {"success": False}
            token = f"token-{self.logins}"
            self.tokens.add(token)
            return {"success": True, "token": token}
        if request.get("token") not in self.tokens:
            return None
        if method == "Integrations.GetThings":
            return {"things": self.things}
        if method == "Integrations.GetThingClasses":
            return {"thingClasses": [THING_CLASSES[params["thingClassIds"][0]]]}
        if method == "Integrations.ExecuteAction":
            for thing in self.things:
                for state in thing["states"]:
                    if (
                        thing["id"] == params["thingId"]
                        and state["stateTypeId"] == params["actionTypeId"]
                    ):
                        state["value"] = params["params"][0]["value"]
            return {"thingError": "ThingErrorNoError"}
        raise AssertionError(method)
