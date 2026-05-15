"""Provider interface — implement this to add a new DNS backend."""
from __future__ import annotations

from typing import Protocol


class DNSProvider(Protocol):
    """Minimum surface a DNS provider needs to expose."""

    name: str

    def list_records(
        self, domain: str, rr_keyword: str | None = None, page_size: int = 100
    ) -> list[dict]: ...

    def add_record(
        self, domain: str, rr: str, rtype: str, value: str, ttl: int = 600
    ) -> dict: ...

    def update_record(
        self,
        record_id: str,
        rr: str,
        rtype: str,
        value: str,
        ttl: int = 600,
    ) -> dict: ...

    def delete_record(self, record_id: str) -> dict: ...
