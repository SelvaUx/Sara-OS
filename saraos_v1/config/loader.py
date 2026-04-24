"""Config loader — reads settings.yaml and returns a dict."""
from pathlib import Path
import yaml


_DEFAULT_CONFIG_PATH = Path(__file__).parent / "settings.yaml"


def load_config(path: str | Path = _DEFAULT_CONFIG_PATH) -> dict:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Config not found: {path}")
    with open(path, "r") as f:
        return yaml.safe_load(f)
