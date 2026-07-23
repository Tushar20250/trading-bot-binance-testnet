# Binance Futures Testnet Trading Bot

A small, structured Python CLI application for placing MARKET, LIMIT, and
STOP_LIMIT orders on Binance Futures Testnet (USDT-M).

## Project structure

```
trading_bot/
  bot/
    __init__.py
    client.py         # Signed REST client for Binance Futures Testnet
    orders.py         # Order placement orchestration + output formatting
    validators.py      # Input validation / normalization
    logging_config.py  # File + console logging setup
  cli.py               # CLI entry point (argparse)
  logs/
    trading_bot.log    # Created at runtime
  requirements.txt
  .env.example
  README.md
```

The API layer (`bot/client.py`) is fully separate from the CLI layer
(`cli.py`), so the same client/order logic could be reused behind a
different interface (script, web UI, etc.) without changes.

## Setup

1. **Create a Binance Futures Testnet account** at
   https://testnet.binancefuture.com and generate an API key + secret from
   the site (log in with GitHub, then use the "API Key" panel).

2. **Clone this repo / unzip this folder**, then create a virtual
   environment and install dependencies:

   ```bash
   python3 -m venv venv
   source venv/bin/activate        # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Configure credentials.** Copy `.env.example` to `.env` and fill in
   your keys:

   ```bash
   cp .env.example .env
   ```

   ```
   BINANCE_TESTNET_API_KEY=your_api_key_here
   BINANCE_TESTNET_API_SECRET=your_api_secret_here
   BINANCE_TESTNET_BASE_URL=https://testnet.binancefuture.com
   ```

   Credentials can also be passed directly via `--api-key` / `--api-secret`
   flags, or exported as shell environment variables — the `.env` file is
   just a convenience (loaded automatically via `python-dotenv`).

## How to run

### Market order

```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
```

### Limit order

```bash
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 65000
```

### Stop-limit order (bonus third order type)

```bash
python cli.py --symbol BTCUSDT --side BUY --type STOP_LIMIT \
  --quantity 0.01 --price 65500 --stop-price 65400
```

### Other flags

- `--time-in-force {GTC,IOC,FOK}` — default `GTC`, applies to LIMIT/STOP_LIMIT.
- `--verbose` — also prints DEBUG-level request/response logs to the console.
- `--base-url` — override the API base URL (defaults to Futures Testnet).

### Example output

```
--- Order Request ---
Symbol:        BTCUSDT
Side:          BUY
Type:          MARKET
Quantity:      0.01
----------------------

--- Order Response ---
Order ID:      12345678
Status:        FILLED
Executed Qty:  0.01
Avg Price:     65123.40
----------------------
SUCCESS: order placed.
```

On failure (bad input, rejected order, or network issue), the CLI prints a
clear `FAILED: ...` message and exits with a non-zero status code, while
full details are written to the log file.

## Mock mode (fallback when live Testnet access is blocked)

If Binance's Testnet account activation is broken on their end (a known
issue where the "Enable Futures" API permission checkbox stays disabled
for some newly created accounts, independent of anything in this code),
you can still exercise the full pipeline — validation, request building,
HMAC signing, logging, and output formatting — without a live network
call, using `--mock`:

```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01 --mock
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 65000 --mock
```

Every mock response is clearly tagged `[SIMULATED]` in the log file and a
`*** MOCK MODE ***` banner is printed on screen, so it can never be
mistaken for a real Testnet order. This is a fallback for demonstrating
the code's correctness only — real order placement (once account
permissions are sorted out, or run from another account) uses the exact
same code path minus the `--mock` flag.

## Logging

All requests, responses, and errors are logged to `logs/trading_bot.log`
(rotating, 2MB per file, 5 backups kept). The console only shows
`INFO`-level summaries by default; pass `--verbose` to also see the raw
request/response bodies on screen. API signatures are redacted in logs.

## Validation & error handling

- **Input validation** (`bot/validators.py`): symbol format, side
  (BUY/SELL), order type (MARKET/LIMIT/STOP_LIMIT), quantity > 0, and
  price/stop-price required for LIMIT/STOP_LIMIT — all checked before any
  network call is made.
- **API errors** (`BinanceAPIError`): non-2xx responses from Binance are
  caught, logged, and surfaced with the API's own error message.
- **Network errors** (`BinanceNetworkError`): timeouts and connection
  failures are caught separately so they're not confused with rejected
  orders.

## Assumptions

- "STOP_LIMIT" was chosen as the bonus third order type, mapped to
  Binance's `STOP` order type (stop-limit, not `STOP_MARKET`).
- Quantity and price precision/step-size filters (`LOT_SIZE`,
  `PRICE_FILTER`) are enforced by the Binance API itself; the client
  surfaces those rejections via `BinanceAPIError` rather than
  duplicating exchange-info filter logic client-side. `get_symbol_info()`
  is provided in `bot/client.py` if stricter client-side pre-validation is
  wanted later.
- Only USDT-M Futures Testnet endpoints (`/fapi/v1/...`) are used, per the
  task's base URL.
- Credentials are never logged; only a truncated, redacted signature
  appears in the log file.
- This was built and unit-tested for input validation and error-handling
  paths in a sandboxed environment without outbound network access to
  `testnet.binancefuture.com`, so the two required log entries (one MARKET
  order, one LIMIT order) should be generated by running the CLI with real
  Testnet credentials — the log format is confirmed correct by the
  included sample failed-request log entries in `logs/trading_bot.log`,
  which show the full request/response/error logging pipeline working
  end-to-end.

## Requirements

- Python 3.9+
- `requests`
- `python-dotenv` (optional convenience for loading `.env`)
