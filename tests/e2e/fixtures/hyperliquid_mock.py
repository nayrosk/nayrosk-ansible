#!/usr/bin/env python3
"""Offline stand-in for the Hyperliquid info API, for the freqtrade e2e stage.

Serves POST /info with a single HYPE perpetual and synthetic candles, so the bot starts without market data.
Unknown request types answer 400 and are logged, which names what a new Freqtrade release started to ask for.

  hyperliquid_mock.py [port]    listen on 0.0.0.0:<port> (default 18090)
"""

import json
import math
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

INTERVAL_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000, "1h": 3_600_000, "4h": 14_400_000,
               "1d": 86_400_000}

META = {
    "universe": [{"szDecimals": 2, "name": "HYPE", "maxLeverage": 10, "marginTableId": 52}],
    "marginTables": [[52, {"description": "", "marginTiers": [{"lowerBound": "0.0", "maxLeverage": 10}]}]],
    "collateralToken": 0,
}
ASSET_CTX = {
    "funding": "0.0000125", "openInterest": "1000000.0", "prevDayPx": "30.0", "dayNtlVlm": "100000000.0",
    "premium": "0.0", "oraclePx": "30.0", "markPx": "30.0", "midPx": "30.0", "impactPxs": ["29.99", "30.01"],
    "dayBaseVlm": "3000000.0",
}
SPOT_META = {
    "universe": [],
    "tokens": [{"name": "USDC", "szDecimals": 8, "weiDecimals": 8, "index": 0,
                "tokenId": "0x6d1e7cde53ba9467b783cb7c530ce054", "isCanonical": True, "evmContract": None,
                "fullName": None}],
}


def candles(req):
    step = INTERVAL_MS[req["interval"]]
    start = req["startTime"] // step * step
    end = req.get("endTime") or start + 5000 * step
    rows = []
    for t in range(start, min(end, start + 5000 * step), step):
        price = 30 + 2 * math.sin(t / step / 24)
        rows.append({"t": t, "T": t + step - 1, "s": req["coin"], "i": req["interval"], "o": f"{price:.3f}",
                     "c": f"{price + 0.05:.3f}", "h": f"{price + 0.2:.3f}", "l": f"{price - 0.2:.3f}",
                     "v": "1000.0", "n": 100})
    return rows


def answer(body):
    kind = body.get("type")
    if kind == "meta":
        return META
    if kind == "metaAndAssetCtxs":
        return [META, [ASSET_CTX]]
    if kind == "spotMeta":
        return SPOT_META
    if kind == "spotMetaAndAssetCtxs":
        return [SPOT_META, []]
    if kind == "perpDexs":
        return [None]
    if kind == "allMids":
        return {"HYPE": ASSET_CTX["midPx"]}
    if kind == "candleSnapshot":
        return candles(body["req"])
    if kind == "exchangeStatus":
        return {"time": int(time.time() * 1000), "specialStatuses": None}
    if kind == "fundingHistory":
        return []
    if kind == "l2Book":
        return {"coin": "HYPE", "time": 0, "levels": [[{"px": "29.99", "sz": "100.0", "n": 1}],
                                                      [{"px": "30.01", "sz": "100.0", "n": 1}]]}
    return None


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 (http.server naming)
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        result = answer(body) if self.path == "/info" else None
        self.log_message("request %s", body.get("type"))
        if result is None:
            self.log_message("unhandled request %s %s", self.path, json.dumps(body))
            self.send_response(400)
            self.end_headers()
            return
        data = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18090
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
