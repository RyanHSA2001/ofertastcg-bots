from pathlib import Path

from ofertastcg_bot.affiliate.link_builder import build_affiliate_url
from ofertastcg_bot.config import Settings


def _base_settings(**overrides) -> Settings:
    data = {
        "base_dir": Path("."),
        "api_base_url": "https://ofertastcg.com.br",
        "bot_api_key": "test-key",
        "ml_affiliate_tag": "",
        "ml_affiliate_matt_word": "",
        "bot_state_db": Path("data/test.db"),
    }
    data.update(overrides)
    return Settings(**data)


def test_returns_clean_url_when_no_affiliate_credentials() -> None:
    s = _base_settings()
    ml_url = "https://www.mercadolivre.com.br/produto-p-MLB123"
    amz_url = "https://www.amazon.com.br/dp/B0D9FAGULHAS"

    assert build_affiliate_url("Mercado Livre", ml_url, settings=s) == ml_url
    assert build_affiliate_url("Amazon", amz_url, settings=s) == amz_url


def test_appends_affiliate_params_when_configured() -> None:
    s = _base_settings(
        amazon_associate_tag="ofertastcg-20",
        ml_affiliate_matt_tool="123456",
        ml_affiliate_matt_word="ofertastcg",
    )

    amz = build_affiliate_url("Amazon", "https://www.amazon.com.br/dp/B0D9FAGULHAS", settings=s)
    assert "tag=ofertastcg-20" in amz

    ml = build_affiliate_url("Mercado Livre", "https://www.mercadolivre.com.br/item?foo=bar", settings=s)
    assert "matt_tool=123456" in ml
    assert "matt_word=ofertastcg" in ml
    assert "foo=bar" not in ml


def test_prefers_native_offer_link_from_shopee() -> None:
    s = _base_settings()
    short_link = "https://shope.ee/xyz123"
    assert build_affiliate_url("Shopee", "https://shopee.com.br/product/1/2", offer_link=short_link, settings=s) == short_link
