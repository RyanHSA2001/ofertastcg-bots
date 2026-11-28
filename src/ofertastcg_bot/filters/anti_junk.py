"""Rejects loose/random card lots, counterfeit cues, used items, and absurdly low box prices."""

from __future__ import annotations

import re
from typing import Any, Iterable

from ofertastcg_bot.models import ClassifiedOffer, FilterDecision, RawListing

DEFAULT_PATTERNS = [
    r"\blotes?\s*(de|com)?\s*\d+\s*cartas?\b",
    r"\b\d+\s*cartas?\s*(aleat[oó]rias?|sortidas?|repetidas?)\b",
    r"\bsem\s+repetidas?\b",
    r"\bcartas?\s*(aleat[oó]rias?|sortidas?|avulsas?)\b",
    r"\bcarta\s+avulsa\b",
    r"\b(proxy|proxies|r[eé]plica|fanmade|fan\s*made|falsa|falsificada|customizada|personalizada)\b",
    r"\b(dourada|prateada|metalizada|carta\s+de\s+ouro)\b",
    r"\b(usad[oa]s?|reembalad[oa]s?|sem\s*lacre|abert[oa]s?|sem\s*caixa)\b",
    r"\b(origami|pel[uú]cia|camiseta|caneca|p[oô]ster|chaveiro|adesivo)\b",
]


def evaluate_anti_junk(
    listing: RawListing,
    patterns: Iterable[str] | None = None,
) -> FilterDecision:
    """Return passed=False if listing condition is non-new or matches anti-junk patterns."""
    if listing.condition.strip().lower() != "new":
        return FilterDecision(passed=False, reason=f"condition_not_new:{listing.condition}")

    text = f"{listing.clean_title_hint or ''} {listing.title}".strip()
    active_patterns = list(patterns) if patterns else DEFAULT_PATTERNS

    for pattern in active_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return FilterDecision(passed=False, reason=f"anti_junk:{pattern}")

    return FilterDecision(passed=True, reason="ok")


def evaluate_anti_counterfeit_floor(
    listing: RawListing,
    classified: ClassifiedOffer,
    tcg_rules: dict[str, Any],
) -> FilterDecision:
    """Reject suspiciously cheap sealed boxes/ETBs that strongly indicate counterfeits."""
    floors = tcg_rules.get("min_price_by_type") or {"booster_box": 120.0, "etb": 140.0}
    min_price = floors.get(classified.product_type)
    if min_price is not None and listing.current_price < float(min_price):
        return FilterDecision(
            passed=False,
            reason=f"suspicious_low_price:{classified.product_type}:{listing.current_price:.2f}<{float(min_price):.2f}",
        )
    return FilterDecision(passed=True, reason="ok")
