"""Rejects loose/random card lots, proxies, replicas, used items, and non-TCG merch."""

from __future__ import annotations

import re
from typing import Iterable

from ofertastcg_bot.models import FilterDecision, RawListing

DEFAULT_PATTERNS = [
    r"\blotes?\s+(de|com)?\s*\d+\s*cartas?\b",
    r"\b\d+\s*cartas?\s*(aleat[oó]rias?|sortidas?|repetidas?)\b",
    r"\bcartas?\s*(aleat[oó]rias?|sortidas?|avulsas?)\b",
    r"\bcarta\s+avulsa\b",
    r"\b(proxy|proxies|r[eé]plica|fanmade|fan\s*made|falsa|falsificada|customizada)\b",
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
