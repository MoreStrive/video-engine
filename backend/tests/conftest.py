from __future__ import annotations

import pytest

from engine.core.db import open_db
from tests.factories import MutableClock


@pytest.fixture
def conn(tmp_path):
    connection = open_db(tmp_path / "test.sqlite3")
    yield connection
    connection.close()


@pytest.fixture
def clock():
    return MutableClock()
