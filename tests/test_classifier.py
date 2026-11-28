from ofertastcg_bot.classifier.tcg_classifier import classify_listing
from ofertastcg_bot.models import RawListing


def _listing(title: str) -> RawListing:
    return RawListing(
        external_id="TEST-1",
        source_key="mercadolivre",
        store_name="Mercado Livre",
        title=title,
        url="https://example.com/item",
        current_price=100.0,
        old_price=130.0,
    )


def test_classifies_pokemon_pt_br_booster_box() -> None:
    res = classify_listing(
        _listing("PROMOÇÃO!!! Copag Pokémon TCG Escarlate e Violeta Display 36 Boosters PT-BR Frete Grátis")
    )
    assert res is not None
    assert res.game == "pokemon"
    assert res.language == "pt-br"
    assert res.product_type == "booster_box"
    assert res.booster_count == 36
    assert "FRETE GRÁTIS" not in res.clean_title.upper()


def test_classifies_pokemon_jp_and_etb() -> None:
    jp_box = classify_listing(_listing("Pokemon Card Game Terastal Festival ex sv8a Booster Box JP 10 packs"))
    assert jp_box is not None
    assert jp_box.game == "pokemon"
    assert jp_box.language == "jp"
    assert jp_box.product_type == "booster_box"
    assert jp_box.booster_count == 10

    etb = classify_listing(_listing("Elite Trainer Box Pokémon Evoluções Prismáticas Copag"))
    assert etb is not None
    assert etb.product_type == "etb"
    assert etb.booster_count == 9
    assert etb.language == "pt-br"


def test_classifies_magic_yugioh_onepiece_and_accessories() -> None:
    mtg = classify_listing(_listing("Magic: The Gathering Foundations Play Booster Box English"))
    assert mtg is not None
    assert mtg.game == "magic"
    assert mtg.language == "en"
    assert mtg.product_type == "booster_box"
    assert mtg.booster_count == 36

    ygo = classify_listing(_listing("Yu-Gi-Oh! Deck Estrutural Destino dos Dragões Brancos Devir 50 cartas"))
    assert ygo is not None
    assert ygo.game == "yugioh"
    assert ygo.language == "pt-br"
    assert ygo.product_type == "deck"
    assert ygo.booster_count == 50

    op = classify_listing(_listing("One Piece Card Game OP-09 Booster Box 24 boosters English"))
    assert op is not None
    assert op.game == "onepiece"
    assert op.language == "en"
    assert op.product_type == "booster_box"
    assert op.booster_count == 24

    acc = classify_listing(_listing("Sleeves Dragon Shield Matte Black para Pokémon e Magic 100 sleeves"))
    assert acc is not None
    assert acc.game == "accessories"
    assert acc.product_type == "accessory"
    assert acc.booster_count == 100


def test_returns_none_for_non_tcg_product() -> None:
    assert classify_listing(_listing("Fone de ouvido Bluetooth sem fio TWS")) is None
