"""Converts clean marketplace URLs into affiliate URLs when configured in `.env`."""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from ofertastcg_bot.config import Settings


def _with_query_params(url: str, extra: dict[str, str]) -> str:
    parsed = urlparse(url)
    params = dict(parse_qsl(parsed.query, keep_blank_values=True))
    params.update(extra)
    return urlunparse(parsed._replace(query=urlencode(params)))


def clean_ml_product_url(url: str) -> str:
    """Strip tracking fragments (`#polycard_client=...`) and query params from an ML product URL."""
    parsed = urlparse(url.strip())
    return urlunparse((parsed.scheme or "https", parsed.netloc, parsed.path, "", "", ""))


def build_ml_affiliate_url(
    clean_url: str,
    tag: str = "antonioryan20230802183657",
    matt_tool: str = "",
    matt_word: str = "",
) -> str:
    """Strip old tracking params from an ML URL and append configured ML affiliate parameters."""
    base_url = clean_ml_product_url(clean_url)
    effective_word = (matt_word or tag).strip()
    effective_tool = matt_tool.strip()

    params: dict[str, str] = {}
    if effective_tool:
        params["matt_tool"] = effective_tool
    if effective_word:
        params["matt_word"] = effective_word

    if not params:
        return base_url
    return _with_query_params(base_url, params)


def build_affiliate_url(
    store_name: str,
    raw_url: str,
    offer_link: str | None = None,
    settings: Settings | None = None,
) -> str:
    """Return affiliate URL when credentials/tags exist, otherwise clean original URL."""
    if offer_link and offer_link.strip():
        return offer_link.strip()

    clean_url = raw_url.strip()
    if settings is None:
        return clean_url

    store = store_name.strip().lower()

    if "amazon" in store and settings.amazon_associate_tag:
        return _with_query_params(clean_url, {"tag": settings.amazon_associate_tag})

    if "mercado livre" in store:
        if settings.ml_affiliate_matt_tool or settings.ml_affiliate_matt_word or settings.ml_affiliate_tag:
            return build_ml_affiliate_url(
                clean_url=clean_url,
                tag=settings.ml_affiliate_tag,
                matt_tool=settings.ml_affiliate_matt_tool,
                matt_word=settings.ml_affiliate_matt_word,
            )
        return clean_ml_product_url(clean_url)

    return clean_url
