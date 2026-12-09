#!/usr/bin/env python3
"""How much of a Solana token can you actually sell?

CoinGecko finds the token, its USD price and its pools.
Jupiter quotes measure what a sale really returns.
The gap between the two is the point.

Usage:
  python3 exit_liquidity.py <token_mint> [--impact 1,2,5] [--json]

Keys (all optional):
  COINGECKO_DEMO_API_KEY  -> api.coingecko.com      (free Demo plan)
  COINGECKO_PRO_API_KEY   -> pro-api.coingecko.com  (paid plans)
  neither                 -> api.geckoterminal.com  (keyless public API)
Standard library only. No installs.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
JUP_QUOTE = "https://lite-api.jup.ag/swap/v1/quote"
REF_USD = 10.0        # reference sale size, small enough to have ~no impact
MAX_USD = 50_000_000  # stop searching past this size
UA = {"User-Agent": "solana-exit-liquidity/1.0", "Accept": "application/json"}


def coingecko():
    """Return (onchain base url, headers) for whichever key is set."""
    pro, demo = os.getenv("COINGECKO_PRO_API_KEY"), os.getenv("COINGECKO_DEMO_API_KEY")
    if pro:
        return "https://pro-api.coingecko.com/api/v3/onchain", {**UA, "x-cg-pro-api-key": pro}, "pro"
    if demo:
        return "https://api.coingecko.com/api/v3/onchain", {**UA, "x-cg-demo-api-key": demo}, "demo"
    return "https://api.geckoterminal.com/api/v2", UA, "keyless"


def get(url, headers=UA, tries=5):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and n < tries - 1:
                time.sleep(2 ** n * 3)  # keyless + lite APIs are rate limited, back off
                continue
            if e.code in (400, 404):
                return None
            raise
    return None


def token_and_pools(mint):
    base, headers, plan = coingecko()
    t = get(f"{base}/networks/solana/tokens/{mint}", headers)
    if not t:
        sys.exit(f"token {mint} not found on CoinGecko onchain")
    a = t["data"]["attributes"]
    p = get(f"{base}/networks/solana/tokens/{mint}/pools?include=dex", headers) or {"data": []}
    pools = [{
        "name": x["attributes"]["name"],
        "dex": x["relationships"]["dex"]["data"]["id"],
        "reserve_usd": float(x["attributes"]["reserve_in_usd"] or 0),
        "volume_24h_usd": float(x["attributes"]["volume_usd"]["h24"] or 0),
    } for x in p["data"][:5]]
    return {
        "symbol": a["symbol"], "name": a["name"], "decimals": int(a["decimals"]),
        "price_usd": float(a["price_usd"] or 0),
        "total_reserve_usd": float(a.get("total_reserve_in_usd") or 0),
        "plan": plan,
    }, pools


def reserve_estimate(total_reserve_usd, impact):
    """Constant-product guess: half the reserve is the token side, x = r*i/(1-i)."""
    i = impact / 100
    return total_reserve_usd / 2 * i / (1 - i)


class Quoter:
    """Sells the token for USDC on Jupiter at a given USD size. Caches every quote."""

    def __init__(self, mint, decimals, price_usd):
        self.mint, self.decimals, self.price = mint, decimals, price_usd
        self.cache, self.calls, self.route = {}, 0, {}

    def out_per_token(self, usd):
        atomic = int(usd / self.price * 10 ** self.decimals)
        if atomic < 1:
            return None
        if atomic in self.cache:
            return self.cache[atomic]
        q = get(f"{JUP_QUOTE}?" + urllib.parse.urlencode({
            "inputMint": self.mint, "outputMint": USDC, "amount": atomic, "slippageBps": 50}))
        self.calls += 1
        time.sleep(0.35)
        rate = None
        if q and q.get("outAmount"):
            rate = (int(q["outAmount"]) / 1e6) / (atomic / 10 ** self.decimals)
            self.route[atomic] = sorted({h["swapInfo"]["label"] for h in q.get("routePlan", [])})
        self.cache[atomic] = rate
        return rate


def measure(quoter, levels):
    """Largest USD sale whose impact (vs a $10 reference sale) stays at or under each level."""
    ref = quoter.out_per_token(REF_USD)
    if not ref:
        return None, {}
    impact = lambda usd: (1 - (quoter.out_per_token(usd) or 0) / ref) * 100

    # walk up by doubling until we pass the biggest level, remembering each step
    steps, usd = [], REF_USD
    while usd <= MAX_USD:
        steps.append((usd, impact(usd)))
        if steps[-1][1] > max(levels):
            break
        usd *= 2

    out = {}
    for lvl in levels:
        lo = max((u for u, i in steps if i <= lvl), default=None)
        hi = min((u for u, i in steps if i > lvl), default=None)
        if lo is None:
            out[lvl] = 0.0
            continue
        if hi is None:
            out[lvl] = lo  # never crossed the level inside MAX_USD
            continue
        for _ in range(7):  # bisect the bracket to within ~1%
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if impact(mid) <= lvl else (lo, mid)
        out[lvl] = lo
    return ref, out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    mint = args[0]
    levels = [1.0, 2.0, 5.0]
    if "--impact" in sys.argv:
        levels = [float(x) for x in sys.argv[sys.argv.index("--impact") + 1].split(",")]
        mint = next(a for a in sys.argv[1:] if not a.startswith("--") and a != sys.argv[sys.argv.index("--impact") + 1])

    token, pools = token_and_pools(mint)
    if not token["price_usd"]:
        sys.exit("no USD price on CoinGecko for this token")
    quoter = Quoter(mint, token["decimals"], token["price_usd"])
    ref, real = measure(quoter, levels)
    if ref is None:
        sys.exit("Jupiter has no route from this token to USDC")

    top = real[max(levels)]
    quoter.out_per_token(top)  # usually cached already
    at_top = int(top / quoter.price * 10 ** quoter.decimals)
    rows = [{
        "impact_pct": lvl,
        "reserve_estimate_usd": round(reserve_estimate(token["total_reserve_usd"], lvl), 2),
        "real_quote_usd": round(real[lvl], 2),
    } for lvl in levels]
    result = {"token": {**token, "mint": mint}, "top_pools": pools, "sellable": rows,
              "jupiter_quotes": quoter.calls, "route_at_top_level": quoter.route.get(at_top, [])}

    if "--json" in sys.argv:
        print(json.dumps(result, indent=2))
        return

    print(f"\n{token['name']} ({token['symbol']})  ${token['price_usd']:.10g}  "
          f"total pool reserves ${token['total_reserve_usd']:,.0f}  [coingecko: {token['plan']}]")
    print("\ntop pools (CoinGecko)")
    for p in pools:
        print(f"  {p['name']:<22} {p['dex']:<18} reserve ${p['reserve_usd']:>14,.0f}  24h vol ${p['volume_24h_usd']:>14,.0f}")
    print("\nhow much can you sell before the price drops by...")
    print(f"  {'impact':>7}  {'reserve estimate':>18}  {'real (Jupiter quote)':>22}  {'gap':>6}")
    for r in rows:
        est, act = r["reserve_estimate_usd"], r["real_quote_usd"]
        gap = f"{act / est:.1f}x" if est else "-"
        print(f"  {r['impact_pct']:>6g}%  ${est:>17,.0f}  ${act:>21,.0f}  {gap:>6}")
    print(f"\n{quoter.calls} Jupiter quotes. route for the {max(levels):g}% sale: {', '.join(result['route_at_top_level']) or '-'}\n")


if __name__ == "__main__":
    main()
