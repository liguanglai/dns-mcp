"""Aliyun DNS (alidns) provider — raw AK signing, no IMS/OAuth detour.

Implements the RPC-style v2015-01-09 API with HMAC-SHA1 signing as documented at
https://www.alibabacloud.com/help/en/dns/api-alidns-2015-01-09-overview
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any


class AliyunDNSError(RuntimeError):
    """Raised when the alidns API returns a non-2xx response."""

    def __init__(self, code: str, message: str, request_id: str = ""):
        super().__init__(f"{code}: {message} (RequestId={request_id})")
        self.code = code
        self.message = message
        self.request_id = request_id


class AliyunProvider:
    """Talks to alidns directly with an AccessKey ID + Secret.

    Only DNS permissions needed (alidns:Describe*, alidns:AddDomainRecord,
    alidns:UpdateDomainRecord, alidns:DeleteDomainRecord). Does NOT call IMS, so
    a least-privilege AK is enough.
    """

    name = "aliyun"
    ENDPOINT = "https://alidns.aliyuncs.com/"
    API_VERSION = "2015-01-09"

    def __init__(
        self,
        access_key_id: str | None = None,
        access_key_secret: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        ak = access_key_id or os.environ.get("ALIYUN_ACCESS_KEY_ID") or os.environ.get(
            "ALIBABA_CLOUD_ACCESS_KEY_ID"
        )
        sk = access_key_secret or os.environ.get(
            "ALIYUN_ACCESS_KEY_SECRET"
        ) or os.environ.get("ALIBABA_CLOUD_ACCESS_KEY_SECRET")
        if not ak or not sk:
            raise RuntimeError(
                "Aliyun AccessKey not configured. Set ALIYUN_ACCESS_KEY_ID + "
                "ALIYUN_ACCESS_KEY_SECRET (or ALIBABA_CLOUD_* equivalents)."
            )
        self._ak = ak
        self._sk = sk
        self._timeout = timeout

    @staticmethod
    def _percent_encode(value: str) -> str:
        """Aliyun's percent-encoding: RFC 3986 with + → %20, * → %2A, %7E → ~."""
        return urllib.parse.quote(str(value), safe="-_.~")

    def _sign(self, params: dict[str, Any]) -> str:
        canonical = "&".join(
            f"{self._percent_encode(k)}={self._percent_encode(v)}"
            for k, v in sorted(params.items())
        )
        to_sign = "GET&%2F&" + self._percent_encode(canonical)
        mac = hmac.new(
            (self._sk + "&").encode("utf-8"),
            to_sign.encode("utf-8"),
            hashlib.sha1,
        ).digest()
        return base64.b64encode(mac).decode("ascii")

    def _call(self, action: str, **biz_params: Any) -> dict[str, Any]:
        params: dict[str, Any] = {
            "Format": "JSON",
            "Version": self.API_VERSION,
            "AccessKeyId": self._ak,
            "SignatureMethod": "HMAC-SHA1",
            "Timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "SignatureVersion": "1.0",
            "SignatureNonce": uuid.uuid4().hex,
            "Action": action,
        }
        for k, v in biz_params.items():
            if v is None:
                continue
            params[k] = v
        params["Signature"] = self._sign(params)
        url = self.ENDPOINT + "?" + urllib.parse.urlencode(params)
        try:
            with urllib.request.urlopen(url, timeout=self._timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            try:
                detail = json.loads(err.read().decode("utf-8"))
            except Exception:
                detail = {}
            raise AliyunDNSError(
                code=detail.get("Code", f"HTTP{err.code}"),
                message=detail.get("Message", str(err)),
                request_id=detail.get("RequestId", ""),
            ) from err
        return body

    def list_records(
        self, domain: str, rr_keyword: str | None = None, page_size: int = 100
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        page = 1
        while True:
            res = self._call(
                "DescribeDomainRecords",
                DomainName=domain,
                RRKeyWord=rr_keyword,
                PageNumber=page,
                PageSize=min(page_size, 500),
            )
            recs = res.get("DomainRecords", {}).get("Record", [])
            out.extend(recs)
            total = res.get("TotalCount", len(out))
            if len(out) >= total or not recs:
                break
            page += 1
        return out

    def add_record(
        self, domain: str, rr: str, rtype: str, value: str, ttl: int = 600
    ) -> dict[str, Any]:
        return self._call(
            "AddDomainRecord",
            DomainName=domain,
            RR=rr,
            Type=rtype,
            Value=value,
            TTL=ttl,
        )

    def update_record(
        self,
        record_id: str,
        rr: str,
        rtype: str,
        value: str,
        ttl: int = 600,
    ) -> dict[str, Any]:
        return self._call(
            "UpdateDomainRecord",
            RecordId=record_id,
            RR=rr,
            Type=rtype,
            Value=value,
            TTL=ttl,
        )

    def delete_record(self, record_id: str) -> dict[str, Any]:
        return self._call("DeleteDomainRecord", RecordId=record_id)
