from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from timer.engine import Config
from timer.state import Conflict, State


def mutate(state, action, **kwargs):
    return state.mutate(action, state.snapshot()["revision"], **kwargs)


def start(state, **overrides):
    return mutate(state, "start", config=Config(**overrides), preset="Test")


def test_pause_resume_adjust_stop_and_recovery(state, clock):
    start(state, countdown_min=105, elapsed_min=10, max_min=120)
    clock.advance(30)
    assert state.snapshot()["elapsed_seconds"] == 630
    assert mutate(state, "pause")["status"] == "paused"

    clock.advance(100)
    recovered = State(state.path, clock=clock)
    assert recovered.snapshot()["elapsed_seconds"] == 630
    assert recovered.snapshot()["status"] == "paused"

    assert mutate(state, "adjust", seconds=60)["elapsed_seconds"] == 570
    mutate(state, "resume")
    clock.advance(10)
    recovered = State(state.path, clock=clock).snapshot()
    assert recovered["elapsed_seconds"] == 580
    assert recovered["status"] == "running"
    assert recovered["preset"] == "Test"

    result = mutate(state, "stop")
    assert result["status"] == "idle"
    assert result["elapsed_seconds"] == 0
    assert start(state, elapsed_min=0)["elapsed_seconds"] == 0


def test_finished_hold_and_restart(state, clock):
    start(state, countdown_min=1, max_min=1, finished_hold_min=2)
    clock.advance(59)
    assert state.snapshot()["status"] == "running"
    clock.advance(1)
    assert state.snapshot()["status"] == "finished"
    clock.advance(119)
    assert state.snapshot()["status"] == "finished"
    clock.advance(1)
    assert state.snapshot()["status"] == "idle"
    assert State(state.path, clock=clock).snapshot()["status"] == "idle"
    assert start(state)["status"] == "running"


def test_zero_hold(state, clock):
    start(state, countdown_min=1, max_min=1, finished_hold_min=0)
    clock.advance(59)
    assert state.snapshot()["status"] == "running"
    clock.advance(1)
    assert state.snapshot()["status"] == "idle"


def test_indefinite_hold_and_manual_override(state, clock):
    start(state, countdown_min=1, max_min=1, finished_hold_min=None)
    clock.advance(60)
    assert state.snapshot()["status"] == "finished"
    clock.advance(3600)
    assert state.snapshot()["status"] == "finished"
    # Current manual-control behavior: another draw may replace the finished screen.
    assert start(state)["status"] == "running"


def test_adjust_to_maximum_while_paused(state, clock):
    start(state, countdown_min=1, max_min=2, finished_hold_min=1)
    clock.advance(90)
    mutate(state, "pause")
    result = mutate(state, "adjust", seconds=-60)
    assert result["status"] == "finished"
    assert result["elapsed_seconds"] == 120
    clock.advance(59)
    assert state.snapshot()["status"] == "finished"
    clock.advance(1)
    assert state.snapshot()["status"] == "idle"


def test_adjustment_cannot_make_elapsed_negative(state, clock):
    start(state, elapsed_min=0)
    clock.advance(5)
    assert mutate(state, "adjust", seconds=60)["elapsed_seconds"] == 0


def test_reject_stale_revision_and_active_start(state):
    start(state)
    with pytest.raises(Conflict):
        state.mutate("stop", 0)
    with pytest.raises(Conflict):
        start(state)
    assert state.snapshot()["revision"] == 1
    assert state.snapshot()["status"] == "running"


def test_concurrent_starts_have_one_winner(state, clock):
    # Independent State instances also exercise SQLite transaction locking.
    other = State(state.path, clock=clock)
    barrier = Barrier(2)

    def attempt(instance, preset):
        barrier.wait(timeout=5)
        try:
            instance.mutate("start", 0, config=Config(), preset=preset)
            return "started"
        except Conflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        one = pool.submit(attempt, state, "One")
        two = pool.submit(attempt, other, "Two")
        results = [one.result(timeout=10), two.result(timeout=10)]

    assert sorted(results) == ["conflict", "started"]
    assert state.snapshot()["revision"] == 1
    assert state.snapshot()["preset"] in ("One", "Two")
