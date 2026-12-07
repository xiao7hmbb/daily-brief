"""Validate and merge verified research using the production deal importer."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

import policy
import edition_features
import supplemental_deals as importer

TAIPEI = ZoneInfo('Asia/Taipei')
CHANNELS = ('offers', 'price_observations')


def prepare(current, candidates, now, *, include_groceries=True):
    existing_stamp = importer.stamp(current.get('generated_at'))
    same_day = (
        existing_stamp is not None
        and existing_stamp.astimezone(TAIPEI).date() == now.astimezone(TAIPEI).date()
        and existing_stamp != importer.stamp('2026-12-04T01:04:15.577Z')
    )
    previous = current if same_day else {}
    result = {'version': 1, 'generated_at': now.isoformat()}
    selected = set()
    rejected = Counter()
    accepted = defaultdict(Counter)
    incoming = {key: list(candidates.get(key, [])) for key in CHANNELS}
    for row in candidates.get('listings', []):
        if not isinstance(row, dict):
            rejected['invalid row'] += 1
            continue
        price = importer.number(row.get('price'))
        reference = importer.number(row.get('regular_price'))
        if not price or (row.get('regular_price') is not None and (not reference or reference < price)):
            rejected['invalid price arithmetic'] += 1
            continue
        if reference and round((reference-price)*100)*100 > round(reference*100)*15:
            incoming['offers'].append(dict(row, saving_cad=round(reference-price, 2)))
        elif row.get('source_type')=='grocery_listing':
            incoming['price_observations'].append({k:v for k,v in row.items() if k not in ('regular_price','saving_cad')})
        else:
            rejected['missing reference or discount <=15%'] += 1
    for channel in CHANNELS:
        listings = {}
        for row in [*previous.get(channel, []), *incoming[channel]]:
            reason = []
            article = importer.normalize(row, now, policy.score, reason, observation_only=channel=='price_observations')
            if article is None:
                rejected[reason[0]] += 1
                continue
            if not include_groceries and edition_features.is_grocery(article['deal']):
                rejected['grocery collection disabled'] += 1
                continue
            key = importer.listing_identity(article)
            if key in selected:
                rejected['already recorded as a deal'] += 1
                continue
            if key in listings:
                rejected['duplicate listing'] += 1
                if importer.stamp(row['observed_at']) < importer.stamp(listings[key]['observed_at']):
                    continue
            listings[key] = row
        if len(listings) > 1000:
            raise ValueError(f'{channel} exceeds the production limit of 1000')
        selected.update(listings)
        result[channel] = list(listings.values())
        for row in result[channel]:
            accepted[row['retailer']][channel] += 1
    for key in ('research', 'research_platforms'):
        merged = {**(previous.get(key) or {}), **(candidates.get(key) or {})}
        if merged:
            result[key] = merged
    return result, {'by_retailer': accepted, 'excluded': rejected}


def read_batch(path):
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict) or any(not isinstance(value.get(key, []), list) for key in (*CHANNELS, 'listings')):
        raise ValueError(f'{path.name} must contain a JSON object with listing arrays')
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--current', required=True, type=Path, help='Current main branch JSON')
    parser.add_argument('--candidates', required=True, type=Path, help='Verified quotes in the existing JSON schema')
    parser.add_argument('--output', required=True, type=Path, help='Validated merged JSON')
    args = parser.parse_args()
    now = datetime.now(TAIPEI)
    batch, summary = prepare(read_batch(args.current), read_batch(args.candidates), now, include_groceries=edition_features.GROCERIES_ENABLED)
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=args.output.parent, delete=False) as out:
        output = Path(out.name)
        json.dump(batch, out, ensure_ascii=False, indent=2)
        out.write('\n')
    try:
        observations = []
        offers, report = importer.load(now, policy.score, path=output, price_only=observations)
        if report['status']!='loaded' or len(offers)!=len(batch['offers']) or len(observations)!=len(batch['price_observations']):
            raise ValueError('Merged output failed production importer validation')
        output.replace(args.output)
    finally:
        output.unlink(missing_ok=True)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
