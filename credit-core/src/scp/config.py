import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


class Settings:
    def __init__(self):
        self.data_dir = Path(os.getenv("SCP_DATA_DIR", ROOT / "data"))
        self.model_dir = Path(os.getenv("SCP_MODEL_DIR", ROOT / "models"))
        self.config_dir = Path(os.getenv("SCP_CONFIG_DIR", ROOT / "config"))
        self.database_url = os.getenv("SCP_DATABASE_URL", f"sqlite:///{self.data_dir / 'scp.db'}")
        self.step_delay = float(os.getenv("SCP_STEP_DELAY", "1.0"))
        self.secret_key = os.getenv("SCP_SECRET_KEY", "dev-only-change-me")
        self.demo_mode = os.getenv("SCP_DEMO_MODE", "true").lower() in ("1", "true", "yes")
        self.analyst_password = os.getenv("SCP_ANALYST_PASSWORD") or None
        self.cookie_https_only = os.getenv("SCP_COOKIE_HTTPS_ONLY", "false").lower() in ("1", "true", "yes")
        self.webhook_url = os.getenv("SCP_WEBHOOK_URL") or None
        self.webhook_secret = os.getenv("SCP_WEBHOOK_SECRET", "")
        self.anthropic_api_key = os.getenv("ANTHROPIC_API_KEY") or None
        self.anthropic_model = os.getenv("SCP_LLM_MODEL", "claude-sonnet-5-5")
        self.adapters_factory = os.getenv("SCP_ADAPTERS_FACTORY") or None
        self.train_rows = int(os.getenv("SCP_TRAIN_ROWS", "20000"))


settings = Settings()


def load_yaml(name):
    with open(settings.config_dir / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=1)
def policy():
    return load_yaml("policy.yaml")


@lru_cache(maxsize=1)
def products():
    data = load_yaml("products.yaml")
    if isinstance(data, dict):
        data = data.get("products", [])
    if not isinstance(data, list):
        raise ValueError("products.yaml должен содержать список продуктов")
    return data
