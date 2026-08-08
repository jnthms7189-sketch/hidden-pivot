# Hidden Pivot Trader

Automation for Rick Ackerman's "Hidden Pivot" method: the mechanical
**X-to-P** trade (long and reverse/short), applied fractally on 1-minute
(and other) bars. Full method spec lives with the project owner; this repo
implements it in stages, per that spec's build-priority order:

1. **Historical/live market data flowing** — *code below was written for
   this, but see the blocker note right underneath.*
2. Swing-detection / candidate-C tracking logic, visually verified against
   known charts.
3. X/P/P2/D calculation and the entry-frequency (P2) cap.
4. X-to-P trade simulator (long, then reverse/short) and backtesting.
5. ~~Live OCO order execution via Tradovate's trading API~~ — **changed.**
   Lucid Trading (the prop firm hosting the account) confirmed they don't
   issue Tradovate/Rithmic API credentials for their accounts, for any
   language. Direct API execution isn't available. The plan now is a
   webhook bridge (PickMyTrade or TradersPost, both of which explicitly
   support Lucid-hosted Tradovate accounts) that we POST a signal to and
   which places the order on our behalf. See
   [`docs/execution-bridge.md`](docs/execution-bridge.md) for the research
   on both services' webhook formats. The account drawdown kill-switch and
   hedging check still have to live in our own code, upstream of that
   webhook call — the bridge has no idea about either.

**Status as of this writing: the same missing-credentials problem hits
Stage 1.** The `hidden_pivot/` code below authenticates against
Tradovate's own API using a `cid`/`sec` application key pair — the exact
thing Lucid said they don't issue. So this ingestion path is blocked for
market data too, not just execution, until a data source is picked that
doesn't depend on Lucid's Tradovate sub-account (a personal/direct
Tradovate account, or an independent market-data vendor). That decision
is **not yet made** — don't spend time debugging `ingest_history.py`
against Lucid login credentials; it was never going to work, per the same
restriction that killed direct execution.

Stages 2-5 are not built yet. **Nothing in this repo places or can place a
trade** — it only reads market data, and even that is currently blocked.

## What's here

```
hidden_pivot/
  config.py       Env-based config for Tradovate credentials/environment
  auth.py         REST login (/auth/accesstokenrequest), incl. time-penalty handling
  ws_client.py    Generic client for Tradovate's WebSocket frame protocol
  historical.py   md/getchart request/response handling for one batch of bars
  storage.py      SQLite storage (idempotent upsert keyed on symbol/timeframe/ts)
  timeframes.py   Short timeframe names ("1m", "1h", ...) -> chartDescription
scripts/
  ingest_history.py   CLI: pull bars for a symbol+timeframe into SQLite
  plot_bars.py        CLI: candlestick-plot stored bars, to eyeball sanity
tests/            Unit tests -- no network, no real Tradovate account needed
```

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
cp .env.example .env   # fill in your Tradovate credentials, see below
```

You need, from Tradovate:
- A **Tradovate account** (demo is fine to start — `TRADOVATE_ENV=demo`).
- An **API application** registered in the Trader app under
  Settings -> API Access, which gets you the `cid`/`sec` pair used in
  `.env`.
- An active **CME market data subscription** on the account. Without one,
  `md/getchart` requests will authenticate fine but return no real bars —
  this is a Tradovate/exchange entitlement, not something this code can
  work around.

## Running

```bash
# Pull the most recent 5000 1-minute ES bars for a specific contract
# (Tradovate wants the literal contract symbol -- there's no
# continuous-contract symbol wired up here yet). ES quarterly contracts
# cycle H/M/U/Z (Mar/Jun/Sep/Dec); as of Aug 2026 the front month is
# September 2026, i.e. ESU6. CHECK THIS AGAINST YOUR OWN PLATFORM before
# running -- the front month rolls roughly a week or two before each
# contract's expiry, and a symbol from this README will eventually be
# stale (it already was once, before this line was corrected).
python scripts/ingest_history.py --symbol ESU6 --timeframe 1m

# Sanity-check what landed by eye, against a chart you already trust.
python scripts/plot_bars.py --symbol ESU6 --timeframe 1m --limit 300
```

Re-running `ingest_history.py` is safe and idempotent — bars are upserted
on `(symbol, timeframe, timestamp)`, so running it on a schedule (cron,
etc.) without `--backfill` is the intended way to accumulate history day
over day.

### Backfilling further back than one batch

`--backfill --start <iso8601> --max-batches N` pages further into the past
by re-requesting with `asFarAsTimestamp` set to the oldest bar seen so far.
**This chaining behavior is unverified.** Tradovate's own tutorial code
(`tradovate/example-api-js`, `EX-11a-Tick-Charts-Solution`) only shows
`asMuchAsElements` and `asFarAsTimeStamp` combined in a single request, not
used across multiple requests to walk backward — and this development
sandbox's network policy blocks reaching `api.tradovate.com`'s live Swagger
docs, so the exact semantics couldn't be confirmed here. Test `--backfill`
in demo first and check the resulting timestamps for gaps or overlaps
before trusting it for bulk history.

## Important: this needs to be run and tested outside this sandbox

Two things about the environment this was built in, worth knowing before
you assume something's broken:

- **This sandbox cannot reach Tradovate's servers at all.** Its egress
  policy blocks `api.tradovate.com`/`md.tradovateapi.com` outright, and
  WebSocket upgrades aren't supported through its proxy even for allowed
  hosts. None of this code has been run against a real Tradovate account —
  it's built directly from Tradovate's own published example client
  (`tradovate/example-api-js`), matching its auth flow and WebSocket frame
  protocol, but you'll be the first to actually run it live. Start on
  `TRADOVATE_ENV=demo` and watch the logs from `ingest_history.py` closely
  on the first run.
- The `asFarAsTimestamp` field-name casing (`asFarAsTimeStamp`, capital S)
  is copied verbatim from Tradovate's tutorial source rather than a REST
  API reference, since that reference wasn't reachable either. If backfill
  requests silently return nothing, that field name is the first thing to
  double check against your account's actual behavior.

## Not built yet (see Build Priorities above)

Swing/candidate-C detection, X/P/P2/D calculation, the backtest simulator,
continuous-contract stitching across contract rolls, and the webhook call
+ drawdown kill-switch + hedging check that would replace the old
direct-API execution plan (see `docs/execution-bridge.md`). None of those
should be built until: (a) a real market-data source is picked and
`ingest_history.py` (or its replacement) has actually pulled data and been
visually verified against real charts, and (b) a choice is made between
PickMyTrade and TradersPost for execution.
