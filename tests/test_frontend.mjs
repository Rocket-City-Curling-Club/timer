// Run from the repository root: node tests/test_frontend.mjs

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { project } from "../frontend/js/timer.js";

const cases = JSON.parse(
    execFileSync("python", ["-c", `
import json
from timer.engine import Config, view

out = []

for c in (
    Config(),
    Config(countdown_min=90, max_min=90),
    Config(max_min=120),
    Config(num_stones=12, progress_update_percentage=7),
):
    for status in ("idle", "running", "paused"):
        for t in (
            0, 1, 56, 57, 449, 450, 899, 900,
            5399, 5400, 5401, 6299, 6300,
            6301, 7199, 7200, 7300,
        ):
            out.append({
                "config": c.model_dump(),
                "time": t,
                "status": status,
                "expected": view(c, t, status),
            })

print(json.dumps(out))
`], { encoding: "utf8" })
);

for (const test of cases) {
    const actual = project({
        config: test.config,
        status: test.status,
        elapsed_seconds: test.time,
    }, 0);

    for (const field of Object.keys(test.expected)) {
        assert.deepEqual(
            actual[field],
            test.expected[field],
            field + " at " + test.time
        );
    }
}

const projected = project({
    config: cases[0].config,
    status: "running",
    elapsed_seconds: 0,
    precise_elapsed_seconds: 0.7,
}, 0.4);

assert.equal(projected.elapsed_seconds, 1);

console.log(
    "Python/JavaScript parity passed: " +
    cases.length +
    " cases plus sub-second interpolation."
);