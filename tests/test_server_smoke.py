"""Smoke test: server module imports and registers expected tools."""
from __future__ import annotations

import asyncio

import dns_mcp.server as srv


def test_server_module_imports():
    assert srv.mcp.name == "dns-mcp"


def test_all_expected_tools_registered():
    tools = asyncio.run(srv.mcp.list_tools())
    names = {t.name for t in tools}
    expected = {
        "list_records",
        "add_record",
        "update_record",
        "delete_record",
        "set_records",
    }
    missing = expected - names
    assert not missing, f"Missing tools: {missing}"


def test_tool_returns_error_when_creds_missing(monkeypatch):
    monkeypatch.delenv("ALIYUN_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("ALIBABA_CLOUD_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("ALIYUN_ACCESS_KEY_SECRET", raising=False)
    monkeypatch.delenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET", raising=False)
    # Tools must return a structured error to the MCP client rather than raising,
    # so the @mcp.tool decorator leaves the function callable and we invoke it directly.
    out = srv.list_records(domain="example.com")
    assert out["ok"] is False
    assert "AccessKey" in out["error"]["message"]
