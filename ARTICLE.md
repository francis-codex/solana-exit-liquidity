# How Much of a Solana Token Can You Actually Sell? (CoinGecko API + Jupiter)

**TL;DR**

- Pool reserves tell you how much money sits in a token's pools. They do not tell you how much of the token you can sell before the price moves.
- CoinGecko's onchain API gives you the token, its USD price and every pool it trades in. A swap quote gives you the real answer.
- On 9 Dec 2026, BONK could absorb a sale **4.3x** larger than its reserves suggest at 1% impact. JUP **5.9x**. WIF only **1.4x**.
- Everything below runs with **no API key**, on CoinGecko's keyless public API, in about 30 seconds per token. A free Demo key raises the rate limit.

---

## Why Reserves Are the Wrong Number

The classic way to size an exit is constant-product math: if a pool holds `R` dollars, half of it is your token, and a sale that moves the price by `i` is about `R/2 × i/(1−i)`.

That math is right for an old-style AMM pool. Most Solana liquidity no longer sits in those. Orca Whirlpools, Meteora DLMM and Raydium CLMM concentrate liquidity near the current price, and aggregators split one sale across many venues. Both make the real number differ from the reserve number, sometimes by 6x.

So we use CoinGecko for what it does best (finding the token, price and pools across every Solana DEX), then measure the sale with a quote.

---

## How to Measure Exit Liquidity With the CoinGecko API

### Prerequisites

- Python 3 (standard library only)
- Optional: a CoinGecko API key

| Plan | Base URL | Header |
|---|---|---|
| Keyless | `https://api.geckoterminal.com/api/v2` | none |
| Demo (free) | `https://api.coingecko.com/api/v3/onchain` | `x-cg-demo-api-key` |
| Paid | `https://pro-api.coingecko.com/api/v3/onchain` | `x-cg-pro-api-key` |

Note the keyless base has no `/onchain` segment. The rest of the path is the same.

### Step 1: Get the token and its price

```bash
curl -s "https://api.coingecko.com/api/v3/onchain/networks/solana/tokens/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263" \
  -H "x-cg-demo-api-key: YOUR_API_KEY" | jq '.data.attributes | {symbol, decimals, price_usd, total_reserve_in_usd}'
```

```json
{
  "symbol": "Bonk",
  "decimals": 5,
  "price_usd": "0.000001883316515",
  "total_reserve_in_usd": "1311782.07"
}
```

`decimals` converts dollars into the atomic amount a swap quote needs. `total_reserve_in_usd` is the sum across every pool CoinGecko tracks for the token.

### Step 2: See where it trades

```bash
curl -s "https://api.coingecko.com/api/v3/onchain/networks/solana/tokens/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263/pools?include=dex" \
  -H "x-cg-demo-api-key: YOUR_API_KEY" \
  | jq '.data[:3][] | {name: .attributes.name, dex: .relationships.dex.data.id, reserve: .attributes.reserve_in_usd}'
```

```
Bonk / SOL    orca      $185,012
Bonk / USDC   meteora   $184,821
Bonk / SOL    meteora   $30,849
```

Top pools are sorted by volume and liquidity by default. Notice the top two venues are both concentrated-liquidity DEXes. This is where reserve math starts to drift.

### Step 3: The reserve estimate

```python
def reserve_estimate(total_reserve_usd, impact_pct):
    i = impact_pct / 100
    return total_reserve_usd / 2 * i / (1 - i)

reserve_estimate(1_311_782, 1)   # ≈ $6,625
```

### Step 4: Measure the real sale

Ask Jupiter what selling the token for USDC returns. Use a tiny $10 sale as the reference rate, then grow the size until the rate drops past your impact level.

```bash
curl -s "https://lite-api.jup.ag/swap/v1/quote?inputMint=DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263&outputMint=EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v&amount=531000000000&slippageBps=50" \
  | jq '{outAmount, route: [.routePlan[].swapInfo.label]}'
```

Impact at a size is `1 − (USDC out per token at that size) / (USDC out per token at $10)`. The script doubles the size from $10 until impact passes 5%, then bisects each level to within about 1%. That is ~30 quotes per token.

### Step 5: Run the full script

```bash
git clone https://github.com/seedless-labs/solana-exit-liquidity
cd solana-exit-liquidity
python3 exit_liquidity.py DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263
```

```
Bonk (Bonk)  $1.883559635e-06  total pool reserves $1,311,782  [coingecko: keyless]

how much can you sell before the price drops by...
   impact    reserve estimate    real (Jupiter quote)     gap
       1%  $            6,625  $               28,160    4.3x
       2%  $           13,386  $               57,280    4.3x
       5%  $           34,521  $              103,040    3.0x

36 Jupiter quotes. route for the 5% sale: BisonFi, Bonkswap, Meteora DLMM, Scorch
```

Set `COINGECKO_DEMO_API_KEY` to move off the keyless rate limit. Add `--impact 0.5,1,3` for custom levels.

---

## What the Numbers Say

Measured 9 Dec 2026, sellable USD at 1% price impact:

| Token | Total reserves (CoinGecko) | Reserve estimate | Real quote | Gap |
|---|---|---|---|---|
| JUP | $3.27M | $16,516 | $97,280 | 5.9x |
| BONK | $1.31M | $6,625 | $28,160 | 4.3x |
| WIF | $2.37M | $11,960 | $16,640 | 1.4x |
| A trending pump.fun token | $30,892 | $156 | $219 | 1.4x |

Two readings:

1. **Big tokens are deeper than they look.** Concentrated liquidity puts most of the money near the current price, exactly where a sale lands.
2. **The gap is not a constant.** WIF's gap was a third of JUP's. You cannot apply one fudge factor to reserves. Measure each token.

---

## Use It From an AI Agent

CoinGecko runs an MCP server, with a keyless endpoint:

```
https://mcp.api.coingecko.com/mcp
```

Add it to Claude, Cursor or any MCP client and the agent can look up Solana tokens and pools in plain language. For the exit-size number itself, give the agent the script as a tool:

```bash
python3 exit_liquidity.py <mint> --json
```

It returns the token, top pools and both columns as JSON, so an agent can answer "can I sell $50k of this without moving it 2%?" with a measured number instead of a guess.

---

## Conclusion

Reserves describe a pool. Exit liquidity describes a sale. CoinGecko's onchain API gives you everything you need to find a token's markets across every Solana DEX, for free. Pair it with a quote, and you get the number a trader, a treasury or a risk engine actually needs.

A live version runs nightly over 2,000 Solana tokens at [exit-index.seedlesslabs.xyz](https://exit-index.seedlesslabs.xyz).
