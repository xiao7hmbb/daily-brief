import datetime as dt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import dispatch_daily
from prepare_deals import prepare

NOW = dt.datetime(2026, 12, 6, 10, tzinfo=dt.timezone.utc)
QUOTE = {
    'title': 'Red Seedless Grapes', 'retailer': 'Loblaws',
    'url': 'https://www.loblaws.ca/en/food/c/27985',
    'currency': 'CAD', 'price': 2.99, 'observed_at': NOW.isoformat(),
    'source_type': 'grocery_listing', 'package_size': 'Variable weight', 'price_unit': 'lb',
    'availability': 'unknown', 'condition': 'new', 'location': 'Toronto',
    'offer_terms': 'Participating locations', 'evidence': 'Fixture listing shows C$2.99/lb.',
}


class SupplementalPreparationTests(unittest.TestCase):
    def test_merge_keeps_newest_quote_and_omits_previous_day(self):
        old = dict(QUOTE, observed_at=(NOW-dt.timedelta(hours=1)).isoformat(), price=3.25)
        source = {'generated_at': NOW.isoformat(), 'price_observations': [old]}
        batch, report = prepare(source, {'price_observations': [QUOTE]}, NOW)
        self.assertEqual(batch['price_observations'], [QUOTE])
        self.assertEqual(report['excluded']['duplicate listing'], 1)
        batch, _ = prepare(source, {}, NOW+dt.timedelta(days=1))
        self.assertEqual(batch['price_observations'], [])

    def test_discount_takes_precedence_over_price_only(self):
        offer = dict(QUOTE, regular_price=4, saving_cad=1.01)
        batch, report = prepare({}, {'offers': [offer], 'price_observations': [QUOTE]}, NOW)
        self.assertEqual(batch['offers'], [offer])
        self.assertEqual(batch['price_observations'], [])
        self.assertEqual(report['excluded']['already recorded as a deal'], 1)

    def test_script_assigns_prices_and_calculates_savings(self):
        discounted = dict(QUOTE, regular_price=4)
        low_discount = dict(QUOTE, title='Green Seedless Grapes', price=3.40, regular_price=4)
        batch, _ = prepare({}, {'listings': [discounted, low_discount]}, NOW)
        self.assertEqual(batch['offers'][0]['saving_cad'], 1.01)
        self.assertEqual(batch['price_observations'][0]['title'], low_discount['title'])
        self.assertNotIn('regular_price', batch['price_observations'][0])

    def test_dispatch_reuses_matching_workflow_run(self):
        with patch.object(dispatch_daily, 'runs', return_value=[{'id': 123}]), patch.object(dispatch_daily, 'gh') as gh:
            self.assertEqual(dispatch_daily.dispatch('a'*40), {'id': 123})
        gh.assert_not_called()

    def test_dispatch_refuses_changed_main(self):
        with patch.object(dispatch_daily, 'runs', return_value=[]), patch.object(dispatch_daily, 'gh', return_value='changed') as gh:
            with self.assertRaises(SystemExit):
                dispatch_daily.dispatch('a'*40)
        gh.assert_called_once()
