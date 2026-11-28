"""Classifies TCG listings into game, language, product type, unit count, and clean title."""

from __future__ import annotations

import re
from typing import Optional

from ofertastcg_bot.models import ClassifiedOffer, GameKey, LangKey, ProductTypeKey, RawListing

_ACCESSORY_PATTERNS = re.compile(
    r"\b(dragon\s*shield|ultimate\s*guard|ultra\s*pro|kmc|katana|sleeves?|shield|fich[aá]rio|side\s*loading|binder|deck\s*box|boulder|playmat|toploader|protetor(es)?\s+de\s+cartas?)\b",
    re.IGNORECASE,
)
_POKEMON_PATTERNS = re.compile(
    r"\b(pok[eé]mon|copag|escarlate|violeta|sv\d+[a-z]?|evolu[cç][oõ]es\s+prism[aá]ticas|terastal|fagulhas|amigos\s+de\s+jornada|pikachu|charizard)\b",
    re.IGNORECASE,
)
_MAGIC_PATTERNS = re.compile(
    r"\b(magic\s*:?\s*the\s*gathering|mtg|wizards\s+of\s+the\s+coast|commander|play\s+booster|draft\s+booster|collector\s+booster|duskmourn|bloomburrow|foundations|phyrexia|innistrad)\b",
    re.IGNORECASE,
)
_YUGIOH_PATTERNS = re.compile(
    r"\b(yu[\s-]?gi[\s-]?oh!?|konami|ocg|quarter\s+century|rarity\s+collection|deck\s+estrutural|structure\s+deck|duelist)\b",
    re.IGNORECASE,
)
_ONEPIECE_PATTERNS = re.compile(
    r"\b(one\s*piece|bandai|op[\s-]?\d{2}|st[\s-]?\d{2}|emperors\s+in\s+the\s+new\s+world|royal\s+blood|gear\s*5)\b",
    re.IGNORECASE,
)

_JP_PATTERNS = re.compile(
    r"\b(japon[eê]s|japanese|jp|ocg|sv8a|terastal\s+festival)\b",
    re.IGNORECASE,
)
_EN_PATTERNS = re.compile(
    r"\b(ingl[eê]s|english|tcg\s+en|play\s+booster|draft\s+booster|collector\s+booster|bundle|starter\s+deck|ultra\s*pro|dragon\s*shield|ultimate\s*guard)\b",
    re.IGNORECASE,
)
_PT_PATTERNS = re.compile(
    r"\b(portugu[eê]s|pt[\s-]?br|copag|devir|estampas\s+ilustradas|cole[cç][aã]o\s+treinador|deck\s+estrutural|fagulhas|amigos\s+de\s+jornada|evolu[cç][oõ]es)\b",
    re.IGNORECASE,
)

_ETB_PATTERNS = re.compile(
    r"\b(elite\s+trainer\s+box|etb|treinador\s+avan[cç]ado|bundle)\b",
    re.IGNORECASE,
)
_BOX_PATTERNS = re.compile(
    r"\b(booster\s*box|play\s+booster\s+box|display\s+\d+|display\s+com\s+\d+|box\s+\d+\s*(boosters?|packs?))\b",
    re.IGNORECASE,
)
_DECK_PATTERNS = re.compile(
    r"\b(deck\s+(commander|estrutural|tem[aá]tico)|starter\s+deck|structure\s+deck|baralho\s+pronto)\b",
    re.IGNORECASE,
)
_SINGLE_PACK_PATTERNS = re.compile(
    r"\b(blister|booster\s+avulso|sleeve\s+pack|triple\s+pack|quad\s+pack|mini\s+tin|lata)\b",
    re.IGNORECASE,
)

_COUNT_PATTERN = re.compile(
    r"(?<![-#A-Za-z0-9])(\d{1,3})\s*(?!booster\s+box\b)(boosters?|pacotes?|packs?|sleeves?|protetores?|cartas?|unidades?|un\.?)\b",
    re.IGNORECASE,
)

_NOISE_PATTERN = re.compile(
    r"\b(promo[cç][aã]o|frete\s+gr[aá]tis|envio\s+imediato|pronta\s+entrega|original\s+lacrado|lacrado\s+original|super\s+oferta|imperd[ií]vel|nf-?e)\b[!.]*",
    re.IGNORECASE,
)


def detect_game(text: str, hint: Optional[GameKey] = None) -> Optional[GameKey]:
    """Identify the TCG category, prioritizing accessories before game names."""
    if hint:
        return hint
    if _ACCESSORY_PATTERNS.search(text):
        return "accessories"
    if _POKEMON_PATTERNS.search(text):
        return "pokemon"
    if _MAGIC_PATTERNS.search(text):
        return "magic"
    if _YUGIOH_PATTERNS.search(text):
        return "yugioh"
    if _ONEPIECE_PATTERNS.search(text):
        return "onepiece"
    return None


def detect_language(text: str, game: GameKey, hint: Optional[LangKey] = None) -> LangKey:
    """Detect product language (`pt-br`, `en`, `jp`) from explicit cues or game defaults."""
    if hint:
        return hint
    if _JP_PATTERNS.search(text):
        return "jp"
    if _PT_PATTERNS.search(text):
        return "pt-br"
    if _EN_PATTERNS.search(text):
        return "en"
    if game in {"onepiece", "accessories", "magic"}:
        return "en"
    return "pt-br"


def detect_product_type(
    text: str,
    game: GameKey,
    hint: Optional[ProductTypeKey] = None,
) -> ProductTypeKey:
    """Classify sealed product format."""
    if hint:
        return hint
    if game == "accessories" or _ACCESSORY_PATTERNS.search(text):
        return "accessory"
    if _ETB_PATTERNS.search(text):
        return "etb"
    if _DECK_PATTERNS.search(text):
        return "deck"
    if _BOX_PATTERNS.search(text):
        return "booster_box"
    if _SINGLE_PACK_PATTERNS.search(text):
        return "single_pack"
    if re.search(r"\bbooster\b", text, re.IGNORECASE):
        return "single_pack"
    return "booster_box"


def extract_unit_count(
    text: str,
    game: GameKey,
    product_type: ProductTypeKey,
    hint: Optional[int] = None,
) -> Optional[int]:
    """Extract booster/card/sleeve count from title or infer reliable standard defaults."""
    if hint and hint > 0:
        return hint

    match = _COUNT_PATTERN.search(text)
    if match:
        qty = int(match.group(1))
        if 1 <= qty <= 500:
            return qty

    if re.search(r"\btriple\s*pack\b", text, re.IGNORECASE):
        return 3
    if re.search(r"\bquad\s*pack\b", text, re.IGNORECASE):
        return 4
    if re.search(r"\b(lata|tin)\b", text, re.IGNORECASE) and product_type == "single_pack":
        return 4

    if product_type == "booster_box":
        if game == "pokemon":
            return 36
        if game == "magic":
            return 36
        if game in {"yugioh", "onepiece"}:
            return 24
    if product_type == "etb":
        return 9
    if product_type == "deck":
        return 100 if game == "magic" else 50
    if product_type == "accessory" and re.search(r"\bsleeves?\b", text, re.IGNORECASE):
        return 100
    if product_type == "single_pack":
        return 1
    return None


def clean_title(raw_title: str, clean_hint: Optional[str] = None) -> str:
    """Strip promotional spam and normalize whitespace in product titles."""
    if clean_hint and clean_hint.strip():
        return re.sub(r"\s+", " ", clean_hint).strip()
    cleaned = _NOISE_PATTERN.sub("", raw_title)
    cleaned = re.sub(r"[!]{2,}", "", cleaned)
    cleaned = re.sub(r"\s+[-|•]\s*$", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -|•")
    return cleaned or raw_title.strip()


def classify_listing(listing: RawListing) -> Optional[ClassifiedOffer]:
    """Classify a RawListing into a structured TCG offer, or None if not TCG."""
    combined = f"{listing.clean_title_hint or ''} {listing.title}".strip()
    game = detect_game(combined, hint=listing.game_hint)
    if game is None:
        return None

    language = detect_language(combined, game=game, hint=listing.language_hint)
    product_type = detect_product_type(combined, game=game, hint=listing.product_type_hint)
    booster_count = extract_unit_count(
        combined,
        game=game,
        product_type=product_type,
        hint=listing.booster_count_hint,
    )

    return ClassifiedOffer(
        game=game,
        language=language,
        product_type=product_type,
        booster_count=booster_count,
        clean_title=clean_title(listing.title, clean_hint=listing.clean_title_hint),
    )
