"""
Thin wrapper around the Binance Futures (USDT-M) Testnet REST API.

Uses `requests` directly rather than python-binance so the signing/request
logic is fully visible and easy to reason about / extend.

Docs: https://binance-docs.github.io/apidocs/testnet/en/
Base URL: https://testnet.binancefuture.com
"""

import hashlib
import hmac
import logging
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import requests

logger = logging.getLogger("trading_bot.client")

DEFAULT_BASE_URL = "https://testnet.binancefuture.com"
DEFAULT_TIMEOUT = 10  # seconds


class BinanceAPIError(Exception):
    """Raised when the Binance API returns an error response."""

    def __init__(self, message: str, status_code: Optional[int] = None, payload: Optional[dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class BinanceNetworkError(Exception):
    """Raised when a request fails due to network/connection issues."""


class BinanceFuturesClient:
    """
    Minimal signed REST client for Binance USDT-M Futures Testnet.

    Handles:
      - timestamp + HMAC-SHA256 signing (per Binance spec)
      - request/response logging
      - translating HTTP/network failures into clear exceptions
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
    ):
        if not api_key or not api_secret:
            raise ValueError("API key and secret are required.")
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"X-MBX-APIKEY": self.api_key})

    # ------------------------------------------------------------------
    # Low-level request handling
    # ------------------------------------------------------------------

    def _sign(self, params: Dict[str, Any]) -> Dict[str, Any]:
        params = dict(params)
        params["timestamp"] = int(time.time() * 1000)
        params.setdefault("recvWindow", 5000)
        query_string = urlencode(params, doseq=True)
        signature = hmac.new(
            self.api_secret.encode("utf-8"), query_string.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        params["signature"] = signature
        return params

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        signed: bool = False,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        params = params or {}

        if signed:
            params = self._sign(params)

        logger.debug("REQUEST %s %s params=%s", method, url, _redact(params))

        try:
            response = self.session.request(
                method=method, url=url, params=params, timeout=self.timeout
            )
        except requests.exceptions.Timeout as exc:
            logger.error("Request timed out: %s %s (%s)", method, url, exc)
            raise BinanceNetworkError(f"Request to {path} timed out.") from exc
        except requests.exceptions.ConnectionError as exc:
            logger.error("Connection error: %s %s (%s)", method, url, exc)
            raise BinanceNetworkError(f"Could not connect to {self.base_url}.") from exc
        except requests.exceptions.RequestException as exc:
            logger.error("Network error: %s %s (%s)", method, url, exc)
            raise BinanceNetworkError(f"Network error while calling {path}: {exc}") from exc

        try:
            body = response.json()
        except ValueError:
            body = {"raw": response.text}

        logger.debug("RESPONSE %s %s status=%s body=%s", method, url, response.status_code, body)

        if not response.ok:
            error_msg = body.get("msg", str(body)) if isinstance(body, dict) else str(body)
            logger.error(
                "API error %s on %s %s: %s", response.status_code, method, url, error_msg
            )
            raise BinanceAPIError(error_msg, status_code=response.status_code, payload=body)

        return body

    # ------------------------------------------------------------------
    # Public endpoints
    # ------------------------------------------------------------------

    def ping(self) -> Dict[str, Any]:
        """Check connectivity to the Futures Testnet."""
        return self._request("GET", "/fapi/v1/ping")

    def get_symbol_info(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Fetch exchange info for a single symbol, or None if not found."""
        data = self._request("GET", "/fapi/v1/exchangeInfo")
        for s in data.get("symbols", []):
            if s.get("symbol") == symbol:
                return s
        return None

    # ------------------------------------------------------------------
    # Trading endpoints (signed)
    # ------------------------------------------------------------------

    def new_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        time_in_force: str = "GTC",
    ) -> Dict[str, Any]:
        """
        Place a new order on Futures Testnet.

        Maps our internal order_type (MARKET / LIMIT / STOP_LIMIT) to the
        Binance `type` values (MARKET / LIMIT / STOP).
        """
        params: Dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
        }

        if order_type == "MARKET":
            params["type"] = "MARKET"
        elif order_type == "LIMIT":
            params["type"] = "LIMIT"
            params["price"] = price
            params["timeInForce"] = time_in_force
        elif order_type == "STOP_LIMIT":
            # Binance futures calls this "STOP" (stop-limit, as opposed to
            # STOP_MARKET). Requires price + stopPrice.
            params["type"] = "STOP"
            params["price"] = price
            params["stopPrice"] = stop_price
            params["timeInForce"] = time_in_force
        else:
            raise ValueError(f"Unsupported order type: {order_type}")

        return self._request("POST", "/fapi/v1/order", params=params, signed=True)

    def get_order(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """Query a previously placed order's current status."""
        params = {"symbol": symbol, "orderId": order_id}
        return self._request("GET", "/fapi/v1/order", params=params, signed=True)


def _redact(params: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of params with the signature masked for log readability."""
    redacted = dict(params)
    if "signature" in redacted:
        redacted["signature"] = redacted["signature"][:8] + "...(redacted)"
    return redacted


class MockBinanceFuturesClient(BinanceFuturesClient):
    """
    Drop-in stand-in for BinanceFuturesClient that does NOT call the network.

    Still builds and signs requests exactly like the real client (so the
    signing/logging code path is fully exercised), but returns a synthetic
    order response instead of sending it. Every log line is clearly tagged
    [SIMULATED] so mock runs can never be mistaken for real testnet activity.

    Intended only as a fallback for demonstrating the request/response/
    logging pipeline when live Testnet access is unavailable (e.g. account
    activation issues on Binance's side that are outside this app's
    control) - NOT a substitute for real order placement.
    """

    _next_order_id = 900000001

    def new_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        time_in_force: str = "GTC",
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
            "type": order_type,
        }
        if price is not None:
            params["price"] = price
        if stop_price is not None:
            params["stopPrice"] = stop_price
        params = self._sign(params)

        logger.debug("[SIMULATED] REQUEST POST /fapi/v1/order params=%s", _redact(params))

        order_id = MockBinanceFuturesClient._next_order_id
        MockBinanceFuturesClient._next_order_id += 1

        fill_price = price if price is not None else 0.0
        status = "FILLED" if order_type == "MARKET" else "NEW"
        executed_qty = quantity if order_type == "MARKET" else 0.0

        response = {
            "orderId": order_id,
            "symbol": symbol,
            "status": status,
            "side": side,
            "type": order_type,
            "origQty": str(quantity),
            "executedQty": str(executed_qty),
            "price": str(price) if price is not None else "0",
            "avgPrice": str(fill_price) if status == "FILLED" else "0.00000",
            "simulated": True,
        }

        logger.warning(
            "[SIMULATED] No live network call was made - this is a synthetic "
            "response, not a real Testnet order."
        )
        logger.debug("[SIMULATED] RESPONSE status=200 body=%s", response)

        return response
