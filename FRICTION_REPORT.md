# Solana builder friction report: CoinGecko API

These are questions Solana builders asked in the CoinGecko Long Tail hackathon chat (December 2026), plus one gotcha I hit while building this recipe. For each one: the answer, then text ready to paste into the docs. Checked against docs.coingecko.com and live API calls on 9 Dec 2026.

---

## 1. "Does the onchain API have devnet data?"

**Answer.** No. The networks list has `solana` (mainnet) and no devnet or testnet entry. Builders testing a program on devnet have to price against mainnet tokens.

**Docs fix** (Onchain DEX API overview, under supported networks):

> Onchain endpoints cover mainnet networks only. For Solana, use network id `solana`. There is no devnet or testnet data. When you build on devnet, look up prices with the mainnet mint of the same token.

---

## 2. "Which endpoints need a paid key?"

**Answer.** The plan limits are spread across individual endpoint pages. On Solana specifically, `pools/megafilter` and the token `top_holders` data need Analyst or above. Top pools, token info, trades and OHLCV work on the free Demo plan.

**Docs fix** (a table at the top of the Onchain DEX API page):

> | Endpoint | Keyless | Demo | Analyst+ |
> |---|---|---|---|
> | Token info, top pools, trades, OHLCV | yes | yes | yes |
> | Pools megafilter | no | no | yes |
> | Top token holders | no | no | yes |

---

## 3. "My key returns error 10010/10011"

**Answer.** The key does not match the host. There are three bases, and the keyless one has a different path:

| Plan | Base URL | Header |
|---|---|---|
| Keyless | `api.geckoterminal.com/api/v2` | none |
| Demo | `api.coingecko.com/api/v3/onchain` | `x-cg-demo-api-key` |
| Paid | `pro-api.coingecko.com/api/v3/onchain` | `x-cg-pro-api-key` |

Builders combining CoinGecko with Jupiter, Helius or Birdeye in one script often copy a URL from one example and a header from another.

**Docs fix** (Authentication page, right under the error codes):

> 10010 or 10011 means your key and host do not match. A Demo key only works on `api.coingecko.com` with `x-cg-demo-api-key`. A paid key only works on `pro-api.coingecko.com` with `x-cg-pro-api-key`. Keyless requests use `api.geckoterminal.com/api/v2`, which has no `/onchain` segment in the path.

---

## 4. "Is there a Rust client?"

**Answer.** Not an official one. CoinGecko publishes official SDKs for TypeScript (`@coingecko/coingecko-typescript`, v9.1.0) and Python (`coingecko-sdk`, v5.1.0). The most-downloaded Rust crate, `coingecko`, is community-maintained (ecklf/coingecko-rs), last updated February 2025, and does not cover the onchain endpoints. Solana programs and bots are often written in Rust, so this question comes up a lot.

**Docs fix** (SDK page):

> Official SDKs: TypeScript and Python. For Rust, call the REST API directly with `reqwest` and `serde`. Every onchain response follows the JSON:API shape (`data.attributes`, `data.relationships`), so one generic struct per resource type covers it.

Follow-up worth doing: a 40-line Rust example for top pools by token. It would close this question for good.

---

## 5. Gotcha: reserves are not exit liquidity

**Answer.** `reserve_in_usd` is the right number for "how big is this pool". Builders use it as "how much can I sell", and that is a different number. Most Solana liquidity is concentrated (Orca Whirlpool, Meteora DLMM, Raydium CLMM), and sales route across many venues. On 9 Dec, JUP could absorb a sale 5.9x larger at 1% impact than constant-product math on its reserves suggests. WIF only 1.4x.

**Docs fix** (field description for `reserve_in_usd`):

> Total value locked in the pool, in USD. This is not the amount you can trade without moving the price. For that, use a swap quote. See the recipe [How Much of a Solana Token Can You Actually Sell?](https://github.com/seedless-labs/solana-exit-liquidity).

---

Made by Francis (@francis_codex), Seedless Labs. Recipe and code: github.com/seedless-labs/solana-exit-liquidity
