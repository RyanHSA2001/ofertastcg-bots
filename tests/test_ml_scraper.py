from pathlib import Path

from ofertastcg_bot.affiliate.link_builder import build_ml_affiliate_url
from ofertastcg_bot.classifier.normalizer import normalize_offer
from ofertastcg_bot.classifier.tcg_classifier import classify_listing
from ofertastcg_bot.config import Settings, load_settings
from ofertastcg_bot.models import IngestItem, RawListing, SellerProfile
from ofertastcg_bot.pipeline import process_listings, run_connector
from ofertastcg_bot.scraper.ml_scraper import is_access_gated, parse_ml_search_html
from ofertastcg_bot.stores.base import StoreConnector
from ofertastcg_bot.sync.state_store import StateStore

SAMPLE_ML_HTML = """
<html><body>
  <ol class="ui-search-layout">
    <li class="ui-search-layout__item">
      <div class="poly-card">
        <img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=="
             data-src="http://http2.mlstatic.com/D_NQ_NP_2X_999111-MLB77788899900-I.jpg" />
        <a class="poly-component__title"
           href="https://produto.mercadolivre.com.br/MLB-3876543210-booster-box-pokemon-forcas-temporais-36-boosters-_JM?pdp_filters=category:MLB123#polycard_client=search-nordic">
           Copag Pokémon TCG Escarlate e Violeta Forças Temporais Booster Box 36 Boosters PT-BR
        </a>
        <span class="poly-component__seller">por Copag Oficial</span>
        <s class="andes-money-amount andes-money-amount--previous">
          <span class="andes-money-amount__fraction">399</span>
          <span class="andes-money-amount__cents">90</span>
        </s>
        <div class="poly-price__current">
          <span class="andes-money-amount">
            <span class="andes-money-amount__fraction">299</span>
            <span class="andes-money-amount__cents">90</span>
          </span>
        </div>
        <span class="poly-component__shipped-from">Enviado pelo Full</span>
      </div>
    </li>
    <li class="ui-search-layout__item">
      <div class="poly-card">
        <img src="https://http2.mlstatic.com/D_NQ_NP_2X_111222-MLB77788899901-I.webp" />
        <a class="poly-component__title"
           href="https://www.mercadolivre.com.br/lote-50-cartas-pokemon-douradas/p/MLB987654321">
           Lote 50 Cartas Pokémon Dourada Sem Repetidas
        </a>
        <div class="poly-price__current">
          <span class="andes-money-amount">
            <span class="andes-money-amount__fraction">35</span>
            <span class="andes-money-amount__cents">00</span>
          </span>
        </div>
      </div>
    </li>
  </ol>
</body></html>
"""


def _settings(**overrides) -> Settings:
    base = load_settings(Path(__file__).resolve().parents[1])
    data = base.model_dump()
    data.update(overrides)
    return Settings(**data)


def test_build_ml_affiliate_url_strips_tracking_and_applies_tag() -> None:
    dirty = (
        "https://produto.mercadolivre.com.br/MLB-3876543210-booster-box-_JM"
        "?pdp_filters=category:MLB1&tracking_id=old#polycard_client=search-nordic"
    )
    out = build_ml_affiliate_url(dirty, tag="antonioryan20230802183657")
    assert out == "https://produto.mercadolivre.com.br/MLB-3876543210-booster-box-_JM?matt_word=antonioryan20230802183657"
    assert "polycard_client" not in out
    assert "tracking_id" not in out

    with_tool = build_ml_affiliate_url(dirty, tag="antonioryan20230802183657", matt_tool="998877")
    assert "matt_tool=998877" in with_tool
    assert "matt_word=antonioryan20230802183657" in with_tool


def test_parse_ml_search_html_extracts_clean_listings_and_highres_images() -> None:
    items = parse_ml_search_html(SAMPLE_ML_HTML, game_hint="pokemon")
    assert len(items) == 2

    first = items[0]
    assert first.external_id == "MLB3876543210"
    assert first.current_price == 299.90
    assert first.old_price == 399.90
    assert first.shipping_badge == "Full"
    assert first.url == "https://produto.mercadolivre.com.br/MLB-3876543210-booster-box-pokemon-forcas-temporais-36-boosters-_JM"
    assert first.image_url == "https://http2.mlstatic.com/D_NQ_NP_2X_999111-MLB77788899900-O.jpg"


def test_is_access_gated_detects_verification_and_captcha() -> None:
    assert is_access_gated("https://www.mercadolivre.com.br/gz/account-verification", 200, "<html></html>")
    assert is_access_gated("https://lista.mercadolivre.com.br/x", 403, "")
    assert is_access_gated("https://lista.mercadolivre.com.br/x", 200, "<div id='opfcaptcha'></div>")
    assert not is_access_gated("https://lista.mercadolivre.com.br/pokemon", 200, SAMPLE_ML_HTML)


def test_ml_scraper_real_deal_opportunity_and_counterfeit_filters() -> None:
    s = _settings(ml_affiliate_tag="antonioryan20230802183657", ml_affiliate_matt_word="antonioryan20230802183657")

    # 1) >= 15% OFF -> approved + affiliate URL attached
    deal_15 = RawListing(
        external_id="MLB1",
        source_key="ml_scraper",
        store_name="Mercado Livre",
        title="Copag Pokémon TCG Forças Temporais Booster Box 36 Boosters PT-BR",
        url="https://produto.mercadolivre.com.br/MLB-1-box-_JM",
        current_price=320.0,
        old_price=400.0,
        shipping_badge="Full",
        seller=SellerProfile(name="Copag", is_official_store=True),
    )

    # 2) No old_price, but Pokémon PT-BR <= R$ 11.50/booster (36 * 10 = R$ 360) -> approved
    opportunity_unit = RawListing(
        external_id="MLB2",
        source_key="ml_scraper",
        store_name="Mercado Livre",
        title="Copag Pokémon TCG Amigos de Jornada Booster Box 36 Boosters PT-BR",
        url="https://produto.mercadolivre.com.br/MLB-2-box-_JM",
        current_price=360.0,
        old_price=None,
        shipping_badge="Frete grátis",
    )

    # 3) No old_price AND > R$ 11.50/booster (R$ 490 / 36 = 13.61) -> rejected
    no_deal = RawListing(
        external_id="MLB3",
        source_key="ml_scraper",
        store_name="Mercado Livre",
        title="Copag Pokémon TCG Booster Box 36 Boosters PT-BR",
        url="https://produto.mercadolivre.com.br/MLB-3-box-_JM",
        current_price=490.0,
        old_price=None,
    )

    # 4) Suspiciously cheap Booster Box (< R$ 120) -> rejected
    fake_low = RawListing(
        external_id="MLB4",
        source_key="ml_scraper",
        store_name="Mercado Livre",
        title="Booster Box Pokémon TCG 36 Boosters Lacrado",
        url="https://produto.mercadolivre.com.br/MLB-4-fake-_JM",
        current_price=89.90,
        old_price=199.90,
    )

    # 5) Counterfeit keywords ("dourada", "sem repetidas") -> rejected
    gold_fake = RawListing(
        external_id="MLB5",
        source_key="ml_scraper",
        store_name="Mercado Livre",
        title="Cartas Pokémon Dourada Sem Repetidas 50 cartas",
        url="https://produto.mercadolivre.com.br/MLB-5-gold-_JM",
        current_price=39.90,
        old_price=79.90,
    )

    accepted, reasons = process_listings([deal_15, opportunity_unit, no_deal, fake_low, gold_fake], s)
    assert [a.external_id for a in accepted] == ["MLB1", "MLB2"]
    assert all("matt_word=antonioryan20230802183657" in a.affiliate_url for a in accepted)
    assert any(r.startswith("no_real_discount_or_opportunity:") for r in reasons)
    assert any(r.startswith("suspicious_low_price:booster_box:") for r in reasons)
    assert any(r.startswith("anti_junk:") for r in reasons)


def test_normalizer_deterministic_fallback_without_llm_key() -> None:
    s = _settings(llm_api_key="")
    raw = RawListing(
        external_id="MLB99",
        source_key="ml_scraper",
        store_name="Mercado Livre",
        title="PROMOÇÃO!!! Pokémon TCG Triple Pack Copag Frete Grátis",
        url="https://produto.mercadolivre.com.br/MLB-99-_JM",
        current_price=39.90,
        old_price=49.90,
    )
    classified = classify_listing(raw)
    assert classified is not None
    assert classified.booster_count == 3
    normalized = normalize_offer(raw, classified, s)
    assert normalized == classified


def test_blocked_scraper_does_not_deactivate_existing_offers(tmp_path: Path) -> None:
    s = _settings()
    state_store = StateStore(tmp_path / "state.db")
    state_store.replace_active_ids("ml_scraper", [("Mercado Livre", "MLB-KEEP-ACTIVE")])

    class _BlockedConnector(StoreConnector):
        source_key = "ml_scraper"
        store_name = "Mercado Livre"
        last_fetch_blocked = True

        def fetch(self) -> list[RawListing]:
            return []

    class _SpyApi:
        def __init__(self) -> None:
            self.deactivated_calls = 0

        def ingest_offers(self, items: list[IngestItem]) -> dict[str, int]:
            return {"created": 0, "updated": 0, "history_recorded": 0}

        def deactivate_offers(self, external_ids: list[str], store_name: str | None = None) -> int:
            self.deactivated_calls += 1
            return len(external_ids)

    spy = _SpyApi()
    summary = run_connector(_BlockedConnector(), s, state_store, api_client=spy)
    assert summary.blocked is True
    assert summary.deactivated == 0
    assert spy.deactivated_calls == 0
    assert state_store.get_active_ids("ml_scraper") == {"Mercado Livre": {"MLB-KEEP-ACTIVE"}}
