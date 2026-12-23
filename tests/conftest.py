"""Fixtures with a simulated nymea server."""

import pytest

from custom_components.nymea_hem.const import DOMAIN  # noqa: F401  (load from this repo)

from .fake_nymea import FakeNymea


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Load the integration from this repository."""


@pytest.fixture
async def nymea(socket_enabled):
    """Run a fake nymea server on localhost."""
    fake = FakeNymea()
    await fake.start()
    yield fake
    await fake.stop()
