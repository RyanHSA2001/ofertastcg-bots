"""Deal quality, real-discount, and unit-price opportunity validation."""

from __future__ import annotations

from typing import Any

from ofertastcg_bot.filters.anti_junk import evaluate_anti_counterfeit_floor
from ofertastcg_bot.models import ClassifiedOffer, FilterDecision, RawListing


def evaluate_deal_quality(
    listing: RawListing,
    classified: ClassifiedOffer,
    tcg_rules: dict[str, Any],
) -> FilterDecision:
    """Verify price sanity, anti-counterfeit floor, discount or opportunity ceiling."""
    current = listing.current_price
    old = listing.old_price if listing.old_price is not None else current

    if current <= 0 or old <= 0:
        return FilterDecision(passed=False, reason="invalid_price:non_positive")

    floor_decision = evaluate_anti_counterfeit_floor(listing, classified, tcg_rules)
    if not floor_decision.passed:
        return floor_decision

    if old < current:
        old = current

    discount = round(((old - current) / old) * 100) if old > current else 0
    unit_price = (
        round(current / classified.booster_count, 2)
        if classified.booster_count and classified.booster_count > 0
        else None
    )

    ceilings = (tcg_rules.get("max_price_per_unit") or {}).get(classified.game, {})
    max_unit_price = ceilings.get(classified.product_type)
    if max_unit_price is not None and unit_price is not None and unit_price > float(max_unit_price):
        return FilterDecision(
            passed=False,
            reason=f"overpriced_per_unit:{unit_price}>{max_unit_price}",
        )

    if listing.source_key.strip().lower() == "ml_scraper":
        scraper_cfg = tcg_rules.get("scraper_deal_rules") or {}
        min_real_discount = int(scraper_cfg.get("min_real_discount_percent", 15))
        max_discount = int(scraper_cfg.get("max_discount_percent", 75))

        if discount > max_discount:
            return FilterDecision(passed=False, reason=f"suspicious_discount:{discount}%>{max_discount}%")

        if old > current and discount >= min_real_discount:
            return FilterDecision(passed=True, reason=f"ok:real_discount_{discount}%")

        opp_table = (scraper_cfg.get("opportunity_price_per_unit") or {}).get(classified.game, {})
        opp_ceiling = opp_table.get(classified.language)
        if opp_ceiling is not None and unit_price is not None and unit_price <= float(opp_ceiling):
            return FilterDecision(passed=True, reason=f"ok:opportunity_unit_{unit_price}<={opp_ceiling}")

        return FilterDecision(
            passed=False,
            reason=f"no_real_discount_or_opportunity:discount={discount}%_unit={unit_price}",
        )

    min_discount = int(tcg_rules.get("min_discount_percent", 5))
    max_discount = int(tcg_rules.get("max_discount_percent", 75))

    if discount < min_discount:
        return FilterDecision(passed=False, reason=f"low_discount:{discount}%<{min_discount}%")
    if discount > max_discount:
        return FilterDecision(passed=False, reason=f"suspicious_discount:{discount}%>{max_discount}%")

    return FilterDecision(passed=True, reason="ok")
