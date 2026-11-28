"""Official Shopee Brazil Affiliate Open API (GraphQL) connector."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any

import httpx

from ofertastcg_bot.config import Settings
from ofertastcg_bot.models import RawListing, SellerProfile
from ofertastcg_bot.stores.base import StoreConnector

logger = logging.getLogger(__name__)

SHOPEE_GRAPHQL_URL = "https://open-api.affiliate.shopee.com.br/graphql"

PRODUCT_OFFER_QUERY = """
query ProductOffer($keyword: String!, $page: Int!, $limit: Int!) {
  productOfferV2(keyword: $keyword, page: $page, limit: $limit, sortType: 2) {
    nodes {
      itemId
      productName
      priceMin
      priceMax
      priceDiscountRate
      imageUrl
      productLink
      offerLink
      shopName
      shopType
      ratingStar
      sales
    }
  }
}
""".strip()


def build_shopee_auth_header(
    app_id: str,
    secret: str,
    payload_json: str,
    timestamp: int | None = None,
) -> str:
    """Build Shopee Affiliate Open API SHA256 Authorization header."""
    ts = int(timestamp if timestamp is not None else time.time())
    factor = f"{app_id}{ts}{payload_json}{secret}"
    signature = hashlib.sha256(factor.encode("utf-8")).hexdigest()
    return f"SHA256 Credential={app_id}, Timestamp={ts}, Signature={signature}"


class ShopeeAffiliateConnector(StoreConnector):
    """Fetches vetted TCG offers via the official Shopee Affiliate GraphQL API."""

    source_key = "shopee"
    store_name = "Shopee"

    def __init__(
        self,
        settings: Settings,
        client: httpx.Client | None = None,
        request_delay_seconds: float = 0.35,
    ) -> None:
        self.settings = settings
        self.client = client or httpx.Client(timeout=20.0)
        self.request_delay_seconds = request_delay_seconds

    def _parse_node(self, node: dict[str, Any]) -> RawListing | None:
        item_id = str(node.get("itemId") or "").strip()
        title = str(node.get("productName") or "").strip()
        product_link = str(node.get("productLink") or "").strip()
        offer_link = str(node.get("offerLink") or "").strip() or None
        price_raw = node.get("priceMin")
        if not item_id or not title or not (product_link or offer_link) or price_raw is None:
            return None

        current_price = float(price_raw)
        discount_rate = float(node.get("priceDiscountRate") or 0)
        if 0 < discount_rate < 95:
            old_price = round(current_price / (1 - discount_rate / 100.0), 2)
        else:
            old_price = float(node.get("priceMax") or current_price)

        shop_types = [str(t).lower() for t in (node.get("shopType") or [])]
        is_mall = any(t in {"official", "mall", "1"} for t in shop_types)
        is_preferred = any(t in {"preferred", "preferred_plus", "indicado", "2"} for t in shop_types)
        rating = float(node.get("ratingStar") or 0)
        sales = int(node.get("sales") or 0)

        seller = SellerProfile(
            name=str(node.get("shopName") or ""),
            is_official_store=is_mall,
            is_preferred=is_preferred,
            rating=rating,
            sales=sales,
        )

        badge = "Oficial" if is_mall else ("Indicado" if is_preferred else None)

        return RawListing(
            external_id=item_id,
            source_key=self.source_key,
            store_name=self.store_name,
            title=title,
            url=product_link or str(offer_link),
            offer_link=offer_link,
            image_url=node.get("imageUrl"),
            current_price=current_price,
            old_price=max(old_price, current_price),
            condition="new",
            shipping_badge=badge,
            seller=seller,
        )

    def fetch(self) -> list[RawListing]:
        if not self.settings.shopee_app_id or not self.settings.shopee_secret:
            raise RuntimeError(
                "Credenciais da Shopee ausentes: configure SHOPEE_APP_ID e SHOPEE_SECRET no .env."
            )

        queries_by_game = self.settings.tcg_rules.get("search_queries") or {}
        seen: dict[str, RawListing] = {}

        for _game, queries in queries_by_game.items():
            for keyword in queries or []:
                payload_obj = {
                    "query": PRODUCT_OFFER_QUERY,
                    "variables": {"keyword": keyword, "page": 1, "limit": 25},
                }
                payload_json = json.dumps(payload_obj, separators=(",", ":"), ensure_ascii=False)
                auth_header = build_shopee_auth_header(
                    app_id=self.settings.shopee_app_id,
                    secret=self.settings.shopee_secret,
                    payload_json=payload_json,
                )
                resp = self.client.post(
                    SHOPEE_GRAPHQL_URL,
                    content=payload_json.encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": auth_header,
                    },
                )
                resp.raise_for_status()
                body = resp.json()
                if body.get("errors"):
                    logger.warning("Shopee GraphQL retornou erro para '%s': %s", keyword, body["errors"])
                    continue

                nodes = ((body.get("data") or {}).get("productOfferV2") or {}).get("nodes") or []
                for node in nodes:
                    parsed = self._parse_node(node)
                    if parsed and parsed.external_id not in seen:
                        seen[parsed.external_id] = parsed
                if self.request_delay_seconds > 0:
                    time.sleep(self.request_delay_seconds)

        return list(seen.values())
