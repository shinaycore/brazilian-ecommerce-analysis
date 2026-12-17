import pytest

from tests.helpers import DashClient, get_client


@pytest.fixture(scope="session")
def dash_client() -> DashClient:
    return get_client()
