"""End-to-end filtering, classification, normalization, scoring, and sync pipeline."""

from __future__ import annotations

import logging
from collections import Counter

from ofertastcg_bot.affiliate.link_builder import build_affiliate_url
from ofertastcg_bot.classifier.normalizer import normalize_offer
from ofertastcg_bot.classifier.tcg_classifier import classify_listing
from ofertastcg_bot.config import Settings
from ofertastcg_bot.filters.anti_junk import evaluate_anti_junk
from ofertastcg_bot.filters.deal_scorer import evaluate_deal_quality
from ofertastcg_bot.filters.trust_guard import evaluate_seller_trust
from ofertastcg_bot.models import IngestItem, PipelineSummary, RawListing
from ofertastcg_bot.stores.base import StoreConnector
from ofertastcg_bot.sync.api_client import OfertasApiClient
from ofertastcg_bot.sync.state_store import StateStore

logger = logging.getLogger(__name__)


def process_listings(
    listings: list[RawListing],
    settings: Settings,
) -> tuple[list[IngestItem], Counter[str]]:
    """Run anti-junk, trust guard, TCG classifier, normalizer, deal scorer, and link builder."""
    anti_junk_patterns = settings.tcg_rules.get("anti_junk_patterns")
    accepted: list[IngestItem] = []
    reasons: Counter[str] = Counter()

    for listing in listings:
        junk_decision = evaluate_anti_junk(listing, patterns=anti_junk_patterns)
        if not junk_decision.passed:
            reasons[junk_decision.reason] += 1
            logger.debug("Rejeitado (%s): %s [%s]", junk_decision.reason, listing.title, listing.external_id)
            continue

        trust_decision = evaluate_seller_trust(listing, settings.trusted_sellers)
        if not trust_decision.passed:
            reasons[trust_decision.reason] += 1
            logger.debug("Rejeitado (%s): %s [%s]", trust_decision.reason, listing.title, listing.external_id)
            continue

        classified = classify_listing(listing)
        if classified is None:
            reasons["unclassified_non_tcg"] += 1
            logger.debug("Rejeitado (não TCG): %s [%s]", listing.title, listing.external_id)
            continue

        classified = normalize_offer(listing, classified, settings)

        deal_decision = evaluate_deal_quality(listing, classified, settings.tcg_rules)
        if not deal_decision.passed:
            reasons[deal_decision.reason] += 1
            logger.debug("Rejeitado (%s): %s [%s]", deal_decision.reason, listing.title, listing.external_id)
            continue

        final_url = build_affiliate_url(
            store_name=listing.store_name,
            raw_url=listing.url,
            offer_link=listing.offer_link,
            settings=settings,
        )

        old_price = listing.old_price if listing.old_price is not None else listing.current_price
        accepted.append(
            IngestItem(
                external_id=listing.external_id,
                store_name=listing.store_name,
                clean_title=classified.clean_title,
                original_title=listing.title,
                game=classified.game,
                language=classified.language,
                product_type=classified.product_type,
                booster_count=classified.booster_count,
                current_price=round(listing.current_price, 2),
                old_price=round(max(old_price, listing.current_price), 2),
                shipping_badge=listing.shipping_badge,
                affiliate_url=final_url,
                image_url=listing.image_url,
            )
        )

    return accepted, reasons


def _bucket_rejections(reasons: Counter[str]) -> tuple[int, int, int]:
    anti_junk = 0
    no_deal = 0
    untrusted = 0
    for reason, count in reasons.items():
        if reason.startswith(("anti_junk:", "condition_not_new:", "suspicious_low_price:", "unclassified_")):
            anti_junk += count
        elif reason.startswith("untrusted:"):
            untrusted += count
        else:
            no_deal += count
    return anti_junk, no_deal, untrusted


def run_connector(
    connector: StoreConnector,
    settings: Settings,
    state_store: StateStore,
    api_client: OfertasApiClient | None = None,
    dry_run: bool = False,
) -> PipelineSummary:
    """Execute fetch -> filter -> sync -> stale deactivation for a single connector."""
    listings = connector.fetch()
    was_blocked = bool(getattr(connector, "last_fetch_blocked", False))
    accepted, reasons = process_listings(listings, settings)
    anti_junk_cnt, no_deal_cnt, untrusted_cnt = _bucket_rejections(reasons)

    summary = PipelineSummary(
        source_key=connector.source_key,
        store_name=connector.store_name,
        fetched=len(listings),
        accepted=len(accepted),
        rejected=len(listings) - len(accepted),
        filtered_anti_junk=anti_junk_cnt,
        filtered_no_deal=no_deal_cnt,
        filtered_untrusted=untrusted_cnt,
        dry_run=dry_run,
        blocked=was_blocked and len(accepted) == 0,
        rejection_reasons=dict(reasons),
    )

    if dry_run:
        for item in accepted:
            logger.info(
                "[DRY-RUN] APROVADO | %s | %s (%s/%s) | R$ %.2f -> %s",
                item.store_name,
                item.clean_title,
                item.game,
                item.language,
                item.current_price,
                item.affiliate_url,
            )
        return summary

    if api_client is None:
        raise ValueError("api_client é obrigatório quando dry_run=False.")

    if summary.blocked:
        logger.warning(
            "[%s] Coleta bloqueada por verificação/anti-bot; mantendo anúncios ativos sem desativar.",
            connector.source_key,
        )
        return summary

    ingest_stats = api_client.ingest_offers(accepted)
    summary.created = ingest_stats["created"]
    summary.updated = ingest_stats["updated"]

    current_by_store: dict[str, set[str]] = {}
    current_pairs: list[tuple[str, str]] = []
    for item in accepted:
        current_by_store.setdefault(item.store_name, set()).add(item.external_id)
        current_pairs.append((item.store_name, item.external_id))

    previous_by_store = state_store.get_active_ids(connector.source_key)
    deactivated_total = 0
    for store_name, prev_ids in previous_by_store.items():
        stale_ids = sorted(prev_ids - current_by_store.get(store_name, set()))
        if stale_ids:
            deactivated_total += api_client.deactivate_offers(stale_ids, store_name=store_name)

    state_store.replace_active_ids(connector.source_key, current_pairs)
    summary.deactivated = deactivated_total
    return summary


def deactivate_source(
    source_key: str,
    state_store: StateStore,
    api_client: OfertasApiClient,
) -> int:
    """Deactivate every currently tracked offer belonging to `source_key`."""
    previous_by_store = state_store.get_active_ids(source_key)
    total = 0
    for store_name, ids in previous_by_store.items():
        if ids:
            total += api_client.deactivate_offers(sorted(ids), store_name=store_name)
    state_store.clear_source(source_key)
    return total
