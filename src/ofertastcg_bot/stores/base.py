"""Abstract contract for all marketplace connectors."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ofertastcg_bot.models import RawListing


class StoreConnector(ABC):
    """Base interface implemented by every marketplace source."""

    source_key: str
    store_name: str

    @abstractmethod
    def fetch(self) -> list[RawListing]:
        """Collect normalized raw listings from the source."""
