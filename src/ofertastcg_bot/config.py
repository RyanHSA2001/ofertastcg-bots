"""Configuration loader combining environment variables and YAML rule files."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_api_base_url() -> str:
    """Resolve base URL from API_BASE_URL or BOT_API_URL (stripping /api/bot/ingest)."""
    explicit_base = os.getenv("API_BASE_URL", "").strip()
    if explicit_base:
        return explicit_base.rstrip("/")

    bot_api_url = os.getenv("BOT_API_URL", "").strip()
    if bot_api_url:
        cleaned = bot_api_url.rstrip("/")
        suffix = "/api/bot/ingest"
        if cleaned.endswith(suffix):
            return cleaned[: -len(suffix)]
        return cleaned

    return "https://ofertastcg.com.br"


class Settings(BaseModel):
    """Runtime settings for connectors, filters, normalizer, and API synchronization."""

    base_dir: Path
    api_base_url: str
    bot_api_key: str
    enable_curated: bool = True
    enable_ml_scraper: bool = True
    enable_mercadolivre: bool = False
    enable_shopee: bool = False

    ml_affiliate_tag: str = "antonioryan20230802183657"
    ml_client_id: str = ""
    ml_client_secret: str = ""
    ml_refresh_token: str = ""
    ml_access_token: str = ""
    ml_affiliate_matt_tool: str = ""
    ml_affiliate_matt_word: str = ""

    shopee_app_id: str = ""
    shopee_secret: str = ""

    amazon_associate_tag: str = ""

    llm_api_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"

    bot_state_db: Path
    log_level: str = "INFO"

    trusted_sellers: dict[str, Any] = Field(default_factory=dict)
    tcg_rules: dict[str, Any] = Field(default_factory=dict)
    curated_offers: list[dict[str, Any]] = Field(default_factory=list)


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


def load_settings(base_dir: Path | None = None) -> Settings:
    """Load `.env` and YAML configuration files from the project root."""
    root = base_dir or Path(__file__).resolve().parents[2]
    load_dotenv(root / ".env", override=False)

    config_dir = root / "config"
    trusted_sellers = _read_yaml(config_dir / "trusted_sellers.yaml")
    tcg_rules = _read_yaml(config_dir / "tcg_rules.yaml")
    curated_raw = _read_yaml(config_dir / "curated_offers.yaml")

    state_db_raw = os.getenv("BOT_STATE_DB", str(root / "data" / "bot_state.db"))
    ml_tag_env = os.getenv("ML_AFFILIATE_TAG")
    ml_tag = ml_tag_env.strip() if ml_tag_env is not None else "antonioryan20230802183657"
    ml_word_env = os.getenv("ML_AFFILIATE_MATT_WORD")
    ml_word = ml_word_env.strip() if ml_word_env is not None else ml_tag

    return Settings(
        base_dir=root,
        api_base_url=_resolve_api_base_url(),
        bot_api_key=os.getenv("BOT_API_KEY", "").strip(),
        enable_curated=_env_bool("ENABLE_CURATED", True),
        enable_ml_scraper=_env_bool("ENABLE_ML_SCRAPER", True),
        enable_mercadolivre=_env_bool("ENABLE_MERCADOLIVRE", False),
        enable_shopee=_env_bool("ENABLE_SHOPEE", False),
        ml_affiliate_tag=ml_tag,
        ml_client_id=os.getenv("ML_CLIENT_ID", "").strip(),
        ml_client_secret=os.getenv("ML_CLIENT_SECRET", "").strip(),
        ml_refresh_token=os.getenv("ML_REFRESH_TOKEN", "").strip(),
        ml_access_token=os.getenv("ML_ACCESS_TOKEN", "").strip(),
        ml_affiliate_matt_tool=os.getenv("ML_AFFILIATE_MATT_TOOL", "").strip(),
        ml_affiliate_matt_word=ml_word,
        shopee_app_id=os.getenv("SHOPEE_APP_ID", "").strip(),
        shopee_secret=os.getenv("SHOPEE_SECRET", "").strip(),
        amazon_associate_tag=os.getenv("AMAZON_ASSOCIATE_TAG", "").strip(),
        llm_api_url=os.getenv("LLM_API_URL", "").strip(),
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        bot_state_db=Path(state_db_raw),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        trusted_sellers=trusted_sellers,
        tcg_rules=tcg_rules,
        curated_offers=list(curated_raw.get("offers") or []),
    )
