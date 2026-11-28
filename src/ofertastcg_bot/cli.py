"""Command-line interface for running OfertasTCG bot connectors."""

from __future__ import annotations

import argparse
import logging
import sys
import time

from ofertastcg_bot.config import Settings, load_settings
from ofertastcg_bot.pipeline import deactivate_source, run_connector
from ofertastcg_bot.stores.base import StoreConnector
from ofertastcg_bot.stores.curated import CuratedConnector
from ofertastcg_bot.stores.mercadolivre import MercadoLivreConnector
from ofertastcg_bot.stores.shopee import ShopeeAffiliateConnector
from ofertastcg_bot.sync.api_client import OfertasApiClient
from ofertastcg_bot.sync.state_store import StateStore

logger = logging.getLogger(__name__)


def _build_connectors(
    store_arg: str,
    settings: Settings,
    state_store: StateStore,
) -> list[StoreConnector]:
    available: dict[str, tuple[bool, StoreConnector]] = {
        "curated": (settings.enable_curated, CuratedConnector(settings)),
        "mercadolivre": (settings.enable_mercadolivre, MercadoLivreConnector(settings, state_store)),
        "shopee": (settings.enable_shopee, ShopeeAffiliateConnector(settings)),
    }

    if store_arg != "all":
        return [available[store_arg][1]]

    return [connector for enabled, connector in available.values() if enabled]


def run_once(
    store_arg: str,
    dry_run: bool,
    settings: Settings,
) -> int:
    state_store = StateStore(settings.bot_state_db)
    connectors = _build_connectors(store_arg, settings, state_store)
    if not connectors:
        logger.warning("Nenhum conector habilitado para execução (--store=%s).", store_arg)
        return 0

    api_client = None if dry_run else OfertasApiClient(settings.api_base_url, settings.bot_api_key)
    had_errors = False

    for connector in connectors:
        try:
            summary = run_connector(
                connector=connector,
                settings=settings,
                state_store=state_store,
                api_client=api_client,
                dry_run=dry_run,
            )
            logger.info(
                "[%s] fetched=%d accepted=%d rejected=%d created=%d updated=%d deactivated=%d dry_run=%s",
                summary.source_key,
                summary.fetched,
                summary.accepted,
                summary.rejected,
                summary.created,
                summary.updated,
                summary.deactivated,
                summary.dry_run,
            )
            if summary.rejection_reasons:
                logger.info("[%s] motivos de rejeição: %s", summary.source_key, summary.rejection_reasons)
        except Exception as exc:
            had_errors = True
            logger.exception("Falha ao executar conector '%s': %s", connector.source_key, exc)

    return 1 if had_errors else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OfertasTCG Bot Runner")
    parser.add_argument(
        "--store",
        choices=["all", "curated", "mercadolivre", "shopee"],
        default="all",
        help="Conector específico para executar (padrão: all habilitados no .env).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Classifica e valida ofertas sem enviar para a API.",
    )
    parser.add_argument(
        "--deactivate-source",
        choices=["curated", "mercadolivre", "shopee"],
        help="Desativa todas as ofertas ativas rastreadas de uma fonte específica.",
    )
    parser.add_argument(
        "--daemon",
        action="store_true",
        help="Executa continuamente no intervalo definido.",
    )
    parser.add_argument(
        "--interval-minutes",
        type=int,
        default=30,
        help="Intervalo em minutos no modo --daemon (padrão: 30).",
    )
    args = parser.parse_args(argv)

    settings = load_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    if args.deactivate_source:
        state_store = StateStore(settings.bot_state_db)
        api_client = OfertasApiClient(settings.api_base_url, settings.bot_api_key)
        count = deactivate_source(args.deactivate_source, state_store, api_client)
        logger.info("Desativadas %d ofertas da fonte '%s'.", count, args.deactivate_source)
        return 0

    if not args.daemon:
        return run_once(args.store, args.dry_run, settings)

    interval_sec = max(60, args.interval_minutes * 60)
    logger.info("Iniciando daemon do OfertasTCG a cada %d min...", args.interval_minutes)
    while True:
        run_once(args.store, args.dry_run, settings)
        time.sleep(interval_sec)


if __name__ == "__main__":
    sys.exit(main())
