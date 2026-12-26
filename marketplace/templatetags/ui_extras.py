"""Template helpers for the new UI: inline SVG icons and restaurant tile icon/tint."""
from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

_ICONS = {'pin': '<path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>', 'star': '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>', 'bag': '<path d="M6 7h12l1 13H5z"/><path d="M9 7a3 3 0 0 1 6 0"/>', 'cart': '<circle cx="9" cy="20" r="1.4"/><circle cx="18" cy="20" r="1.4"/><path d="M3 4h2.5l2.2 11h10.6l2-8H6.5"/>', 'bell': '<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 21a2 2 0 0 0 4 0"/>', 'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>', 'moon': '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>', 'menu': '<path d="M4 7h16M4 12h16M4 17h16"/>', 'x': '<path d="M6 6l12 12M18 6L6 18"/>', 'search': '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>', 'check': '<path d="M5 12.5l4.5 4.5L19 7.5"/>', 'user': '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>', 'wallet': '<path d="M4 7h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4z"/><path d="M4 7V6a2 2 0 0 1 2-2h10"/><circle cx="16" cy="13.5" r="1.2"/>', 'bowl': '<path d="M3 12h18a9 9 0 0 1-18 0z"/><path d="M8 8c0-2 2-2 2-4M13 8c0-2 2-2 2-4"/>', 'cup': '<path d="M5 8h11v6a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5z"/><path d="M16 9h2a2.5 2.5 0 0 1 0 5h-2M8 3c0 1.5 1.5 1.5 1.5 3"/>', 'slice': '<path d="M4 5c5-2.5 11-2.5 16 0L12 21z"/><circle cx="10" cy="9" r="1"/><circle cx="14" cy="11" r="1"/>', 'leaf': '<path d="M5 19C5 10 10 5 20 4c0 10-5 15-14 15z"/><path d="M5 19c3-5 6-8 10-10"/>', 'flame': '<path d="M12 3c1 4 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 .3 1.5 1 2 1.8 2C10 8 11 5 12 3z"/>', 'clock': '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>', 'plus': '<path d="M12 5v14M5 12h14"/>', 'trash': '<path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/>', 'edit': '<path d="M4 20h4L19 9l-4-4L4 16z"/>', 'chev': '<path d="M9 6l6 6-6 6"/>', 'send': '<path d="M4 12l16-8-6 16-3-7z"/>', 'chat': '<path d="M4 5h16v11H9l-5 4z"/>', 'receipt': '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/>', 'store': '<path d="M4 9l1.5-5h13L20 9"/><path d="M4 9c0 1.5 1.3 2.5 2.7 2.5S9.3 10.5 9.3 9c0 1.5 1.3 2.5 2.7 2.5s2.7-1 2.7-2.5c0 1.5 1.3 2.5 2.7 2.5S20 10.5 20 9"/><path d="M5 12v8h14v-8"/>', 'logout': '<path d="M10 4H5v16h5M15 8l4 4-4 4M19 12H9"/>', 'list': '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>', 'tag': '<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1"/>', 'play': '<path d="M7 4l13 8-13 8z"/>', 'up': '<path d="M6 15l6-6 6 6"/>', 'down': '<path d="M6 9l6 6 6-6"/>'}


@register.simple_tag
def icon(name, size=20):
    path = _ICONS.get(name, '')
    return format_html(
        '<svg width="{0}" height="{0}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{1}</svg>', size, mark_safe(path))


_WORDS = (
    ('bowl', ('biryani', 'rice', 'curry bowl', 'thali', 'noodle', 'soup')),
    ('cup', ('coffee', 'cafe', 'tea', 'bake', 'dessert', 'juice', 'shake', 'drink')),
    ('slice', ('pizza', 'pasta', 'burger', 'sandwich', 'italian')),
    ('leaf', ('salad', 'green', 'wrap', 'vegan', 'healthy', 'bowl')),
)


@register.filter
def vicon(text):
    """Pick a tile icon from the restaurant name and cuisine words. Falls back to a flame."""
    t = str(text or '').lower()
    for name, words in _WORDS:
        if any(w in t for w in words):
            return name
    return 'flame'


@register.filter
def tint(n):
    """1..5 colour tint from any number (id or loop counter)."""
    try:
        return (int(n) % 5) + 1
    except (TypeError, ValueError):
        return 1


@register.simple_tag
def wallet_points(user):
    """Wallet balance for the header chip. Never raises."""
    try:
        if user.is_authenticated and getattr(user, 'role', None) == 2:
            from promotions.wallet import balance_of
            return int(balance_of(user))
    except Exception:
        pass
    return None
