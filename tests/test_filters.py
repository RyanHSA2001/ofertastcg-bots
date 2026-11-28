from pathlib import Path

from ofertastcg_bot.config import load_settings
from ofertastcg_bot.filters.anti_junk import evaluate_anti_junk
from ofertastcg_bot.filters.deal_scorer import evaluate_deal_quality
from ofertastcg_bot.filters.trust_guard import evaluate_seller_trust
from ofertastcg_bot.models import ClassifiedOffer, RawListing, SellerProfile


def _settings():
    return load_settings(Path(__file__).resolve().parents[1])


def test_anti_junk_rejects_random_lots_proxies_and_used() -> None:
    rules = _settings().tcg_rules["anti_junk_patterns"]

    lot = RawListing(
        external_id="1",
        source_key="mercadolivre",
        store_name="Mercado Livre",
        title="Lote de 100 cartas Pokémon aleatórias sem repetidas",
        url="https://example.com/1",
        current_price=39.9,
    )
    assert not evaluate_anti_junk(lot, rules).passed

    proxy = RawListing(
        external_id="2",
        source_key="shopee",
        store_name="Shopee",
        title="Carta Magic Dual Land Proxy Customizada",
        url="https://example.com/2",
        current_price=19.9,
    )
    assert not evaluate_anti_junk(proxy, rules).passed

    used = RawListing(
        external_id="3",
        source_key="mercadolivre",
        store_name="Mercado Livre",
        title="Booster Box Pokémon Lacrado",
        url="https://example.com/3",
        current_price=250.0,
        condition="used",
    )
    assert not evaluate_anti_junk(used, rules).passed


def test_trust_guard_mercadolivre_shopee_and_amazon() -> None:
    trusted = _settings().trusted_sellers

    ml_official = RawListing(
        external_id="MLB1",
        source_key="mercadolivre",
        store_name="Mercado Livre",
        title="Booster Box Pokémon",
        url="https://example.com",
        current_price=289.9,
        seller=SellerProfile(name="Loja Qualquer", is_official_store=True),
    )
    assert evaluate_seller_trust(ml_official, trusted).passed

    ml_platinum_green = RawListing(
        external_id="MLB2",
        source_key="mercadolivre",
        store_name="Mercado Livre",
        title="Booster Box Pokémon",
        url="https://example.com",
        current_price=289.9,
        seller=SellerProfile(name="Loja Boa", power_seller_status="platinum", reputation_level="5_green"),
    )
    assert evaluate_seller_trust(ml_platinum_green, trusted).passed

    ml_untrusted = RawListing(
        external_id="MLB3",
        source_key="mercadolivre",
        store_name="Mercado Livre",
        title="Booster Box Pokémon",
        url="https://example.com",
        current_price=289.9,
        seller=SellerProfile(name="Vendedor Novo", power_seller_status=None, reputation_level="3_yellow"),
    )
    assert not evaluate_seller_trust(ml_untrusted, trusted).passed

    shopee_bad = RawListing(
        external_id="SHP1",
        source_key="shopee",
        store_name="Shopee",
        title="Booster Box Pokémon",
        url="https://example.com",
        current_price=289.9,
        seller=SellerProfile(name="Loja Duvidosa", is_preferred=True, rating=4.2, sales=12),
    )
    assert not evaluate_seller_trust(shopee_bad, trusted).passed

    shopee_mall = RawListing(
        external_id="SHP2",
        source_key="shopee",
        store_name="Shopee",
        title="Booster Box Pokémon",
        url="https://example.com",
        current_price=289.9,
        seller=SellerProfile(name="Copag", is_official_store=True, rating=4.9, sales=1000),
    )
    assert evaluate_seller_trust(shopee_mall, trusted).passed

    amz_3p = RawListing(
        external_id="B001",
        source_key="amazon",
        store_name="Amazon",
        title="Booster Box Pokémon",
        url="https://example.com",
        current_price=289.9,
        seller=SellerProfile(name="Terceiro Sem Prime", sold_by_amazon=False, is_fba_prime=False),
    )
    assert not evaluate_seller_trust(amz_3p, trusted).passed


def test_deal_scorer_enforces_discount_and_unit_ceiling() -> None:
    rules = _settings().tcg_rules
    classified = ClassifiedOffer(
        game="pokemon",
        language="pt-br",
        product_type="booster_box",
        booster_count=36,
        clean_title="Booster Box Pokémon",
    )

    good = RawListing(
        external_id="OK",
        source_key="curated",
        store_name="Mercado Livre",
        title="Booster Box Pokémon",
        url="https://example.com",
        current_price=289.9,
        old_price=399.9,
    )
    assert evaluate_deal_quality(good, classified, rules).passed

    overpriced = RawListing(
        external_id="HIGH",
        source_key="curated",
        store_name="Mercado Livre",
        title="Booster Box Pokémon",
        url="https://example.com",
        current_price=950.0,
        old_price=1200.0,
    )
    decision = evaluate_deal_quality(overpriced, classified, rules)
    assert not decision.passed
    assert decision.reason.startswith("overpriced_per_unit:")
