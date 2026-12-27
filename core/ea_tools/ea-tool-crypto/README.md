# Crypto

Queries live cryptocurrency market data (tickers, OHLCV candles, order books, cross-exchange prices) through the CCXT unified exchange API.

## What it does

The package contributes the bundled `crypto` skill (`skills/crypto/SKILL.md`). It ships no Python script or CLI: the skill instructs the agent to run short Python snippets through the `bash` tool with the `ccxt` library, so market data is fetched live from the exchange.

- **Tickers** — last price, 24h change, volume for a pair on a chosen exchange.
- **OHLCV candles** — `fetch_ohlcv(symbol, timeframe, limit)` for trend work.
- **Order book** — `fetch_order_book(symbol, limit)` for depth.
- **Cross-exchange comparison** — the same call across `binance`, `okx`, `bybit`, `gate`, `kucoin`, `huobi`, `coinbase`, `kraken`, `bitfinex`.

## How to use

Trigger on crypto price, candle, or market-analysis questions. Specify the exchange (default `binance`), the trading pair (`BTC/USDT`), the timeframe, and the number of periods.

## Configuration

None required. Public market data needs no API keys; private endpoints read credentials from environment variables and are out of scope unless the user asks for them.

## Requirements

Bundled with Encre Agent. The skill needs the Python `ccxt` library — it is not auto-installed (no CLI binary to bootstrap); install once with `python -m pip install ccxt`.
