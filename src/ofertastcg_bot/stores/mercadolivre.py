"""Official Mercado Livre API connector with OAuth2 token refresh."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from ofertastcg_bot.config import Settings
from ofertastcg_bot.models import RawListing, SellerProfile
from ofertastcg_bot.stores.base import StoreConnector
from ofertastcg_bot.sync.state_store import StateStore

logger = logging.getLogger(__name__)

ML_API_BASE = "https://api.mercadolibre.com"
ML_TOKEN_URL = f"{ML_API_BASE}/oauth/token"


def upgrade_ml_thumbnail(url: str | None) -> str | None:
    """Convert low-res ML thumbnail URL (`-I.jpg`) to full quality (`-O.jpg`)."""
    if not url:
        return None
    upgraded = url.replace("http://", "https://")
    if upgraded.endswith("-I.jpg"):
        upgraded = upgraded[:-6] + "-O.jpg"
    elif upgraded.endswith("-I.webp"):
        upgraded = upgraded[:-7] + "-O.webp"
    return upgraded


class MercadoLivreConnector(StoreConnector):
    """Searches MLB TCG offers via the official Mercado Livre API."""

    source_key = "mercadolivre"
    store_name = "Mercado Livre"

    def __init__(
        self,
        settings: Settings,
        state_store: StateStore,
        client: httpx.Client | None = None,
        request_delay_seconds: float = 0.35,
    ) -> None:
        self.settings = settings
        self.state_store = state_store
        self.client = client or httpx.Client(timeout=20.0)
        self.request_delay_seconds = request_delay_seconds

    def _get_access_token(self) -> str:
        cached = self.state_store.get_kv("ml_access_token")
        expires_raw = self.state_store.get_kv("ml_token_expires_at")
        if cached and expires_raw and float(expires_raw) > time.time() + 120:
            return cached

        refresh_token = self.state_store.get_kv("ml_refresh_token") or self.settings.ml_refresh_token
        if self.settings.ml_client_id and self.settings.ml_client_secret and refresh_token:
            return self._refresh_oauth_token(refresh_token)

        if self.settings.ml_access_token:
            return self.settings.ml_access_token

        raise RuntimeError(
            "Credenciais do Mercado Livre ausentes: configure ML_CLIENT_ID, ML_CLIENT_SECRET e ML_REFRESH_TOKEN (ou ML_ACCESS_TOKEN)."
        )

    def _refresh_oauth_token(self, refresh_token: str) -> str:
        resp = self.client.post(
            ML_TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "client_id": self.settings.ml_client_id,
                "client_secret": self.settings.ml_client_secret,
                "refresh_token": refresh_token,
            },
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        payload = resp.json()
        access_token = payload["access_token"]
        new_refresh = payload.get("refresh_token") or refresh_token
        expires_in = int(payload.get("expires_in", 21600))

        self.state_store.set_kv("ml_access_token", access_token)
        self.state_store.set_kv("ml_refresh_token", new_refresh)
        self.state_store.set_kv("ml_token_expires_at", str(time.time() + expires_in))
        logger.info("Token OAuth2 do Mercado Livre renovado com sucesso.")
        return access_token

    def _parse_item(self, item: dict[str, Any]) -> RawListing | None:
        external_id = str(item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        permalink = str(item.get("permalink") or "").strip()
        price = item.get("price")
        if not external_id or not title or not permalink or price is None:
            return None

        original_price = item.get("original_price") or price
        seller_raw = item.get("seller") or {}
        seller_rep = seller_raw.get("seller_reputation") or {}
        shipping = item.get("shipping") or {}
        logistic_type = str(shipping.get("logistic_type") or "").lower()
        is_full = logistic_type == "fulfillment"
        is_official = item.get("official_store_id") is not None

        seller = SellerProfile(
            name=str(seller_raw.get("nickname") or item.get("official_store_name") or ""),
            is_official_store=is_official,
            power_seller_status=seller_rep.get("power_seller_status"),
            reputation_level=seller_rep.get("level_id"),
            is_fulfillment=is_full,
        )

        badge = "Full" if is_full else ("Loja Oficial" if is_official else None)

        return RawListing(
            external_id=external_id,
            source_key=self.source_key,
            store_name=self.store_name,
            title=title,
            url=permalink,
            image_url=upgrade_ml_thumbnail(item.get("thumbnail")),
            current_price=float(price),
            old_price=float(original_price),
            condition=str(item.get("condition") or "new"),
            shipping_badge=badge,
            seller=seller,
        )

    def fetch(self) -> list[RawListing]:
        token = self._get_access_token()
        queries_by_game = self.settings.tcg_rules.get("search_queries") or {}
        seen: dict[str, RawListing] = {}

        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }

        for _game, queries in queries_by_game.items():
            for query in queries or []:
                resp = self.client.get(
                    f"{ML_API_BASE}/sites/MLB/search",
                    params={
                        "q": query,
                        "condition": "new",
                        "limit": 30,
                    },
                    headers=headers,
                )
                if resp.status_code == 401 and self.settings.ml_refresh_token:
                    token = self._refresh_oauth_token(
                        self.state_store.get_kv("ml_refresh_token") or self.settings.ml_refresh_token
                    )
                    headers["Authorization"] = f"Bearer {token}"
                    resp = self.client.get(
                        f"{ML_API_BASE}/sites/MLB/search",
                        params={"q": query, "condition": "new", "limit": 30},
                        headers=headers,
                    )
                resp.raise_for_status()
                for item in resp.json().get("results") or []:
                    parsed = self._parse_item(item)
                    if parsed and parsed.external_id not in seen:
                        seen[parsed.external_id] = parsed
                if self.request_delay_seconds > 0:
                    time.sleep(self.request_delay_seconds)

        return list(seen.values())
