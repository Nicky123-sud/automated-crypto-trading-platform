"""M19 spike (S1-11): how Binance spot testnet handles exchange-side stop orders.

  python spikes/m19/stop_orders.py info    # public, no key: order types and filters
  BINANCE_TESTNET_API_KEY=... BINANCE_TESTNET_API_SECRET=... \
      python spikes/m19/stop_orders.py probe   # owner only, spot testnet key

The host is fixed to the spot testnet. ``probe`` buys a small amount of BTCUSDT on the testnet,
rests a STOP_LOSS_LIMIT sell below the market, records the exchange's answers (including one
stop that should be refused because it would trigger immediately), cancels the stop and sells
back. Testnet funds are not real. The key is read from the environment and never printed.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request
from decimal import ROUND_DOWN, Decimal
from typing import Any
from urllib.parse import urlencode

TESTNET = "https://testnet.binance.vision"
SYMBOLS = ("BTCUSDT", "ETHUSDT")


def _get_public(path: str, params: dict[str, str]) -> Any:
    url = f"{TESTNET}{path}?{urlencode(params)}"
    with urllib.request.urlopen(url, timeout=10) as r:  # noqa: S310 - fixed https testnet host
        return json.loads(r.read())


def _signed(method: str, path: str, params: dict[str, str], key: str, secret: str) -> Any:
    query = urlencode({**params, "timestamp": str(int(time.time() * 1000)), "recvWindow": "5000"})
    signature = hmac.new(secret.encode(), query.encode(), hashlib.sha256).hexdigest()
    request = urllib.request.Request(  # noqa: S310 - fixed https testnet host
        f"{TESTNET}{path}?{query}&signature={signature}",
        method=method,
        headers={"X-MBX-APIKEY": key},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as r:  # noqa: S310 - fixed host
            return json.loads(r.read())
    except urllib.error.HTTPError as exc:
        return {"http_status": exc.code, "error": json.loads(exc.read() or b"{}")}


def _filters(symbol_info: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {f["filterType"]: f for f in symbol_info["filters"]}


def info() -> dict[str, Any]:
    body = _get_public("/api/v3/exchangeInfo", {"symbols": json.dumps(list(SYMBOLS))})
    out: dict[str, Any] = {}
    for s in body["symbols"]:
        f = _filters(s)
        out[s["symbol"]] = {
            "orderTypes": s["orderTypes"],
            "PRICE_FILTER": f.get("PRICE_FILTER"),
            "LOT_SIZE": f.get("LOT_SIZE"),
            "NOTIONAL": f.get("NOTIONAL") or f.get("MIN_NOTIONAL"),
            "PERCENT_PRICE_BY_SIDE": f.get("PERCENT_PRICE_BY_SIDE"),
        }
    return out


def _round(value: Decimal, step: str) -> str:
    return str(value.quantize(Decimal(step).normalize(), rounding=ROUND_DOWN))


def probe(key: str, secret: str) -> list[dict[str, Any]]:
    symbol = "BTCUSDT"
    rules = info()[symbol]
    tick, step = rules["PRICE_FILTER"]["tickSize"], rules["LOT_SIZE"]["stepSize"]
    last = Decimal(_get_public("/api/v3/ticker/price", {"symbol": symbol})["price"])
    log: list[dict[str, Any]] = [{"step": "last price", "price": str(last)}]

    buy = _signed(
        "POST",
        "/api/v3/order",
        {
            "symbol": symbol,
            "side": "BUY",
            "type": "MARKET",
            "quoteOrderQty": "20",
            "newClientOrderId": "m19-buy",
        },
        key,
        secret,
    )
    log.append({"step": "market buy 20 USDT", "response": buy})
    qty = _round(Decimal(str(buy.get("executedQty", "0"))), step)

    def stop(name: str, stop_price: Decimal, limit_price: Decimal) -> Any:
        return _signed(
            "POST",
            "/api/v3/order",
            {
                "symbol": symbol,
                "side": "SELL",
                "type": "STOP_LOSS_LIMIT",
                "timeInForce": "GTC",
                "quantity": qty,
                "stopPrice": _round(stop_price, tick),
                "price": _round(limit_price, tick),
                "newClientOrderId": name,
            },
            key,
            secret,
        )

    resting = stop("m19-stop-below", last * Decimal("0.995"), last * Decimal("0.994"))
    log.append({"step": "STOP_LOSS_LIMIT sell 0.5% below market", "response": resting})
    log.append(
        {
            "step": "query resting stop",
            "response": _signed(
                "GET",
                "/api/v3/order",
                {"symbol": symbol, "origClientOrderId": "m19-stop-below"},
                key,
                secret,
            ),
        }
    )
    above = stop("m19-stop-above", last * Decimal("1.005"), last * Decimal("1.004"))
    log.append({"step": "STOP_LOSS_LIMIT sell above market (expect refusal)", "response": above})
    log.append(
        {
            "step": "cancel resting stop",
            "response": _signed(
                "DELETE",
                "/api/v3/order",
                {"symbol": symbol, "origClientOrderId": "m19-stop-below"},
                key,
                secret,
            ),
        }
    )
    log.append(
        {
            "step": "market sell back",
            "response": _signed(
                "POST",
                "/api/v3/order",
                {
                    "symbol": symbol,
                    "side": "SELL",
                    "type": "MARKET",
                    "quantity": qty,
                    "newClientOrderId": "m19-sell",
                },
                key,
                secret,
            ),
        }
    )
    return log


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["info"]:
        sys.stdout.write(json.dumps(info(), indent=2) + "\n")
        return 0
    if args == ["probe"]:
        key = os.environ.get("BINANCE_TESTNET_API_KEY", "")
        secret = os.environ.get("BINANCE_TESTNET_API_SECRET", "")
        if not key or not secret:
            sys.stderr.write("set BINANCE_TESTNET_API_KEY and BINANCE_TESTNET_API_SECRET\n")
            return 1
        sys.stdout.write(json.dumps(probe(key, secret), indent=2) + "\n")
        return 0
    sys.stderr.write("usage: stop_orders.py info|probe\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
