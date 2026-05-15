"""dns-mcp — multi-provider DNS MCP server.

Currently exposes Aliyun (alidns) tools. New providers plug in by implementing
``DNSProvider`` in ``providers/``.

Usage:
    ALIYUN_ACCESS_KEY_ID=...
    ALIYUN_ACCESS_KEY_SECRET=...
    uvx dns-mcp   # stdio MCP server
"""
from __future__ import annotations

import os
import sys
from typing import Any

from mcp.server.fastmcp import FastMCP

from .providers.aliyun import AliyunDNSError, AliyunProvider


mcp = FastMCP("dns-mcp")


def _aliyun() -> AliyunProvider:
    """Lazily build an Aliyun client so missing env vars fail per-tool, not at import."""
    return AliyunProvider()


def _fmt_error(err: Exception) -> dict[str, Any]:
    if isinstance(err, AliyunDNSError):
        return {
            "ok": False,
            "error": {"code": err.code, "message": err.message, "request_id": err.request_id},
        }
    return {"ok": False, "error": {"code": "ClientError", "message": str(err)}}


@mcp.tool()
def list_records(domain: str, rr_keyword: str | None = None) -> dict[str, Any]:
    """List DNS records for ``domain`` on Aliyun.

    Args:
        domain: Apex domain, e.g. ``example.com``.
        rr_keyword: Optional substring filter on the RR (sub-domain) field.

    Returns:
        ``{"ok": True, "records": [{"RecordId", "RR", "Type", "Value", "TTL", "Status", ...}]}``
    """
    try:
        recs = _aliyun().list_records(domain, rr_keyword=rr_keyword)
        return {"ok": True, "domain": domain, "count": len(recs), "records": recs}
    except Exception as err:  # noqa: BLE001
        return _fmt_error(err)


@mcp.tool()
def add_record(
    domain: str,
    rr: str,
    type: str,
    value: str,
    ttl: int = 600,
) -> dict[str, Any]:
    """Add a new DNS record on Aliyun.

    Args:
        domain: Apex domain, e.g. ``example.com``.
        rr: Sub-domain / host part. Use ``@`` for apex.
        type: Record type. ``A``, ``AAAA``, ``CNAME``, ``TXT``, ``MX``, etc.
        value: Record value (IP for A, hostname for CNAME, ...).
        ttl: TTL in seconds. Default 600.

    Returns:
        ``{"ok": True, "record_id": "...", "raw": {...}}``
    """
    try:
        res = _aliyun().add_record(domain, rr, type, value, ttl=ttl)
        return {"ok": True, "record_id": res.get("RecordId"), "raw": res}
    except Exception as err:  # noqa: BLE001
        return _fmt_error(err)


@mcp.tool()
def update_record(
    record_id: str,
    rr: str,
    type: str,
    value: str,
    ttl: int = 600,
) -> dict[str, Any]:
    """Update an existing DNS record on Aliyun.

    Args:
        record_id: ``RecordId`` returned by ``list_records`` / ``add_record``.
        rr: Sub-domain / host. Must be re-supplied even if unchanged.
        type: Record type. Must be re-supplied even if unchanged.
        value: New record value.
        ttl: TTL in seconds. Default 600.

    Returns:
        ``{"ok": True, "record_id": "...", "raw": {...}}``
    """
    try:
        res = _aliyun().update_record(record_id, rr, type, value, ttl=ttl)
        return {"ok": True, "record_id": res.get("RecordId"), "raw": res}
    except Exception as err:  # noqa: BLE001
        return _fmt_error(err)


@mcp.tool()
def delete_record(record_id: str) -> dict[str, Any]:
    """Delete a DNS record on Aliyun.

    Args:
        record_id: ``RecordId`` to delete.

    Returns:
        ``{"ok": True, "record_id": "...", "raw": {...}}``
    """
    try:
        res = _aliyun().delete_record(record_id)
        return {"ok": True, "record_id": res.get("RecordId"), "raw": res}
    except Exception as err:  # noqa: BLE001
        return _fmt_error(err)


@mcp.tool()
def set_records(
    domain: str,
    subdomains: list[str],
    value: str,
    type: str = "A",
    ttl: int = 600,
) -> dict[str, Any]:
    """Batch-set the value of one or more existing records under ``domain``.

    For each entry in ``subdomains``, look up the existing record with matching
    RR + type and update its value to ``value``. Records that don't yet exist are
    reported as ``missing`` — they are NOT auto-created (use ``add_record`` for that,
    so the caller stays explicit about creation).

    Args:
        domain: Apex domain, e.g. ``qdmbjy.com``.
        subdomains: List of RR names. Use ``@`` for apex. Example: ``["ai", "aimp"]``.
        value: Target value (IP for A, hostname for CNAME).
        type: Record type. Default ``A``.
        ttl: TTL in seconds. Default 600.

    Returns:
        ``{"ok": True, "updated": [...], "unchanged": [...], "missing": [...]}``
    """
    try:
        provider = _aliyun()
        existing = {(r["RR"], r["Type"]): r for r in provider.list_records(domain)}
        updated, unchanged, missing, errors = [], [], [], []
        for rr in subdomains:
            key = (rr, type)
            rec = existing.get(key)
            if rec is None:
                missing.append(rr)
                continue
            if rec.get("Value") == value:
                unchanged.append({"rr": rr, "record_id": rec["RecordId"], "value": value})
                continue
            try:
                res = provider.update_record(
                    record_id=rec["RecordId"],
                    rr=rr,
                    rtype=type,
                    value=value,
                    ttl=ttl,
                )
                updated.append(
                    {
                        "rr": rr,
                        "record_id": res.get("RecordId", rec["RecordId"]),
                        "old_value": rec.get("Value"),
                        "new_value": value,
                    }
                )
            except Exception as err:  # noqa: BLE001
                errors.append({"rr": rr, "error": str(err)})
        return {
            "ok": not errors,
            "domain": domain,
            "updated": updated,
            "unchanged": unchanged,
            "missing": missing,
            "errors": errors,
        }
    except Exception as err:  # noqa: BLE001
        return _fmt_error(err)


def main() -> None:
    """Console entry point — starts the MCP server over stdio."""
    # Fail fast if credentials are missing — the user will see this in MCP startup logs.
    if not (os.environ.get("ALIYUN_ACCESS_KEY_ID") or os.environ.get("ALIBABA_CLOUD_ACCESS_KEY_ID")):
        print(
            "[dns-mcp] WARN: ALIYUN_ACCESS_KEY_ID not set; tools will return errors until configured.",
            file=sys.stderr,
        )
    mcp.run()


if __name__ == "__main__":
    main()
