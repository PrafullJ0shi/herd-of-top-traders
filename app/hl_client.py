"""Async client for Hyperliquid public, read-only endpoints. No keys, no signing."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Optional

import httpx

from . import config
from .rate_limit import Backoff, WeightBucket


class HyperliquidClient:
    def __init__(self) -> None:
        self.bucket = WeightBucket()
        self.backoff = Backoff()
        self._sem = asyncio.Semaphore(config.MAX_CONCURRENCY)
        self._http = httpx.AsyncClient(
            headers={"User-Agent": config.USER_AGENT, "Accept": "application/json"},
            timeout=httpx.Timeout(config.HTTP_TIMEOUT, connect=20.0),
            follow_redirects=True,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "HyperliquidClient":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def _request(self, method: str, url: str, *, weight: int = 0,
                       json_body: Optional[dict[str, Any]] = None) -> httpx.Response:
        last_error: Optional[Exception] = None
        for attempt in range(config.MAX_RETRIES):
            if weight:
                await self.bucket.acquire(weight)
            async with self._sem:
                try:
                    response = await self._http.request(method, url, json=json_body)
                except httpx.HTTPError as exc:
                    last_error = exc
                    await asyncio.sleep(self.backoff.delay(attempt))
                    continue
            if response.status_code in config.RETRY_STATUS:
                last_error = RuntimeError(f"{response.status_code} from {url} (attempt {attempt + 1})")
                retry_after = response.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    await asyncio.sleep(min(float(retry_after), 60.0))
                else:
                    await asyncio.sleep(self.backoff.delay(attempt))
                continue
            if response.status_code >= 400:
                raise RuntimeError(f"{response.status_code} from {url}: {response.text[:300]}")
            return response
        raise RuntimeError(f"exhausted retries for {url}: {last_error}")

    async def fetch_leaderboard(self) -> list[dict[str, Any]]:
        response = await self._request("GET", config.LEADERBOARD_URL)
        data = response.json()
        return data.get("leaderboardRows") or []

    async def info(self, body: dict[str, Any], weight: int) -> Any:
        return (await self._request("POST", config.INFO_URL, weight=weight, json_body=body)).json()

    async def _info_items(self, body: dict[str, Any], base: int, per: int) -> list[Any]:
        """Endpoints that cost a base weight plus one unit per `per` items returned."""
        data = await self.info(body, base)
        items = data if isinstance(data, list) else []
        extra = len(items) // per
        if extra:
            await self.bucket.acquire(min(extra, config.WEIGHT_CAPACITY))
        return items

    async def portfolio(self, address: str) -> Any:
        return await self.info({"type": "portfolio", "user": address}, config.WEIGHT_PORTFOLIO)

    async def clearinghouse_state(self, address: str) -> Any:
        return await self.info({"type": "clearinghouseState", "user": address}, config.WEIGHT_CLEARINGHOUSE)

    async def meta_and_asset_ctxs(self) -> Any:
        return await self.info({"type": "metaAndAssetCtxs"}, config.WEIGHT_META_AND_CTXS)

    async def candles(self, coin: str, interval: str, start_ms: int, end_ms: int) -> list[dict[str, Any]]:
        return await self._info_items(
            {"type": "candleSnapshot", "req": {"coin": coin, "interval": interval,
                                                "startTime": int(start_ms), "endTime": int(end_ms)}},
            config.WEIGHT_CANDLES, 60)

    async def funding_history(self, coin: str, start_ms: int, end_ms: int) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        page_start = int(start_ms)
        for _ in range(10):
            page = await self._info_items(
                {"type": "fundingHistory", "coin": coin, "startTime": page_start, "endTime": int(end_ms)},
                config.WEIGHT_FUNDING, 20)
            if not page:
                break
            out.extend(page)
            last = int(page[-1]["time"])
            if len(page) < 500 or last >= end_ms:
                break
            page_start = last + 1
        return out

    async def fills_paged(self, address: str, start_ms: int, end_ms: int, max_pages: int = 6
                          ) -> tuple[list[dict[str, Any]], bool]:
        """All fills in [start, end], oldest first, following 2,000-row pages.

        Returns (fills, truncated). `truncated` is True when the page cap was hit,
        so the oldest part of the window may be missing for this wallet.
        """
        out: list[dict[str, Any]] = []
        seen: set[tuple[Any, ...]] = set()
        t = int(start_ms)
        truncated = False
        for page_no in range(max_pages):
            page = await self._info_items(
                {"type": "userFillsByTime", "user": address, "startTime": t,
                 "endTime": int(end_ms), "aggregateByTime": True},
                config.WEIGHT_FILLS, 20)
            fresh = []
            for f in page:
                key = (f.get("tid"), f.get("time"), f.get("coin"), f.get("px"), f.get("sz"))
                if key not in seen:
                    seen.add(key)
                    fresh.append(f)
            out.extend(fresh)
            if len(page) < 2000 or not fresh:
                return out, False
            t = int(page[-1]["time"])
            if page_no == max_pages - 1:
                truncated = True
        return out, truncated
