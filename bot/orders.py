"""
Order placement logic: ties together the validated request, the API
client, and user-facing output. Kept separate from the CLI so it could be
called from a different front-end (e.g. a script or UI) without change.
"""

import logging
from typing import Any, Dict

from .client import BinanceAPIError, BinanceFuturesClient, BinanceNetworkError
from .validators import OrderRequest

logger = logging.getLogger("trading_bot.orders")


class OrderManager:
    """Places orders through a BinanceFuturesClient and reports results."""

    def __init__(self, client: BinanceFuturesClient):
        self.client = client

    def place_order(self, request: OrderRequest) -> Dict[str, Any]:
        """
        Place the order described by `request`. Prints a summary before
        sending and a formatted result after. Returns the raw API response.
        Raises BinanceAPIError / BinanceNetworkError on failure (caller
        decides how to present that to the user).
        """
        self._print_request_summary(request)
        logger.info(
            "Placing %s %s order: symbol=%s qty=%s price=%s stop_price=%s",
            request.side,
            request.order_type,
            request.symbol,
            request.quantity,
            request.price,
            request.stop_price,
        )

        response = self.client.new_order(
            symbol=request.symbol,
            side=request.side,
            order_type=request.order_type,
            quantity=request.quantity,
            price=request.price,
            stop_price=request.stop_price,
            time_in_force=request.time_in_force,
        )

        logger.info(
            "Order accepted: orderId=%s status=%s",
            response.get("orderId"),
            response.get("status"),
        )
        self._print_response_summary(response)
        return response

    @staticmethod
    def _print_request_summary(request: OrderRequest) -> None:
        print("\n--- Order Request ---")
        print(f"Symbol:        {request.symbol}")
        print(f"Side:          {request.side}")
        print(f"Type:          {request.order_type}")
        print(f"Quantity:      {request.quantity}")
        if request.price is not None:
            print(f"Price:         {request.price}")
        if request.stop_price is not None:
            print(f"Stop Price:    {request.stop_price}")
        print("----------------------\n")

    @staticmethod
    def _print_response_summary(response: Dict[str, Any]) -> None:
        print("--- Order Response ---")
        print(f"Order ID:      {response.get('orderId')}")
        print(f"Status:        {response.get('status')}")
        print(f"Executed Qty:  {response.get('executedQty', 'N/A')}")
        avg_price = response.get("avgPrice")
        if avg_price is not None:
            print(f"Avg Price:     {avg_price}")
        print("----------------------")
        print("SUCCESS: order placed.\n")


def handle_order_error(exc: Exception) -> None:
    """
    Uniformly log and print a failure message for the CLI, without
    swallowing the underlying exception details from the log file.
    """
    if isinstance(exc, BinanceAPIError):
        logger.error("Order failed - API error: %s", exc)
        print(f"\nFAILED: Binance API rejected the order -> {exc}\n")
    elif isinstance(exc, BinanceNetworkError):
        logger.error("Order failed - network error: %s", exc)
        print(f"\nFAILED: network problem while contacting Binance -> {exc}\n")
    else:
        logger.exception("Order failed - unexpected error")
        print(f"\nFAILED: unexpected error -> {exc}\n")
