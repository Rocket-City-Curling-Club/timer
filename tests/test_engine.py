import pytest
from pydantic import ValidationError

from timer.engine import Config, view


@pytest.mark.parametrize(
    ("elapsed", "phase", "text"),
    [
        (0, "normal", "1:45:00"),
        (5400, "normal", "0:15:00"),
        (5401, "warning", "0:14:59"),
        (6299, "warning", "0:00:01"),
        (6300, "final_end", "0:15:00"),
        (7199, "final_end", "0:00:01"),
        (7200, "finished", ""),
        (7300, "finished", ""),
    ],
)
def test_countdown_phases_and_boundaries(elapsed, phase, text):
    config = Config(countdown_min=105, max_min=120, warning_min=15)
    result = view(config, elapsed, "running")
    assert result["phase"] == phase
    assert result["clock"] == text
    assert result["elapsed_seconds"] == min(elapsed, 7200)


def test_unlimited_overtime():
    config = Config(countdown_min=105, max_min=None)
    assert view(config, 6300, "running")["clock"] == "+0:00:00"
    result = view(config, 6301, "running")
    assert result["clock"] == "+0:00:01"
    assert result["status"] == "running"
    assert not result["show_pacing"]


def test_maximum_equal_to_countdown():
    config = Config(countdown_min=90, max_min=90)
    result = view(config, 5400, "running")
    assert result["status"] == "finished"
    assert result["message"] == config.max_message


def test_pacing_and_stones():
    config = Config(
        min_per_end=15, num_stones=16, total_ends=8,
        progress_update_percentage=5,
    )
    assert view(config, 57, "running")["thrown_stones"] == 1
    assert view(config, 450, "running")["progress"][:2] == [50, 0]
    assert view(config, 899, "running")["thrown_stones"] == 15
    result = view(config, 900, "running")
    assert result["progress"][:2] == [100, 0]
    assert result["thrown_stones"] == 0
    assert result["paced_end"] == 2


@pytest.mark.parametrize(
    "overrides",
    [
        {"countdown_min": 0},
        {"countdown_min": 0.001},
        {"max_min": 90},
        {"num_stones": 15},
        {"finished_hold_min": -1},
        {"min_per_end": 0},
        {"warning_min": float("nan")},
        {"progress_update_percentage": 0},
        {"unknown_field": True},
    ],
)
def test_invalid_config(overrides):
    with pytest.raises(ValidationError):
        Config(**{"countdown_min": 105, **overrides})
