"""Regression test for the Aliyun RPC HMAC-SHA1 signature.

Reference vector from Aliyun's public RPC signing docs:
https://www.alibabacloud.com/help/en/sdk/product-overview/rpc-mechanism
"""
from __future__ import annotations

from dns_mcp.providers.aliyun import AliyunProvider


def _provider() -> AliyunProvider:
    return AliyunProvider(access_key_id="testid", access_key_secret="testsecret")


def test_percent_encode_special_chars():
    p = _provider()
    # Aliyun's percent-encoding: space -> %20, * -> %2A, ~ stays as ~
    assert p._percent_encode("a b") == "a%20b"
    assert p._percent_encode("a*b") == "a%2Ab"
    assert p._percent_encode("~") == "~"
    assert p._percent_encode("a/b") == "a%2Fb"


def test_signature_matches_aliyun_docs_reference():
    p = _provider()
    params = {
        "AccessKeyId": "testid",
        "Action": "DescribeRegions",
        "Format": "XML",
        "SignatureMethod": "HMAC-SHA1",
        "SignatureNonce": "3ee8c1b8-83d3-44af-a94f-4e0ad82fd6cf",
        "SignatureVersion": "1.0",
        "Timestamp": "2016-02-23T12:46:24Z",
        "Version": "2014-05-26",
    }
    expected = "OLeaidS1JvxuMvnyHOwuJ+uX5qY="
    assert p._sign(params) == expected


def test_provider_requires_credentials(monkeypatch):
    monkeypatch.delenv("ALIYUN_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("ALIBABA_CLOUD_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("ALIYUN_ACCESS_KEY_SECRET", raising=False)
    monkeypatch.delenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET", raising=False)
    try:
        AliyunProvider()
    except RuntimeError as e:
        assert "AccessKey" in str(e)
    else:
        raise AssertionError("Expected RuntimeError when credentials are missing")


def test_provider_picks_up_alibaba_cloud_env(monkeypatch):
    monkeypatch.delenv("ALIYUN_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("ALIYUN_ACCESS_KEY_SECRET", raising=False)
    monkeypatch.setenv("ALIBABA_CLOUD_ACCESS_KEY_ID", "fallback-id")
    monkeypatch.setenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET", "fallback-sec")
    p = AliyunProvider()
    assert p._ak == "fallback-id"
    assert p._sk == "fallback-sec"
