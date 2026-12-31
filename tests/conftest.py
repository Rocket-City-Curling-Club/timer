import os
from dataclasses import dataclass

import pytest

from timer.state import State


@dataclass
class FakeClock:
    now: float = 10_000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def state(tmp_path, clock):
    return State(tmp_path / "timer.sqlite3", clock=clock)


@pytest.fixture
def timer_env(monkeypatch):
    """Isolate application tests from real deployment settings."""
    for name in tuple(os.environ):
        if name.startswith("RCCC_TIMER_"):
            monkeypatch.delenv(name)
    return monkeypatch
