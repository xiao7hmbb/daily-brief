# Deal discovery pilot

Lowvyn and Reddit are optional **lead sources only**. The new adapter never
copies third-party price histories, raw deal lists, or Reddit user content
into the price ledger. Only a directly fetched, independently verified
Canadian retailer product quote may enter the existing normalization,
selection and history pipeline.

## Activation

The normal daily build remains unchanged unless all applicable authorization
flags are set. Do not set these flags merely because an endpoint is public.

- LOWVYN_DISCOVERY_APPROVED=1: obtain confirmation that recurring limited
  discovery for a public independent comparison site is permitted.
  The pilot calls get_deals once per run, does not call get_price_history,
  and caps retained leads at 20. Use licensed REST access for bulk usage.
- REDDIT_DISCOVERY_APPROVED=1: obtain explicit Reddit Data API approval for
  this use case. Configure REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET via
  repository secrets only, never committed files. Two subreddit queries,
  ten posts each, within 48 hours. No RSS scraping or direct HTML scraping.
- DEAL_DISCOVERY_APPROVED_RETAILERS: comma-separated exact retailer names
  for which automated access has been checked and permitted. Empty by
  default. No redirects, bypasses or retries of blocked hosts.

Each source records not authorized, searched or failed, actual distinct
leads, attempted quotes, accepted counts and rejection reasons. A zero
result is different from a source that did not run. Initial pilot budget is
one merchant product per retailer across both sources per build. The
verifier respects robots.txt and pacing, rejects ambiguous product or offer,
unknown marketplace seller, missing explicit CAD reference, conditional
offers, uncertain stock, unclear condition and discounts <=15%. It accepts
only conservative single-product JSON-LD offers with explicit prices; many
real retailer pages will need a separate, permission-compliant adapter.
Missing expiry is not fabricated.

## Validation

python -m unittest discover -s tests -p 'test_deal_discovery.py' -v

Fixtures are synthetic; passing tests does not establish live retailer or
provider coverage. The pilot must be tested with actual authorized access
before enabling daily execution. The existing Best Buy, Bidou RSS,
supplemental research and daily publication schedule remain in place.

Lowvyn: https://lowvyn.com/docs/mcp and https://lowvyn.com/legal/api-terms
Reddit: https://support.reddithelp.com/hc/en-us/articles/42728983564564-Responsible-Builder-Policy
