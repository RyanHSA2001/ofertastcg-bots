"""Typed domain models for the OfertasTCG ingestion pipeline."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

GameKey = Literal["pokemon", "magic", "yugioh", "onepiece", "accessories"]
LangKey = Literal["pt-br", "en", "jp"]
ProductTypeKey = Literal["booster_box", "etb", "deck", "single_pack", "accessory"]


class SellerProfile(BaseModel):
    """Seller reputation and trust signals from a marketplace."""

    name: str = ""
    is_official_store: bool = False
    power_seller_status: Optional[str] = None
    reputation_level: Optional[str] = None
    is_fulfillment: bool = False
    is_preferred: bool = False
    sold_by_amazon: bool = False
    is_fba_prime: bool = False
    rating: Optional[float] = None
    sales: Optional[int] = None


class RawListing(BaseModel):
    """Normalized raw listing emitted by a marketplace connector."""

    external_id: str
    source_key: str
    store_name: str
    title: str
    clean_title_hint: Optional[str] = None
    url: str
    offer_link: Optional[str] = None
    image_url: Optional[str] = None
    current_price: float
    old_price: Optional[float] = None
    condition: str = "new"
    shipping_badge: Optional[str] = None
    seller: SellerProfile = Field(default_factory=SellerProfile)
    game_hint: Optional[GameKey] = None
    language_hint: Optional[LangKey] = None
    product_type_hint: Optional[ProductTypeKey] = None
    booster_count_hint: Optional[int] = None


class ClassifiedOffer(BaseModel):
    """Classified TCG offer ready for scoring and ingest."""

    game: GameKey
    language: LangKey
    product_type: ProductTypeKey
    booster_count: Optional[int] = None
    clean_title: str


class FilterDecision(BaseModel):
    """Result of evaluating a listing through anti-junk, trust, or deal rules."""

    passed: bool
    reason: str


class IngestItem(BaseModel):
    """Payload contract expected by POST /api/bot/ingest."""

    external_id: str
    store_name: str
    clean_title: str
    original_title: str
    game: GameKey
    language: LangKey
    product_type: ProductTypeKey
    booster_count: Optional[int] = None
    current_price: float
    old_price: float
    shipping_badge: Optional[str] = None
    affiliate_url: str
    image_url: Optional[str] = None


class PipelineSummary(BaseModel):
    """Summary metrics produced by running a store connector."""

    source_key: str
    store_name: str
    fetched: int = 0
    accepted: int = 0
    rejected: int = 0
    filtered_anti_junk: int = 0
    filtered_no_deal: int = 0
    filtered_untrusted: int = 0
    created: int = 0
    updated: int = 0
    deactivated: int = 0
    dry_run: bool = False
    blocked: bool = False
    rejection_reasons: dict[str, int] = Field(default_factory=dict)
