"""Pure timer calculations, independent of HTTP and the display."""

import math

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    countdown_min: float = Field(default=105, gt=0, le=1440)
    max_min: float | None = Field(default=None, gt=0, le=1440)
    warning_min: float = Field(default=15, ge=0, le=1440)
    min_per_end: float = Field(default=15, gt=0, le=1440)
    total_ends: int = Field(default=8, ge=1, le=20)
    num_stones: int = Field(default=16, ge=2, le=32)
    elapsed_min: float = Field(default=0, ge=0, le=1440)
    progress_update_percentage: int = Field(default=5, ge=1, le=100)
    zero_message: str = Field(default="FINISH THIS END", max_length=200)
    max_message: str = Field(default="TIME'S UP", max_length=200)
    finished_hold_min: float | None = Field(default=10, ge=0, le=1440)

    @model_validator(mode="after")
    def check(self):
        if self.num_stones % 2:
            raise ValueError("Stones per end must be even.")
        if self.max_min is not None and self.max_min < self.countdown_min:
            raise ValueError("Maximum time cannot precede the countdown.")
        if self.countdown_min * 60 < 1 or self.min_per_end * 60 < 1:
            raise ValueError("Countdown and end length must be at least one second.")
        return self


def clock_text(seconds: int, prefix="") -> str:
    h, rest = divmod(max(0, seconds), 3600)
    m, s = divmod(rest, 60)
    return f"{prefix}{h}:{m:02d}:{s:02d}"


def view(config: Config, elapsed: float, status: str) -> dict:
    duration = int(config.countdown_min * 60)
    maximum = int(config.max_min * 60) if config.max_min is not None else None
    e = max(0, math.floor(elapsed))
    if maximum is not None:
        e = min(e, maximum)
    remaining = duration - e
    phase = "normal"
    message = ""
    if status == "idle":
        phase = "idle"
    elif maximum is not None and e >= maximum:
        phase = "finished"
        status = "finished"
        message = config.max_message
    elif remaining <= 0:
        phase = "final_end"
        message = config.zero_message
    elif remaining < int(config.warning_min * 60):
        phase = "warning"
    if phase == "finished":
        text = ""
    elif phase == "final_end":
        text = (
            clock_text(maximum - e)
            if maximum is not None
            else clock_text(-remaining, "+")
        )
    else:
        text = clock_text(remaining)
    seconds_per_end = int(config.min_per_end * 60)
    step = config.progress_update_percentage
    progress = []
    for index in range(config.total_ends):
        raw = min(100, max(0, (e - index * seconds_per_end) * 100 // seconds_per_end))
        progress.append(100 if raw == 100 else raw // step * step)
    return {
        "status": status,
        "phase": phase,
        "elapsed_seconds": e,
        "remaining_seconds": remaining,
        "clock": text,
        "message": message,
        "progress": progress,
        "thrown_stones": (e * config.num_stones // seconds_per_end) % config.num_stones,
        "paced_end": min(config.total_ends, e // seconds_per_end + 1),
        "show_pacing": phase in ("normal", "warning"),
    }
