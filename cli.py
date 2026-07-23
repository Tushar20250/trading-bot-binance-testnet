#!/usr/bin/env python3
"""
CLI entry point for the Binance Futures Testnet trading bot.

Examples
--------
Market order:
    python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

Limit order:
    python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 65000

Stop-limit order (bonus):
    python cli.py --symbol BTCUSDT --side BUY --type STOP_LIMIT \\
        --quantity 0.01 --price 65500 --stop-price 65400

API credentials are read from the BINANCE_TESTNET_API_KEY and
BINANCE_TESTNET_API_SECRET environment variables (or a .env file), or can
be passed explicitly with --api-key / --api-secret.
"""

import argparse
import os
import sys

from bot.client import BinanceFuturesClient, MockBinanceFuturesClient
from bot.logging_config import setup_logging
from bot.orders import OrderManager, handle_order_error
from bot.validators import ValidationError, build_order_request

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    # python-dotenv is optional; env vars can still be set directly.
    pass


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Place MARKET / LIMIT / STOP_LIMIT orders on Binance Futures Testnet (USDT-M)."
    )
    parser.add_argument("--symbol", required=True, help="Trading pair, e.g. BTCUSDT")
    parser.add_argument("--side", required=True, choices=["BUY", "SELL", "buy", "sell"])
    parser.add_argument(
        "--type",
        dest="order_type",
        required=True,
        choices=["MARKET", "LIMIT", "STOP_LIMIT", "market", "limit", "stop_limit"],
    )
    parser.add_argument("--quantity", required=True, help="Order quantity, e.g. 0.01")
    parser.add_argument("--price", help="Required for LIMIT and STOP_LIMIT orders")
    parser.add_argument("--stop-price", dest="stop_price", help="Required for STOP_LIMIT orders")
    parser.add_argument(
        "--time-in-force",
        dest="time_in_force",
        default="GTC",
        choices=["GTC", "IOC", "FOK"],
        help="Time in force for LIMIT/STOP_LIMIT orders (default: GTC)",
    )
    parser.add_argument(
        "--api-key",
        default=os.environ.get("BINANCE_TESTNET_API_KEY"),
        help="Overrides BINANCE_TESTNET_API_KEY env var",
    )
    parser.add_argument(
        "--api-secret",
        default=os.environ.get("BINANCE_TESTNET_API_SECRET"),
        help="Overrides BINANCE_TESTNET_API_SECRET env var",
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("BINANCE_TESTNET_BASE_URL", "https://testnet.binancefuture.com"),
        help="Override API base URL (default: Futures Testnet)",
    )
    parser.add_argument("--verbose", action="store_true", help="Print DEBUG logs to console too")
    parser.add_argument(
        "--mock",
        action="store_true",
        help=(
            "Build and sign the request exactly as normal, but skip the real "
            "network call and return a synthetic response instead. Every log "
            "line is tagged [SIMULATED]. Use only when live Testnet access is "
            "unavailable; not a substitute for real order placement."
        ),
    )
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    logger = setup_logging(verbose=args.verbose)

    # --- Validate input -------------------------------------------------
    try:
        order_request = build_order_request(
            symbol=args.symbol,
            side=args.side,
            order_type=args.order_type,
            quantity=args.quantity,
            price=args.price,
            stop_price=args.stop_price,
            time_in_force=args.time_in_force,
        )
    except ValidationError as exc:
        logger.error("Input validation failed: %s", exc)
        print(f"\nINVALID INPUT: {exc}\n")
        return 1

    # --- Check credentials ------------------------------------------------
    # Mock mode still exercises the signing code path, so it accepts
    # placeholder credentials if none are configured.
    api_key = args.api_key or ("mock_api_key" if args.mock else None)
    api_secret = args.api_secret or ("mock_api_secret" if args.mock else None)

    if not api_key or not api_secret:
        logger.error("Missing API credentials.")
        print(
            "\nMissing API credentials. Set BINANCE_TESTNET_API_KEY and "
            "BINANCE_TESTNET_API_SECRET (env vars or .env file), or pass "
            "--api-key / --api-secret.\n"
        )
        return 1

    if args.mock:
        print("\n*** MOCK MODE: no real network call will be made. ***")
        logger.warning("Running in MOCK mode - responses are simulated, not real Testnet orders.")

    # --- Place the order --------------------------------------------------
    client_cls = MockBinanceFuturesClient if args.mock else BinanceFuturesClient
    client = client_cls(api_key=api_key, api_secret=api_secret, base_url=args.base_url)
    order_manager = OrderManager(client)

    try:
        order_manager.place_order(order_request)
        return 0
    except Exception as exc:  # noqa: BLE001 - deliberately broad, handled centrally
        handle_order_error(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
