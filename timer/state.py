"""Persist each control action atomically; rendering never changes the timer."""

import json
import sqlite3
import time
from pathlib import Path
from threading import RLock

from .engine import Config, view


class Conflict(Exception):
    pass


class State:
    def __init__(self, path: Path, clock=time.time):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self.lock = RLock()
        with self._connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS timer (id INTEGER PRIMARY KEY, value TEXT NOT NULL)"
            )
            initial = {
                "revision": 0,
                "status": "idle",
                "preset": None,
                "config": Config().model_dump(),
                "elapsed": 0.0,
                "anchor": None,
            }
            con.execute(
                "INSERT OR IGNORE INTO timer VALUES (1, ?)", (json.dumps(initial),)
            )

    def _connect(self):
        return sqlite3.connect(self.path, timeout=5)

    def _read(self, con):
        return json.loads(
            con.execute("SELECT value FROM timer WHERE id=1").fetchone()[0]
        )

    @staticmethod
    def _elapsed(row, now):
        return max(
            0,
            row["elapsed"]
            + (max(0, now - row["anchor"]) if row["status"] == "running" else 0),
        )

    def _snapshot(self, row, now):
        config = Config.model_validate(row["config"])
        elapsed = self._elapsed(row, now)
        status = row["status"]

        if (
            status == "running"
            and config.max_min is not None
            and config.finished_hold_min is not None
        ):
            idle_after = int(config.max_min * 60) + config.finished_hold_min * 60

            if elapsed >= idle_after:
                status = "idle"
                elapsed = 0

        result = view(config, elapsed, status)

        if config.max_min is not None:
            elapsed = min(elapsed, int(config.max_min * 60))

        return dict(
            result,
            config=config.model_dump(),
            revision=row["revision"],
            preset=row["preset"],
            server_time=now,
            precise_elapsed_seconds=elapsed,
        )

    def snapshot(self):
        with self.lock, self._connect() as con:
            return self._snapshot(self._read(con), self.clock())

    def mutate(self, action, revision, config=None, preset=None, seconds=None):
        with self.lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = self._read(con)
            now = self.clock()
            current = self._snapshot(row, now)
            if revision != row["revision"]:
                raise Conflict(
                    "The timer changed. Review its current state and try again."
                )
            active = current["status"] in ("running", "paused")
            elapsed = self._elapsed(row, now)
            if action == "start":
                if active:
                    raise Conflict("End the active draw before starting another.")
                row.update(
                    status="running",
                    config=config.model_dump(),
                    preset=preset,
                    elapsed=config.elapsed_min * 60,
                    anchor=now,
                )
            elif action == "stop":
                if not active and current["status"] != "finished":
                    raise Conflict("No draw to end.")
                row.update(status="idle", elapsed=0.0, anchor=None)
            elif action == "pause":
                if current["status"] != "running":
                    raise Conflict("No running draw to pause.")
                row.update(status="paused", elapsed=elapsed, anchor=None)
            elif action == "resume":
                if current["status"] != "paused":
                    raise Conflict("No paused draw to resume.")
                row.update(status="running", anchor=now)
            elif action == "adjust":
                if not active:
                    raise Conflict("No active draw to adjust.")

                adjusted = max(0.0, elapsed - seconds)
                maximum = current["config"]["max_min"]

                if maximum is not None and adjusted >= int(maximum * 60):
                    row.update(
                        elapsed=int(maximum * 60),
                        status="running",
                        anchor=now,
                    )
                else:
                    row.update(
                        elapsed=adjusted,
                        anchor=now if row["status"] == "running" else None,
                    )
            else:
                raise ValueError("Unknown action")
            row["revision"] += 1
            con.execute("UPDATE timer SET value=? WHERE id=1", (json.dumps(row),))
            return self._snapshot(row, now)
