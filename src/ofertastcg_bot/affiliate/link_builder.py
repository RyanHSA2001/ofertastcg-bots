"""Converts clean marketplace URLs into affiliate URLs only when configured in `.env`."""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from ofertastcg_bot.config import Settings


def _with_query_params(url: str, extra: dict[str, str]) -> str:
    parsed = urlparse(url)
    params = dict(parse_qsl(parsed.query, keep_blank_values=True))
    params.update(extra)
    return urlunparse(parsed._replace(query=urlencode(params)))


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

    if "mercado livre" in store and settings.ml_affiliate_matt_tool:
        params = {"matt_tool": settings.ml_affiliate_matt_tool}
        if settings.ml_affiliate_matt_word:
            params["matt_word"] = settings.ml_affiliate_matt_word
        return _with_query_params(clean_url, params)

    return clean_url
