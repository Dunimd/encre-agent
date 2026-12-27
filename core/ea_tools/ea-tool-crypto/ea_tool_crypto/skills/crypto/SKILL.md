---
name: crypto
description: Query cryptocurrency market data (tickers, OHLCV candles, order books, cross-exchange prices) with Python and the CCXT library. Use for price lookups and market analysis, not for order execution.
hidden: true
context: inline
---

# Cryptocurrency Market Data (CCXT)

This package ships guidance only — there is no bundled crypto script or CLI. Query live market data by running short Python snippets through the `bash` tool with the CCXT library (`ccxt`), which normalises exchange APIs behind one interface.

## Prerequisites

`ccxt` is a Python library, not a CLI binary, so the plugin loader does not install it.

1. Check once:

   ```bash
   python -c "import ccxt; print(ccxt.__version__)"
   ```

2. If missing, install it:

   ```bash
   python -m pip install ccxt
   ```

   On a system Python without a virtualenv, `pip3 install ccxt --user` may be needed.

3. If installation fails (offline, no pip), tell the user `ccxt` is required. Never fabricate prices, candles, or volumes when the library or the exchange is unreachable.

## Supported exchanges

Use CCXT exchange ids (lower-case): `binance` (default), `okx`, `bybit`, `gate`, `kucoin`, `huobi`, `coinbase`, `kraken`, `bitfinex`. Any other CCXT exchange id works too — see <https://docs.ccxt.com/> for the full list.

## Queries

### Last price (ticker)

```bash
python -c "import ccxt; t = ccxt.binance().fetch_ticker('BTC/USDT'); print({k: t.get(k) for k in ('symbol', 'last', 'high', 'low', 'percentage', 'quoteVolume', 'timestamp')})"
```

### Candlesticks (OHLCV)

```bash
python -c "import ccxt; print(ccxt.okx().fetch_ohlcv('ETH/USDT', timeframe='1h', limit=24))"
```

Each row is `[timestamp_ms, open, high, low, close, volume]`. Common timeframes (exchange dependent): `1m`, `5m`, `15m`, `1h`, `4h`, `1d`, `1w`, `1M`.

### Order book

```bash
python -c "import ccxt; b = ccxt.binance().fetch_order_book('BTC/USDT', limit=10); print('bids', b['bids'][:5]); print('asks', b['asks'][:5])"
```

### Cross-exchange comparison

```bash
python -c "import ccxt; print({ex: ccxt.__dict__[ex]().fetch_ticker('BTC/USDT')['last'] for ex in ('binance', 'okx', 'bybit')})"
```

## Rules

- Public market data needs no API keys. Do not ask for keys for ticker/OHLCV/order-book queries.
- Private endpoints (balances, orders) need exchange credentials from environment variables; never echo, log, or paste secret values back to the user.
- Rate limits are enforced per exchange; query the few pairs you need instead of looping over hundreds, and expect temporary throttling errors.
- Report the exchange id, symbol, and timestamp alongside numbers — the same pair differs per venue.
- If a call fails (network error, unsupported symbol, exchange maintenance), surface the error instead of estimating.
- There is no bundled alert daemon or alert config file. For recurring checks, propose a small polling script or a scheduled task and let the user confirm it.
- This skill is read-only: do not place or cancel orders unless the user explicitly asks for trading and has configured API keys.
