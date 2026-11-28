"""Strict seller trustworthiness validation per marketplace."""

from __future__ import annotations

from typing import Any

from ofertastcg_bot.models import FilterDecision, RawListing


def _norm_names(names: list[str] | None) -> set[str]:
    return {n.strip().lower() for n in (names or []) if n and n.strip()}


def evaluate_seller_trust(
    listing: RawListing,
    trusted_config: dict[str, Any],
) -> FilterDecision:
    """Validate that a listing comes from a vetted, trustworthy seller."""
    if listing.condition.strip().lower() != "new":
        return FilterDecision(passed=False, reason="untrusted:condition_not_new")

    seller = listing.seller
    seller_name_norm = seller.name.strip().lower()
    source = listing.source_key.strip().lower()
    store = listing.store_name.strip().lower()

    if source == "curated":
        cfg = trusted_config.get("curated", {})
        if cfg.get("trusted_by_default", True):
            return FilterDecision(passed=True, reason="trusted:curated")

    if source == "ml_scraper":
        if seller.reputation_level and seller.reputation_level.lower() in {"1_red", "2_orange"}:
            return FilterDecision(passed=False, reason=f"untrusted:ml_bad_reputation_{seller.reputation_level}")
        if seller.is_official_store or seller.is_fulfillment or listing.shipping_badge in {"Full", "Frete grátis", "Loja Oficial"}:
            return FilterDecision(passed=True, reason="trusted:ml_scraper_verified")
        return FilterDecision(passed=True, reason="trusted:ml_scraper_catalog")

    if "mercado livre" in store or source == "mercadolivre":
        cfg = trusted_config.get("mercadolivre", {})
        whitelist = _norm_names(cfg.get("trusted_seller_names"))
        if cfg.get("allow_official_stores", True) and seller.is_official_store:
            return FilterDecision(passed=True, reason="trusted:ml_official_store")
        if seller_name_norm and seller_name_norm in whitelist:
            return FilterDecision(passed=True, reason="trusted:ml_whitelist")

        allowed_statuses = {s.lower() for s in cfg.get("allowed_power_seller_statuses", ["platinum", "gold"])}
        require_green = bool(cfg.get("require_green_reputation", True))
        power_status = (seller.power_seller_status or "").strip().lower()
        rep_level = (seller.reputation_level or "").strip().lower()

        if power_status in allowed_statuses:
            if not require_green or rep_level == "5_green":
                return FilterDecision(passed=True, reason=f"trusted:ml_{power_status}")
            return FilterDecision(passed=False, reason=f"untrusted:ml_reputation_{rep_level or 'missing'}")

        return FilterDecision(passed=False, reason="untrusted:ml_not_official_or_leader")

    if "shopee" in store or source == "shopee":
        cfg = trusted_config.get("shopee", {})
        whitelist = _norm_names(cfg.get("trusted_shop_names"))
        if cfg.get("allow_mall_official", True) and seller.is_official_store:
            return FilterDecision(passed=True, reason="trusted:shopee_mall")
        if seller_name_norm and seller_name_norm in whitelist:
            return FilterDecision(passed=True, reason="trusted:shopee_whitelist")

        min_rating = float(cfg.get("min_rating", 4.8))
        min_sales = int(cfg.get("min_sales", 50))
        if cfg.get("allow_preferred", True) and seller.is_preferred:
            if (seller.rating or 0.0) >= min_rating and (seller.sales or 0) >= min_sales:
                return FilterDecision(passed=True, reason="trusted:shopee_preferred")
            return FilterDecision(passed=False, reason="untrusted:shopee_low_rating_or_sales")

        return FilterDecision(passed=False, reason="untrusted:shopee_not_mall_or_preferred")

    if "amazon" in store or source == "amazon":
        cfg = trusted_config.get("amazon", {})
        whitelist = _norm_names(cfg.get("trusted_seller_names"))
        if cfg.get("allow_sold_by_amazon", True) and seller.sold_by_amazon:
            return FilterDecision(passed=True, reason="trusted:amazon_first_party")
        if cfg.get("allow_fba_prime", True) and seller.is_fba_prime:
            return FilterDecision(passed=True, reason="trusted:amazon_fba_prime")
        if seller_name_norm and seller_name_norm in whitelist:
            return FilterDecision(passed=True, reason="trusted:amazon_whitelist")
        return FilterDecision(passed=False, reason="untrusted:amazon_third_party")

    return FilterDecision(passed=False, reason=f"untrusted:unknown_store_{listing.store_name}")
