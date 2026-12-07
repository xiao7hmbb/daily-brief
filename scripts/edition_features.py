"""Reversible switches for optional Daily Brief sections."""

GROCERIES_ENABLED = False
FUEL_ENABLED = False


def is_grocery(deal):
    return deal.get('product_category') == 'Groceries' or deal.get('source_type') == 'grocery_listing'


def public_edition(edition):
    if GROCERIES_ENABLED:
        return edition
    visible = dict(edition)
    visible['articles'] = [a for a in edition.get('articles', []) if not is_grocery(a.get('deal') or {})]
    if 'deal_categories' in edition:
        visible['deal_categories'] = [c for c in edition['deal_categories'] if c != 'Groceries']
    return visible
