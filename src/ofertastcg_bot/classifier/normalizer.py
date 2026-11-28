"""Optional LLM-backed offer normalizer with deterministic regex fallback."""

from __future__ import annotations

import json
import logging

import httpx

from ofertastcg_bot.config import Settings
from ofertastcg_bot.models import ClassifiedOffer, RawListing

logger = logging.getLogger(__name__)

DEFAULT_LLM_URL = "https://api.openai.com/v1/chat/completions"

_VALID_GAMES = {"pokemon", "magic", "yugioh", "onepiece", "accessories"}
_VALID_LANGS = {"pt-br", "en", "jp"}
_VALID_TYPES = {"booster_box", "etb", "deck", "single_pack", "accessory"}


def normalize_offer(
    listing: RawListing,
    classified: ClassifiedOffer,
    settings: Settings,
    client: httpx.Client | None = None,
) -> ClassifiedOffer:
    """Normalize offer metadata via OpenAI-compatible LLM when configured, else return regex output."""
    if not settings.llm_api_key:
        return classified

    endpoint = settings.llm_api_url or DEFAULT_LLM_URL
    prompt = (
        "Normalize this Brazilian TCG marketplace title into strict JSON with keys: "
        "clean_title (concise Portuguese title including pack/card count in parentheses when known), "
        "game (pokemon|magic|yugioh|onepiece|accessories), "
        "language (pt-br|en|jp), "
        "product_type (booster_box|etb|deck|single_pack|accessory), "
        "booster_count (integer or null).\n\n"
        f"Title: {listing.title}\n"
        f"Initial guess: {classified.model_dump_json()}"
    )

    http = client or httpx.Client(timeout=12.0)
    try:
        resp = http.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {settings.llm_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.llm_model,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": "You normalize TCG product listings into strict JSON."},
                    {"role": "user", "content": prompt},
                ],
            },
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        parsed = json.loads(content)

        game = str(parsed.get("game", classified.game)).strip().lower()
        language = str(parsed.get("language", classified.language)).strip().lower()
        product_type = str(parsed.get("product_type", classified.product_type)).strip().lower()
        clean_title = str(parsed.get("clean_title", classified.clean_title)).strip() or classified.clean_title
        raw_count = parsed.get("booster_count", classified.booster_count)
        booster_count = int(raw_count) if raw_count is not None and int(raw_count) > 0 else classified.booster_count

        if game not in _VALID_GAMES or language not in _VALID_LANGS or product_type not in _VALID_TYPES:
            return classified

        return ClassifiedOffer(
            game=game,  # type: ignore[arg-type]
            language=language,  # type: ignore[arg-type]
            product_type=product_type,  # type: ignore[arg-type]
            booster_count=booster_count,
            clean_title=clean_title,
        )
    except Exception as exc:
        logger.warning("Fallback para normalização determinística (%s): %s", listing.external_id, exc)
        return classified
