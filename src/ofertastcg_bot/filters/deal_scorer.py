"""Deal quality and unit-price sanity validation."""

from __future__ import annotations

from typing import Any

from ofertastcg_bot.models import ClassifiedOffer, FilterDecision, RawListing


def evaluate_deal_quality(
    listing: RawListing,
    classified: ClassifiedOffer,
    tcg_rules: dict[str, Any],
) -> FilterDecision:
    """Verify price sanity, realistic discount bounds, and R$/unit ceiling."""
    current = listing.current_price
    old = listing.old_price if listing.old_price is not None else current

    if current <= 0 or old <= 0:
        return FilterDecision(passed=False, reason="invalid_price:non_positive")

    if old < current:
        old = current

    discount = round(((old - current) / old) * 100) if old > current else 0
    min_discount = int(tcg_rules.get("min_discount_percent", 5))
    max_discount = int(tcg_rules.get("max_discount_percent", 75))

    if discount < min_discount:
        return FilterDecision(passed=False, reason=f"low_discount:{discount}%<{min_discount}%")
    if discount > max_discount:
        return FilterDecision(passed=False, reason=f"suspicious_discount:{discount}%>{max_discount}%")

    ceilings = (tcg_rules.get("max_price_per_unit") or {}).get(classified.game, {})
    max_unit_price = ceilings.get(classified.product_type)
    if max_unit_price is not None and classified.booster_count and classified.booster_count > 0:
        unit_price = round(current / classified.booster_count, 2)
        if unit_price > float(max_unit_price):
            return FilterDecision(
                passed=False,
                reason=f"overpriced_per_unit:{unit_price}>{max_unit_price}",
            )

    return FilterDecision(passed=True, reason="ok")
