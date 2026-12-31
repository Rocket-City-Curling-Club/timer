from pathlib import Path

import yaml

from .engine import Config


def load_presets(directory: Path):
    result = {}
    for path in sorted(directory.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text()) or {}
        config = Config.model_validate(raw)
        result[path.stem] = (
            path.stem.removesuffix("_config").replace("_", " ").title(),
            config,
        )
    return result
