"""HTTP client for OfertasTCG bot ingestion and deactivation endpoints."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from ofertastcg_bot.models import IngestItem

logger = logging.getLogger(__name__)


class OfertasApiClient:
    """Sends vetted offers to `/api/bot/ingest` and `/api/bot/deactivate` with retries."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        client: httpx.Client | None = None,
        max_retries: int = 3,
        batch_size: int = 25,
    ) -> None:
        if not api_key:
            raise ValueError("BOT_API_KEY não configurada.")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.client = client or httpx.Client(timeout=25.0)
        self.max_retries = max_retries
        self.batch_size = batch_size

    def _post_with_retry(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
        }

        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.client.post(url, json=payload, headers=headers)
                if resp.status_code >= 500 and attempt < self.max_retries:
                    logger.warning(
                        "HTTP %s em %s (tentativa %d/%d); tentando novamente...",
                        resp.status_code,
                        path,
                        attempt,
                        self.max_retries,
                    )
                    time.sleep(0.8 * (2 ** (attempt - 1)))
                    continue
                resp.raise_for_status()
                return resp.json()
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    logger.warning(
                        "Erro HTTP em %s (%s) tentativa %d/%d",
                        path,
                        exc,
                        attempt,
                        self.max_retries,
                    )
                    time.sleep(0.8 * (2 ** (attempt - 1)))
                    continue
                raise

        if last_exc:
            raise last_exc
        raise RuntimeError(f"Falha inesperada ao chamar {path}")

    def ingest_offers(self, items: list[IngestItem]) -> dict[str, int]:
        """Batch-ingest offers and aggregate created/updated counts."""
        totals = {"created": 0, "updated": 0, "history_recorded": 0}
        if not items:
            return totals

        for idx in range(0, len(items), self.batch_size):
            chunk = [item.model_dump(exclude_none=True) for item in items[idx : idx + self.batch_size]]
            res = self._post_with_retry("/api/bot/ingest", {"offers": chunk})
            totals["created"] += int(res.get("created", 0))
            totals["updated"] += int(res.get("updated", 0))
            totals["history_recorded"] += int(res.get("history_recorded", 0))

        return totals

    def deactivate_offers(self, external_ids: list[str], store_name: str | None = None) -> int:
        """Mark stale or untrusted offers inactive without erasing price history."""
        if not external_ids:
            return 0
        payload: dict[str, Any] = {"external_ids": external_ids}
        if store_name:
            payload["store_name"] = store_name
        res = self._post_with_retry("/api/bot/deactivate", payload)
        return int(res.get("deactivated_count", 0))
