# Execution path: webhook bridge, not direct Tradovate API

## Why this changed

The original plan (see README's Build Priorities) was to place live OCO
orders directly against Tradovate's trading API. That's not available:
Lucid Trading (the prop firm hosting the account) confirmed directly that
they do not issue Tradovate/Rithmic API credentials (cid/sec) for their
accounts, for any language/SDK. Without those, `hidden_pivot/auth.py`
can't authenticate for trading, and neither could any other direct
Tradovate API integration.

The credentials Lucid's dashboard exposes ("Show Credentials") are for
logging into Tradovate's own web/desktop trader **as a human**, not an API
key -- scripting against that (browser automation, replaying the web
session, etc.) would be doing the automated trading Lucid just said isn't
permitted, and risks the funded account. Not going there.

**The viable path instead:** a third-party webhook-to-broker bridge.
Services like PickMyTrade and TradersPost maintain their own broker
integrations (including Tradovate accounts hosted by prop firms like
Lucid) and expose a simple webhook endpoint: the strategy POSTs a JSON
"here's a trade" message to the bridge's URL, and the bridge places the
actual order against the funded account on your behalf. Both explicitly
list Lucid Trading as a supported prop firm/broker combination as of this
research (Aug 2026) -- see their own marketing/support pages, e.g.
pickmytrade.io's "TradingView to Lucid Trading Automation" page and
TradersPost's "Automate Trading with Lucid Trading" connection page.

This means Stage 5 (live execution) becomes: **the Hidden Pivot logic
computes an entry/stop/target and POSTs a webhook to whichever bridge we
pick; the bridge is responsible for actually placing the OCO bracket on
Tradovate.** The drawdown kill-switch and hedging check from the original
spec still need to live in *our* code, upstream of the webhook call --
the bridge has no idea about the account's daily/trailing loss limit or
about correlated-instrument hedging rules.

## What a signal needs to look like

### TradersPost

Confirmed directly from TradersPost's own published schema
(`https://github.com/TradersPost/docs/blob/main/webhook-spec.json`) --
this is authoritative, not a guess:

- **Endpoint:** `POST https://webhooks.traderspost.io/trading/webhook/{uuid}/{password}`
  (the uuid/password pair is issued per-connection in their dashboard;
  treat it like a secret, not just an identifier)

| Field | Type | Notes |
|---|---|---|
| `ticker` | string | Instrument symbol. Continuous futures symbols (e.g. `MNQ`) auto-map to front month; a literal contract (e.g. `MNQU2025`) also works. |
| `action` | string | `buy`, `sell`, `exit`, `cancel`, `add` |
| `orderType` | string | `market`, `limit`, `stop`, `stop_limit`, `trailing_stop` |
| `limitPrice` / `stopPrice` | number | For limit/stop order types |
| `quantity` | number | Defaults to 1 if omitted |
| `quantityType` | string | `fixed_quantity` (default), `dollar_amount`, `risk_dollar_amount`, `percent_of_equity`, `percent_of_position` |
| `timeInForce` | string | `day`, `gtc`, `opg`, `cls`, `ioc`, `fok` |
| `takeProfit` | object | `{ limitPrice }` or `{ percent }` or `{ amount }` -- this is our P target |
| `stopLoss` | object | `{ type: "stop"\|"stop_limit"\|"trailing_stop", stopPrice, limitPrice, percent, amount, trailAmount, trailPercent }` -- this is our stop beyond C |
| `signalPrice` / `price` | number | Price when the signal fired; used for slippage tracking |
| `time` | string (ISO-8601) | Signal timestamp |
| `extras` | object | Free-form metadata -- good place to tag which pattern/candidate-C produced this signal for our own logging |

A long X-to-P entry, in this schema, is roughly:

```json
{
  "ticker": "ESU6",
  "action": "buy",
  "orderType": "limit",
  "limitPrice": 5500.25,
  "quantity": 1,
  "stopLoss": { "type": "stop", "stopPrice": 5498.50 },
  "takeProfit": { "limitPrice": 5504.75 },
  "extras": { "pattern": "X-to-P", "candidateC": 5503.00 }
}
```

`stopLoss` + `takeProfit` together on one order is exactly the OCO bracket
the spec calls for -- TradersPost handles the one-cancels-other mechanics
broker-side.

### PickMyTrade

Pieced together from PickMyTrade's own blog/docs pages (blocked from
direct fetch in this sandbox -- egress policy blocks pickmytrade.* domains
outright, same as it blocked Tradovate's), so **treat this as
lower-confidence than the TradersPost table above; verify field names
against their dashboard/docs before wiring real code to them:**

- **Endpoint:** their `v2/add-trade-data-latest` webhook path, called with
  a `token` (per-connection secret, analogous to TradersPost's
  uuid/password) embedded in the JSON body rather than the URL.
- Payload fields observed: `symbol`, `date`, `data` (the buy/sell action),
  `quantity`, `risk_percentage` (mutually exclusive with `quantity`),
  `price`, `tp` / `percentage_tp` / `dollar_tp`, `sl` / `percentage_sl` /
  `dollar_sl`, `trail` / `trail_stop` / `trail_trigger` / `trail_freq`,
  `update_tp` / `update_sl` (booleans), `breakeven`, `token`.
- Take-profit/stop-loss can each be expressed as an absolute price, a
  percentage, or a dollar amount -- pick one representation per field,
  don't mix.

Example (same trade as above, PickMyTrade shape, **field names
unverified**):

```json
{
  "symbol": "ESU6",
  "date": "2026-08-08T14:31:00Z",
  "data": "buy",
  "quantity": 1,
  "price": 5500.25,
  "sl": 5498.50,
  "tp": 5504.75,
  "token": "your_connection_token"
}
```

## Open question this doesn't answer

This is the *execution* leg only. Historical/live market data for pattern
detection (Stage 1-4) is a separate, still-unresolved question -- neither
bridge is a market-data source, and the Tradovate market-data API this
repo's `hidden_pivot/` code was built against is equally unavailable on
the Lucid account (same missing-cid/sec problem). See the README's data
section; that decision is still open.
