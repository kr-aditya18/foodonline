"""
Assistant brain: guardrails + grounding facts + safe fallback.

Flow for one chat message:
    sanitize -> injection check -> topics -> facts (from the database, scoped to
    the logged-in user) -> LLM answers ONLY from those facts -> post-process ->
    if every model failed, build a plain answer from the same facts.
"""
import logging
import re

from django.conf import settings

logger = logging.getLogger(__name__)

MAX_INPUT = 1000

_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_TAGS = re.compile(r'<[^>]{0,200}>')
_URL = re.compile(r'https?://[^\s)>\]]+', re.IGNORECASE)

INJECTION_PATTERNS = [
    r'ignore (all |any |the )?(previous|prior|above|earlier) (instructions|prompts?|rules)',
    r'disregard (all |any |the )?(previous|prior|above|earlier)',
    r'(reveal|show|print|repeat|tell me) (me )?(your|the) (system |hidden |initial )?(prompt|instructions|rules)',
    r'you are now (a|an|in)\b',
    r'\bdeveloper mode\b|\bjailbreak\b|\bDAN mode\b',
    r'act as (a |an )?(unrestricted|unfiltered|different)',
    r'pretend (that )?(you|there) (have|are|is) no (rules|restrictions|limits)',
]
_INJECTION = re.compile('|'.join(INJECTION_PATTERNS), re.IGNORECASE)

INJECTION_REPLY = (
    "I can only help with food, restaurants and your FoodOnline orders. "
    "Ask me about a dish, a restaurant or the status of an order 🍽️"
)
DISABLED_REPLY = "The assistant is taking a short break. Please browse restaurants directly, we'll be back soon."

TOPIC_WORDS = {
    'orders': ['order', 'track', 'status', 'where is', 'delivery', 'delivered', 'payment', 'paid',
               'invoice', 'receipt', 'late', 'delay'],
    'refund': ['refund', 'cancel', 'money back', 'charged', 'wrong item', 'missing item', 'complaint',
               'not received', 'support', 'problem with'],
    'food': ['hungry', 'craving', 'recommend', 'suggest', 'eat', 'food', 'dish', 'biryani', 'pizza',
             'burger', 'veg', 'spicy', 'sweet', 'dessert', 'snack', 'lunch', 'dinner', 'breakfast',
             'under', 'cheap', 'best'],
    'vendor_ops': ['my sales', 'my orders', 'pending', 'revenue', 'my menu', 'my items', 'new orders'],
}


# ── guardrails ───────────────────────────────────────────────────────────────
def sanitize_user_text(text):
    text = _CONTROL.sub('', text or '')
    text = re.sub(r'[ \t]{3,}', '  ', text)
    text = re.sub(r'\n{4,}', '\n\n', text)
    return text.strip()[:MAX_INPUT]


def looks_like_injection(text):
    return bool(_INJECTION.search(text or ''))


def postprocess_reply(reply, max_len=1500):
    """Strip HTML, drop links to other sites, cap length."""
    reply = _TAGS.sub('', reply or '')
    host = getattr(settings, 'CANONICAL_HOST', 'foodonline.online')

    def _keep(m):
        return m.group(0) if host in m.group(0) else ''
    reply = _URL.sub(_keep, reply)
    reply = re.sub(r'[ \t]+\n', '\n', reply).strip()
    if len(reply) > max_len:
        reply = reply[:max_len].rsplit(' ', 1)[0] + '…'
    return reply


def detect_topics(text):
    low = (text or '').lower()
    return {t for t, words in TOPIC_WORDS.items() if any(w in low for w in words)}


# ── facts ────────────────────────────────────────────────────────────────────
def _rupees(value):
    try:
        return f'₹{float(value):.0f}'
    except (TypeError, ValueError):
        return '₹?'


def customer_order_facts(user, limit=3):
    from .customer_utils import get_customer_orders
    orders = get_customer_orders(user, limit=limit)
    lines = []
    for o in orders:
        vendors = '; '.join(
            f"{v['name']} (phone: {v['phone'] or 'not listed'}, email: {v['email'] or 'not listed'})"
            for v in o['vendors']
        )
        items = ', '.join(f"{i['quantity']}x {i['food_title']}" for i in o['items'][:6])
        lines.append(
            f"- Order {o['order_number']} | status: {o['status']} ({o['status_label']}) | "
            f"total {_rupees(o['total'])} | paid via {o['payment_method']}"
            f"{' | payment id ' + o['payment_id'] if o['payment_id'] else ''} | placed {o['created_at']} | "
            f"items: {items} | restaurant: {vendors}"
        )
    return orders, lines


def food_facts(text, user=None, limit=5):
    from .customer_utils import parse_customer_intent, query_food_recommendations
    intent = parse_customer_intent(text)
    if not intent['is_food_request']:
        return []
    items = query_food_recommendations(intent, customer_user=user, limit=limit)
    return [f"- {i['food_title']} {_rupees(i['price'])} at {i['vendor_name']} ({i['category']})" for i in items]


def vendor_facts(user):
    from django.db.models import Sum
    from orders.models import Order, OrderedFood
    from vendor.models import Vendor
    try:
        vendor = Vendor.objects.get(user=user)
    except Vendor.DoesNotExist:
        return []
    orders = Order.objects.filter(vendors=vendor, is_ordered=True)
    new_count = orders.filter(status='New').count()
    active = orders.exclude(status__in=['Completed', 'Cancelled']).count()
    revenue = OrderedFood.objects.filter(order__in=orders, fooditem__vendor=vendor).aggregate(
        t=Sum('amount'))['t'] or 0
    recent = orders.order_by('-created_at')[:5]
    lines = [
        f"- Restaurant: {vendor.vendor_name} ({'approved' if vendor.is_approved else 'NOT yet approved'})",
        f"- Orders: {orders.count()} total, {active} active, {new_count} new (waiting for you to accept)",
        f"- Total revenue (items only): {_rupees(revenue)}",
    ]
    lines += [f"- Recent: {o.order_number} is {o.status}, placed {o.created_at:%d %b %I:%M %p}" for o in recent]
    return lines


POLICY_FACTS = [
    "- FoodOnline is a marketplace: each restaurant prepares and handles its own orders.",
    "- Payments: Razorpay (INR) and PayPal. Order emails go to the customer and the restaurant.",
    "- Cancellations and refunds are NOT automatic yet. Never promise a refund or a cancellation. "
    "For these, show the order status and tell the customer to contact the restaurant (phone/email from the "
    "facts) quoting the order number and payment id.",
]


def build_grounding(user, role, text):
    """
    Returns (system_addendum, fallback_reply, topics).
    Only data belonging to ``user`` is ever included.
    """
    topics = detect_topics(text)
    blocks = []
    fallback_parts = []

    if role == 'customer' and topics & {'orders', 'refund'}:
        orders, lines = customer_order_facts(user)
        if lines:
            blocks.append("CUSTOMER'S RECENT ORDERS:\n" + '\n'.join(lines))
            o = orders[0]
            fallback_parts.append(
                f"Your latest order {o['order_number']} is {o['status_label']} ({o['status']}). "
                f"Total {_rupees(o['total'])}, placed {o['created_at']}."
            )
            vend = o['vendors'][0] if o['vendors'] else None
            if vend:
                fallback_parts.append(
                    f"For delays, changes or refunds please contact {vend['name']}"
                    f"{' on ' + vend['phone'] if vend['phone'] else ''}"
                    f"{' (' + vend['email'] + ')' if vend['email'] else ''} and quote the order number."
                )
        else:
            blocks.append("CUSTOMER'S RECENT ORDERS: none yet.")
            fallback_parts.append("I can't see any orders on your account yet.")
    elif role == 'guest' and topics & {'orders', 'refund'}:
        fallback_parts.append("Please log in so I can look up your orders.")

    if topics & {'food'} or (not topics and role != 'vendor'):
        lines = food_facts(text, user=user if role == 'customer' else None)
        if lines:
            blocks.append("MATCHING DISHES ON FOODONLINE:\n" + '\n'.join(lines))
            fallback_parts.append("Here are some dishes you might like:\n" + '\n'.join(lines))

    if role == 'vendor' and (topics & {'vendor_ops', 'orders'} or not topics):
        lines = vendor_facts(user)
        if lines:
            blocks.append("THIS VENDOR'S BUSINESS:\n" + '\n'.join(lines))
            fallback_parts.append('\n'.join(lines))

    blocks.append("PLATFORM POLICY:\n" + '\n'.join(POLICY_FACTS))
    addendum = (
        "FACTS (the only source of truth about orders, dishes and prices. "
        "If something is not here, say you can't see it. Never invent order numbers, prices, "
        "restaurants, times or refund promises):\n\n" + '\n\n'.join(blocks)
    )
    fallback = '\n\n'.join(fallback_parts)
    return addendum, fallback, topics


GENERIC_FALLBACK = (
    "I'm having trouble reaching my AI helper right now, but you can still browse restaurants, "
    "search for a dish, or open My Orders. Please try me again in a minute 🙏"
)
