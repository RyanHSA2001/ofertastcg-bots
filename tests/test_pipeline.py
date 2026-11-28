from pathlib import Path

from ofertastcg_bot.config import load_settings
from ofertastcg_bot.models import IngestItem, RawListing, SellerProfile
from ofertastcg_bot.pipeline import run_connector
from ofertastcg_bot.stores.base import StoreConnector
from ofertastcg_bot.stores.curated import CuratedConnector
from ofertastcg_bot.sync.state_store import StateStore


class _FakeConnector(StoreConnector):
    source_key = "fake"
    store_name = "Mercado Livre"

    def __init__(self, items: list[RawListing]) -> None:
        self._items = items

    def fetch(self) -> list[RawListing]:
        return self._items


class _FakeApiClient:
    def __init__(self) -> None:
        self.ingested: list[IngestItem] = []
        self.deactivated: list[tuple[str | None, list[str]]] = []

    def ingest_offers(self, items: list[IngestItem]) -> dict[str, int]:
        self.ingested.extend(items)
        return {"created": len(items), "updated": 0, "history_recorded": len(items)}

    def deactivate_offers(self, external_ids: list[str], store_name: str | None = None) -> int:
        self.deactivated.append((store_name, external_ids))
        return len(external_ids)


def test_curated_catalog_passes_all_filters_cleanly(tmp_path: Path) -> None:
    settings = load_settings(Path(__file__).resolve().parents[1])
    state_store = StateStore(tmp_path / "state.db")
    connector = CuratedConnector(settings)

    summary = run_connector(connector, settings, state_store, dry_run=True)
    assert summary.fetched >= 12
    assert summary.accepted == summary.fetched
    assert summary.rejected == 0

    for item in connector.fetch():
        assert "/dp/" in item.url or "/p/MLB" in item.url or "produto.mercadolivre.com.br/MLB" in item.url
        assert item.image_url and item.image_url.startswith("https://")


def test_pipeline_filters_junk_and_deactivates_stale_offers(tmp_path: Path) -> None:
    settings = load_settings(Path(__file__).resolve().parents[1])
    state_store = StateStore(tmp_path / "state.db")
    api_client = _FakeApiClient()

    valid = RawListing(
        external_id="MLB-VALID",
        source_key="fake",
        store_name="Mercado Livre",
        title="Copag Pokémon TCG Escarlate e Violeta Booster Box 36 Boosters PT-BR",
        url="https://www.mercadolivre.com.br/p/MLB-VALID",
        current_price=289.9,
        old_price=399.9,
        shipping_badge="Full",
        seller=SellerProfile(name="Copag", is_official_store=True),
    )
    junk = RawListing(
        external_id="MLB-JUNK",
        source_key="fake",
        store_name="Mercado Livre",
        title="Lote de 100 cartas Pokémon aleatórias",
        url="https://www.mercadolivre.com.br/p/MLB-JUNK",
        current_price=29.9,
        old_price=49.9,
        seller=SellerProfile(name="Copag", is_official_store=True),
    )

    first = run_connector(_FakeConnector([valid, junk]), settings, state_store, api_client=api_client)
    assert first.accepted == 1
    assert first.rejected == 1
    assert len(api_client.ingested) == 1
    assert api_client.ingested[0].external_id == "MLB-VALID"
    assert api_client.deactivated == []

    # Second run drops MLB-VALID -> must trigger deactivation
    second = run_connector(_FakeConnector([]), settings, state_store, api_client=api_client)
    assert second.accepted == 0
    assert second.deactivated == 1
    assert api_client.deactivated == [("Mercado Livre", ["MLB-VALID"])]
