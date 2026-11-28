"""Curated YAML catalog connector for clean initial launch before affiliate approval."""

from __future__ import annotations

from ofertastcg_bot.config import Settings
from ofertastcg_bot.models import RawListing, SellerProfile
from ofertastcg_bot.stores.base import StoreConnector


class CuratedConnector(StoreConnector):
    """Loads vetted TCG offers from `config/curated_offers.yaml`."""

    source_key = "curated"
    store_name = "Curated"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def fetch(self) -> list[RawListing]:
        listings: list[RawListing] = []
        for entry in self.settings.curated_offers:
            seller = SellerProfile(
                name=str(entry.get("seller_name", "")),
                is_official_store=bool(entry.get("is_official_store", False)),
                power_seller_status=entry.get("power_seller_status"),
                reputation_level=entry.get("reputation_level"),
                is_fulfillment=bool(entry.get("is_fulfillment", False)),
                is_preferred=bool(entry.get("is_preferred", False)),
                sold_by_amazon=bool(entry.get("sold_by_amazon", False)),
                is_fba_prime=bool(entry.get("is_fba_prime", False)),
                rating=entry.get("rating"),
                sales=entry.get("sales"),
            )
            listings.append(
                RawListing(
                    external_id=str(entry["external_id"]),
                    source_key=self.source_key,
                    store_name=str(entry["store_name"]),
                    title=str(entry.get("original_title") or entry["clean_title"]),
                    clean_title_hint=str(entry["clean_title"]),
                    url=str(entry["url"]),
                    offer_link=entry.get("offer_link"),
                    image_url=entry.get("image_url"),
                    current_price=float(entry["current_price"]),
                    old_price=float(entry["old_price"]) if entry.get("old_price") is not None else None,
                    condition=str(entry.get("condition", "new")),
                    shipping_badge=entry.get("shipping_badge"),
                    seller=seller,
                    game_hint=entry.get("game"),
                    language_hint=entry.get("language"),
                    product_type_hint=entry.get("product_type"),
                    booster_count_hint=entry.get("booster_count"),
                )
            )
        return listings
