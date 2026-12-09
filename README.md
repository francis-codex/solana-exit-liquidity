# solana-exit-liquidity

How much of a Solana token can you actually sell before the price drops 1%, 2% or 5%?

CoinGecko finds the token, its USD price and its pools. Jupiter quotes measure what a sale really returns. Usually the answer is not what the pool reserves suggest.

```bash
python3 exit_liquidity.py DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263
```

No key, no installs (Python 3 standard library). About 30 seconds per token.

```
Bonk (Bonk)  $1.883559635e-06  total pool reserves $1,311,782  [coingecko: keyless]

how much can you sell before the price drops by...
   impact    reserve estimate    real (Jupiter quote)     gap
       1%  $            6,625  $               28,160    4.3x
       2%  $           13,386  $               57,280    4.3x
       5%  $           34,521  $              103,040    3.0x
```

## Keys (all optional)

| Env var | Host | Plan |
|---|---|---|
| none | `api.geckoterminal.com/api/v2` | keyless public API, ~5 calls/min, not for production |
| `COINGECKO_DEMO_API_KEY` | `api.coingecko.com/api/v3/onchain` | free Demo, 100 calls/min |
| `COINGECKO_PRO_API_KEY` | `pro-api.coingecko.com/api/v3/onchain` | paid plans |

The script makes 2 CoinGecko calls and ~30 Jupiter quotes (`lite-api.jup.ag`, keyless) per token.

## Flags

- `--impact 0.5,1,3` custom impact levels in percent
- `--json` machine-readable output, for agents and pipelines

## How it measures

1. **Reserve estimate.** Treat the token's total pool reserves as one constant-product pool, half on each side. The largest sale with impact `i` is `reserve/2 × i/(1−i)`.
2. **Real quote.** Ask Jupiter what a $10 sale returns (the reference rate). Double the size until impact passes the highest level, then bisect each level. Impact = `1 − rate / reference rate`.

Concentrated liquidity (Orca Whirlpool, Meteora DLMM, Raydium CLMM) and multi-venue routing make the real number differ from the estimate, in either direction. That gap is the point.

Full walkthrough: [exit-index.seedlesslabs.xyz/recipe](https://exit-index.seedlesslabs.xyz/recipe) (source: [ARTICLE.md](ARTICLE.md)). Live version over 2,000 Solana tokens, every night: [exit-index.seedlesslabs.xyz](https://exit-index.seedlesslabs.xyz).

MIT licensed.
