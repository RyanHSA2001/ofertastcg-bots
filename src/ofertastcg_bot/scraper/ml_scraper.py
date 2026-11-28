"""Mercado Livre Brasil public search scraper without DevCenter OAuth dependency."""

from __future__ import annotations

import logging
import random
import re
import time
from typing import Callable, Iterable
from urllib.parse import quote_plus

from bs4 import BeautifulSoup, Tag
from curl_cffi import requests as curl_requests

from ofertastcg_bot.affiliate.link_builder import clean_ml_product_url
from ofertastcg_bot.config import Settings
from ofertastcg_bot.models import GameKey, RawListing, SellerProfile
from ofertastcg_bot.stores.base import StoreConnector
from ofertastcg_bot.stores.mercadolivre import upgrade_ml_thumbnail

logger = logging.getLogger(__name__)

_MLB_ID_RE = re.compile(r"(MLB-?\d{6,})", re.IGNORECASE)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
]


def build_ml_search_url(query: str) -> str:
    """Convert a search query into a Mercado Livre search URL sorted by relevance/offers."""
    slug = re.sub(r"[^a-z0-9]+", "-", query.strip().lower()).strip("-")
    if slug:
        return f"https://lista.mercadolivre.com.br/{slug}_NoIndex_True"
    return f"https://lista.mercadolivre.com.br/{quote_plus(query)}"


def is_access_gated(final_url: str, status_code: int, html: str) -> bool:
    """Detect whether Mercado Livre gated the request with login verification or CAPTCHA."""
    if status_code in {403, 429}:
        return True
    url_lower = (final_url or "").lower()
    if "account-verification" in url_lower or "validatecaptcha" in url_lower:
        return True
    html_lower = (html or "").lower()
    if "account-verification" in html_lower or "negative_traffic" in html_lower or "opfcaptcha" in html_lower:
        return True
    return False


def _parse_money_amount(container: Tag | None) -> float | None:
    if container is None:
        return None
    fraction = container.select_one(".andes-money-amount__fraction")
    if fraction is None:
        text = re.sub(r"[^\d,]", "", container.get_text(" ", strip=True))
        if not text:
            return None
        return float(text.replace(",", "."))

    whole = re.sub(r"[^\d]", "", fraction.get_text(strip=True))
    if not whole:
        return None
    cents_el = container.select_one(".andes-money-amount__cents")
    cents = re.sub(r"[^\d]", "", cents_el.get_text(strip=True)) if cents_el else "00"
    cents = (cents or "00").ljust(2, "0")[:2]
    return float(f"{int(whole)}.{cents}")


def _extract_prices(card: Tag) -> tuple[float | None, float | None]:
    old_el = card.select_one(".andes-money-amount--previous")
    old_price = _parse_money_amount(old_el)

    current_price: float | None = None
    price_container = card.select_one(".poly-price__current") or card.select_one(".ui-search-price__second-line")
    if price_container:
        current_price = _parse_money_amount(price_container.select_one(".andes-money-amount"))

    if current_price is None:
        for amt in card.select(".andes-money-amount"):
            classes = amt.get("class") or []
            if "andes-money-amount--previous" in classes:
                continue
            parent_classes = (amt.parent.get("class") or []) if amt.parent else []
            if any("installments" in c for c in parent_classes):
                continue
            parsed = _parse_money_amount(amt)
            if parsed is not None:
                current_price = parsed
                break

    if old_price is not None and current_price is not None and old_price <= current_price:
        old_price = None

    return current_price, old_price


def _extract_image(card: Tag) -> str | None:
    for img in card.select("img"):
        for attr in ("data-src", "src", "data-lazy-src"):
            val = (img.get(attr) or "").strip()
            if val.startswith("http") and "mlstatic.com" in val:
                return upgrade_ml_thumbnail(val)
    return None


def _extract_shipping_badge(card: Tag) -> str | None:
    card_text = card.get_text(" ", strip=True).lower()
    if "full" in card_text or card.select_one('[aria-label*="Full" i], .poly-component__shipped-from'):
        if "full" in card_text or card.select_one('svg use[href*="full" i], [aria-label*="Full" i]'):
            return "Full"
    if "frete grátis" in card_text or "frete gratis" in card_text:
        return "Frete grátis"
    return None


def _extract_external_id(url: str) -> str | None:
    match = _MLB_ID_RE.search(url)
    if not match:
        return None
    return match.group(1).upper().replace("-", "")


def parse_ml_search_html(html: str, game_hint: GameKey | None = None) -> list[RawListing]:
    """Parse Mercado Livre search cards into normalized RawListing objects."""
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select(".poly-card, .ui-search-layout__item, .ui-search-result")
    listings: list[RawListing] = []
    seen_ids: set[str] = set()

    for card in cards:
        title_link = (
            card.select_one("a.poly-component__title")
            or card.select_one("a.ui-search-link")
            or card.select_one("a[href*='MLB']")
        )
        if title_link is None:
            continue

        href = (title_link.get("href") or "").strip()
        title = title_link.get_text(" ", strip=True)
        if not href or not title:
            continue

        external_id = _extract_external_id(href)
        if not external_id or external_id in seen_ids:
            continue

        current_price, old_price = _extract_prices(card)
        if current_price is None or current_price <= 0:
            continue

        clean_url = clean_ml_product_url(href)
        image_url = _extract_image(card)
        shipping_badge = _extract_shipping_badge(card)

        seller_el = card.select_one(".poly-component__seller, .ui-search-official-store-label")
        seller_name = seller_el.get_text(" ", strip=True) if seller_el else ""
        seller_name = re.sub(r"^por\s+", "", seller_name, flags=re.IGNORECASE).strip()
        is_official = bool(seller_name and ("oficial" in seller_name.lower() or "loja" in seller_name.lower()))

        seen_ids.add(external_id)
        listings.append(
            RawListing(
                external_id=external_id,
                source_key="ml_scraper",
                store_name="Mercado Livre",
                title=title,
                url=clean_url,
                image_url=image_url,
                current_price=current_price,
                old_price=old_price,
                condition="new",
                shipping_badge=shipping_badge,
                seller=SellerProfile(
                    name=seller_name,
                    is_official_store=is_official,
                    is_fulfillment=(shipping_badge == "Full"),
                ),
                game_hint=game_hint,
            )
        )

    return listings


class MercadoLivreScraperConnector(StoreConnector):
    """Scrapes public Mercado Livre TCG searches using `curl_cffi` (`chrome120`)."""

    source_key = "ml_scraper"
    store_name = "Mercado Livre"

    def __init__(
        self,
        settings: Settings,
        session_factory: Callable[[], object] | None = None,
        delay_range: tuple[float, float] = (2.0, 5.0),
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory or (lambda: curl_requests.Session(impersonate="chrome120"))
        self.delay_range = delay_range
        self.last_fetch_blocked: bool = False
        self.blocked_queries: int = 0

    def _iter_queries(self) -> Iterable[tuple[GameKey, str]]:
        queries_cfg = self.settings.tcg_rules.get("ml_scraper_queries") or self.settings.tcg_rules.get("search_queries") or {}
        for game, queries in queries_cfg.items():
            for q in queries or []:
                yield game, q  # type: ignore[misc]

    def fetch(self) -> list[RawListing]:
        self.last_fetch_blocked = False
        self.blocked_queries = 0

        seen: dict[str, RawListing] = {}
        consecutive_blocks = 0
        session = self.session_factory()

        try:
            for idx, (game_hint, query) in enumerate(self._iter_queries()):
                if idx > 0 and self.delay_range[1] > 0:
                    time.sleep(random.uniform(*self.delay_range))

                url = build_ml_search_url(query)
                headers = {
                    "User-Agent": random.choice(USER_AGENTS),
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
                    "Referer": "https://www.mercadolivre.com.br/",
                }

                try:
                    resp = session.get(url, headers=headers, timeout=20, allow_redirects=True)
                except Exception as exc:
                    logger.warning("[ml_scraper] Erro de rede ao buscar '%s': %s", query, exc)
                    continue

                html = getattr(resp, "text", "") or ""
                final_url = str(getattr(resp, "url", url))
                status_code = int(getattr(resp, "status_code", 0))

                if is_access_gated(final_url, status_code, html):
                    self.blocked_queries += 1
                    consecutive_blocks += 1
                    logger.warning(
                        "[ml_scraper] Mercado Livre bloqueou/exigiu verificação para '%s' (HTTP %s -> %s).",
                        query,
                        status_code,
                        final_url,
                    )
                    if consecutive_blocks >= 2:
                        self.last_fetch_blocked = True
                        logger.warning(
                            "[ml_scraper] Bloqueio consecutivo detectado; encerrando rodada sem tentar contorno."
                        )
                        break
                    continue

                consecutive_blocks = 0
                parsed = parse_ml_search_html(html, game_hint=game_hint)
                logger.info("[ml_scraper] Query '%s' -> %d anúncios extraídos.", query, len(parsed))
                for item in parsed:
                    if item.external_id not in seen:
                        seen[item.external_id] = item
        finally:
            close_fn = getattr(session, "close", None)
            if callable(close_fn):
                close_fn()

        if self.blocked_queries > 0 and not seen:
            self.last_fetch_blocked = True

        return list(seen.values())
