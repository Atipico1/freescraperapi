# What the free tiers are worth

[한국어](FREE_TIER_VALUE.ko.md)

**Add the keys and you get about $49 of paid-equivalent usage every month, free.** That counts only providers called live with a real key and routed in the default `free_only` mode. It is the sum of each monthly free allowance priced at that provider's own pay-as-you-go rate (list prices, December 2026). It is not cash in your pocket. It is what the same calls would cost if you paid for them.

| Basis | Per month (USD) |
| --- | ---: |
| Verified live, default routing, Keenable left out | **$48.88** |
| Same, but counting Keenable's 100,000 requests at its $4 per 1,000 list price | $448.88 |
| Only the social providers verified live (Scrape.ly, ToolzerHub, Supadata) | $5.76 |
| Social providers not yet verified (API Direct, Apify), if you add their keys | +$41.05 |
| Every provider below, verified or not | $508.92 |

Keenable is shown apart because one provider would otherwise be 80% of the total, and a request that cheap on its own may not be worth $4 per 1,000 to you. Bluesky and Jina Reader are free without a key and unlimited, and have no price to convert, so they are not counted.

## The table

Each row is one monthly allowance that renews, counted once. Signup credits, trials and allowances with no confirmed refill are left out. The value is `allowance × unit price`, where the unit price is the provider's public pay-as-you-go or entry-plan price. "Live" means called with a real key on 5 December 2026 (see [PROVIDERS.md](PROVIDERS.md)).

| Provider | Monthly allowance | Unit price used | Value | Live | Notes |
| --- | --- | --- | ---: | :---: | --- |
| Decodo | 10,000 pages | $19 per 38,000 | $5.00 | ✅ | |
| Firecrawl | 1,000 credits | $19 per 5,000 | $3.80 | ✅ | |
| Tavily | 1,000 credits | $0.008 each | $8.00 | ✅ | basic search = 1 credit |
| Scrape.ly | $5 credit | face value | $5.00 | ✅ | social |
| ToolzerHub | 100 credits | $1.90 per 1,000 | $0.19 | ✅ | social |
| Supadata | 100 credits | $17 per 3,000 | $0.57 | ✅ | social |
| Geonode | 1,500 requests | $0.20 per 1,000 | $0.30 | ✅ | |
| ScraperAPI | 1,000 credits | $49 per 100,000 | $0.49 | ✅ | |
| ScrapingAnt | 10,000 credits | $19 per 100,000 | $1.90 | ✅ | |
| Browserbase | 1,000 fetches + 1 browser hour | $1 per 1,000 fetches, $0.12 per hour | $1.12 | ✅ | its search allowance is not counted |
| Exa | $10 credit | face value | $10.00 | ✅ | |
| Parallel | $5 credit | face value | $5.00 | ✅ | the monthly credit needs a card on file |
| ZenRows | 5,000 credits | $19 per 45,000 | $2.11 | ✅ | |
| Nimble | 5,000 requests | $1 per 1,000 | $5.00 | ✅ | estimate: assumes the basic extract price applies to all of them |
| cloro | 500 credits | $30 per 37,500 | $0.40 | ✅ | |
| **Subtotal, live** | | | **$48.88** | | |
| Keenable | 100,000 requests | $4 per 1,000 | $400.00 | ✅ | list price of pay-as-you-go; shown separately |
| Bright Data | 5,000 requests | $1.50 per 1,000 | $7.50 | ✅ | live, but may bill, so not used in `free_only` and left out of the headline |
| API Direct | 143 endpoint allowances | each endpoint's price | $36.05 | ⏸ | social |
| Apify | $5 credit | face value | $5.00 | ⏸ | social |
| Brave Search | $5 credit | face value | $5.00 | ⏸ | |
| SerpApi | 250 searches | $25 per 1,000 | $6.25 | ⏸ | |
| HasData | 1,000 credits | $49 per 200,000 | $0.25 | ⏸ | |
| **Total, all rows** | | | **$508.92** | | |

## How to read it

- **Sources.** Allowances and prices come from each provider's public pricing page, listed row by row in [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) (Korean). Prices change. Check the page before relying on a number.
- **What is an estimate.** Nimble's unit price, the Browserbase mix of fetches and browser time, and API Direct's per-endpoint sum are modelling choices, marked above. Everything else is a published price times a published allowance.
- **What is not counted.** Signup credits (for example Steel, Zyte, TikHub), trials, allowances without a confirmed monthly refill (for example Linkup, Serper), daily public APIs, and keyless access. Minimum purchases, hosting, tax and how much of each allowance you really use are also ignored.
- **Why throughput is not added up.** An HTTP request, a social record, a browser hour and a credit are different things, so this page adds dollars, never requests.
- **Social alone is small.** The free social tiers are tight. Verified live they come to about $6 a month plus unlimited Bluesky. The social strength of this tool is that it keeps all of them under their limits and fails over between them, not that the allowances are large.
