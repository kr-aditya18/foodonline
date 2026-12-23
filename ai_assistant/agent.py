"""
Role-aware, database-grounded agent.

Everything the agent says about food, prices, ratings, distances, orders and
tickets comes straight from the database, scoped to the logged-in user. The
language model is not needed for any of it, so answers cannot be invented.

Entry point: ``handle(request, role, text, payload)``. It returns a dict
(reply, cards, quick_replies, in_flow) or ``None`` when the message is not
something the agent handles (the normal grounded chat takes over then).

Actions with side effects (cancel an order, raise a ticket, move an order to
the next step, mark an item sold out) are never run from free text. The agent
*offers* them as buttons carrying a one-time token that is stored in the
server session; ``run_action`` only executes what was offered to that user.
"""
import logging
import re
import secrets
import time
from decimal import Decimal

from django.core.cache import cache
from django.db import transaction
from django.db.models import Avg, Count, Q

logger = logging.getLogger(__name__)

STATE_KEY = 'foi_agent'
ACTIONS_KEY = 'foi_agent_actions'
ACTION_TTL = 15 * 60
MAX_CARDS = 8

# ── Small text helpers ─────────────────────────────────────────────────────────

_STOP = set('''a an the i me my we you to for of and or in on at with some any want need
like give show find get please can could would is are am be it its this that these those
food something anything eat eating hungry craving crave looking look suggest recommend
under below less than within upto up rs rupees inr rating rated top best good near nearby
around from near today now tonight right order ordering buy dish dishes item items'''.split())

_NONVEG = re.compile(r'\b(chicken|mutton|lamb|fish|prawn|prawns|shrimp|egg|eggs|meat|beef|pork|keema|'
                     r'kebab|kabab|tikka masala|crab|seafood|bacon|ham|salami|pepperoni|non[\s-]?veg)\b', re.I)
_DAIRY = re.compile(r'\b(paneer|cheese|butter|cream|milk|curd|dahi|ghee|malai|khoya|mawa|lassi|raita|'
                    r'kheer|rabri|ice cream|yogurt|yoghurt|honey)\b', re.I)

_FOOD_SIGNALS = re.compile(
    r"\b(hungry|craving|crave|starving|recommend|suggest|food|eat|meal|dish|snack|lunch|dinner|breakfast|"
    r"veg|non[\s-]?veg|vegan|spicy|sweet|dessert|something|biryani|pizza|burger|cake|pasta|noodles|"
    r"paneer|chicken|mutton|dosa|thali|roll|momos|sandwich|ice cream|find me|show me|order something|"
    r"what should i (eat|order)|comfort|healthy|light|cheap|best rated|top rated|restaurant)\b", re.I)

_WALLET_SIGNALS = re.compile(r"\b(wallet|points?|offers? left|first[\s-]?order|my offers?|coupon|discount)\b", re.I)

_SUPPORT_SIGNALS = re.compile(
    r"\b(cancel|refund|money back|complain|complaint|wrong (item|order|food)|missing|not delivered|"
    r"never (came|arrived)|late|delay(ed)?|cold|stale|spoil(ed|t)|damaged|tickets?|charged twice|"
    r"payment (failed|issue|problem)|double charged|support|help with (my )?order|issue with)\b", re.I)

_VENDOR_SIGNALS = re.compile(
    r"\b(pending|new orders?|today'?s orders?|orders? (today|to|waiting)|accept|next status|advance|"
    r"sales|revenue|earn(ing|ings)?|sold out|out of stock|unavailable|available again|back in stock|"
    r"complaints?|tickets?|my menu|menu summary|how many (orders|items))\b", re.I)


def looks_like_food_request(text):
    return bool(_FOOD_SIGNALS.search(text or ''))


def looks_like_support_request(text):
    return bool(_SUPPORT_SIGNALS.search(text or ''))


def looks_like_vendor_request(text):
    return bool(_VENDOR_SIGNALS.search(text or ''))


def _rupees(v):
    try:
        return f'₹{float(v):.0f}'
    except (TypeError, ValueError):
        return '₹?'


def _state(request):
    return request.session.get(STATE_KEY) or {}


def _save_state(request, state):
    request.session[STATE_KEY] = state
    request.session.modified = True


def _clear_state(request):
    request.session.pop(STATE_KEY, None)
    request.session.modified = True


# ── One-time action tokens ─────────────────────────────────────────────────────

def _offer(request, user, action, label, **params):
    """Remember an action the agent offered; return a button the client can show."""
    store = request.session.get(ACTIONS_KEY) or {}
    now = time.time()
    store = {k: v for k, v in store.items() if v['exp'] > now}
    if len(store) > 40:
        store = dict(sorted(store.items(), key=lambda kv: kv[1]['exp'])[-40:])
    token = secrets.token_urlsafe(12)
    store[token] = {'action': action, 'params': params, 'uid': user.pk, 'exp': now + ACTION_TTL}
    request.session[ACTIONS_KEY] = store
    request.session.modified = True
    return {'label': label, 'token': token}


def run_action(request, user, role, token):
    """Execute an action that this session was offered. Returns a response dict."""
    store = request.session.get(ACTIONS_KEY) or {}
    entry = store.pop(token, None)
    request.session[ACTIONS_KEY] = store
    request.session.modified = True
    if not entry or entry['uid'] != user.pk or entry['exp'] < time.time():
        return _reply("That button has expired. Just ask me again and I'll set it up.")
    fn = ACTIONS.get(entry['action'])
    if not fn or not allowed_action(role, entry['action']):
        return _reply("I can't do that one.")
    try:
        return fn(request, user, role, **entry['params'])
    except Exception:
        logger.exception('[agent] action %s failed', entry['action'])
        return _reply("Something went wrong while doing that, nothing was changed. Please try again.")


def _reply(text, cards=None, quick=None, in_flow=False, actions=None, sources=None):
    return {'reply': text, 'cards': cards, 'quick_replies': quick or [],
            'in_flow': in_flow, 'actions': actions or [], 'sources': sources or []}


# ═══════════════════════════════════════════════════════════════════════════════
# CUSTOMER: FOOD FINDER
# ═══════════════════════════════════════════════════════════════════════════════

def _vocab():
    """Words that really exist in the menu (titles, categories). Cached 5 minutes."""
    words = cache.get('foi_vocab')
    if words is None:
        from menu.models import Category, FoodItem
        words = set()
        for t in FoodItem.objects.filter(is_available=True, vendor__is_approved=True) \
                .values_list('food_title', flat=True):
            words.update(w for w in re.findall(r'[a-z]{3,}', t.lower()))
        for c in Category.objects.values_list('category_name', flat=True):
            words.update(w for w in re.findall(r'[a-z]{3,}', c.lower()))
        words -= _STOP
        cache.set('foi_vocab', words, 300)
    return words


def parse_slots(text):
    """Pull diet, craving words, budget and rating wish out of a sentence."""
    from .customer_utils import MOOD_TO_KEYWORDS
    low = (text or '').lower()
    slots = {}

    if re.search(r'\bvegan\b', low):
        slots['diet'] = 'vegan'
    elif re.search(r'non[\s-]?veg|\bchicken\b|\bmutton\b|\bfish\b|\bprawn|\begg|\bmeat\b|\bkebab', low):
        slots['diet'] = 'nonveg'
    elif re.search(r'\bveg(etarian)?\b|\bpure veg\b|no meat', low):
        slots['diet'] = 'veg'
    elif re.search(r'\b(any|either|both|anything|no preference|doesn.?t matter)\b', low):
        slots['diet_any'] = True

    m = re.search(r'(?:under|below|less than|within|upto|up to|max|budget(?: of)?|<)\s*(?:rs\.?|₹|inr)?\s*(\d{2,5})', low) \
        or re.search(r'(?:rs\.?|₹)\s*(\d{2,5})', low) or re.search(r'(\d{2,5})\s*(?:rs|rupees|₹)', low)
    if m:
        slots['max_price'] = int(m.group(1))

    if re.search(r'\b(top|best|highly|high)[\s-]?rated\b|\b4\s*\+|\b4 stars?\b|good rating', low):
        slots['min_rating'] = 4.0

    kws = []
    for mood, words in MOOD_TO_KEYWORDS.items():
        if re.search(r'\b' + re.escape(mood) + r'\b', low):
            kws.extend(words)
    vocab = _vocab()
    for tok in re.findall(r'[a-z]{3,}', low):
        if tok in vocab and tok not in _STOP:
            kws.append(tok)
    seen = set()
    kws = [k for k in kws if not (k in seen or seen.add(k))]
    if kws:
        slots['keywords'] = kws[:12]
    elif re.search(r'\b(surprise me|anything|any food|whatever|you choose|your choice|popular)\b', low):
        slots['craving_any'] = True
    return slots


def _profile_location(user):
    try:
        from accounts.models import UserProfile
        prof = UserProfile.objects.get(user=user)
        return prof.location, (prof.city or '')
    except Exception:
        return None, ''


def _diet_ok(item, diet):
    blob = f'{item.food_title} {item.description} {item.category.category_name}'
    if diet == 'nonveg':
        return bool(_NONVEG.search(blob))
    if _NONVEG.search(blob):
        return False
    if diet == 'vegan' and _DAIRY.search(blob):
        return False
    return True


def find_foods(user, slots, point=None, exclude_ids=(), limit=MAX_CARDS):
    """Return (cards, notes). Rated dishes first, unrated ones only to fill up."""
    from django.contrib.gis.db.models.functions import Distance
    from menu.models import FoodItem
    from vendor.utils import is_open_now

    qs = FoodItem.objects.filter(is_available=True, vendor__is_approved=True) \
        .select_related('vendor', 'category', 'vendor__user_profile') \
        .annotate(avg_rating=Avg('reviews__rating', filter=Q(reviews__is_visible=True)),
                  n_reviews=Count('reviews', filter=Q(reviews__is_visible=True), distinct=True))
    if exclude_ids:
        qs = qs.exclude(pk__in=list(exclude_ids))
    if slots.get('max_price'):
        qs = qs.filter(price__lte=Decimal(slots['max_price']))
    if point is not None:
        qs = qs.annotate(dist=Distance('vendor__user_profile__location', point))

    notes = []
    kws = slots.get('keywords') or []
    base = qs
    if kws:
        kq = Q()
        for k in kws:
            kq |= Q(food_title__icontains=k) | Q(category__category_name__icontains=k) | Q(description__icontains=k)
        qs = qs.filter(kq)

    def materialise(queryset):
        rows = list(queryset[:400])
        # only restaurants that deliver to the customer's spot (unknown distance = keep)
        rows = [r for r in rows
                if getattr(r, 'dist', None) is None
                or r.dist.km <= (r.vendor.delivery_radius_km or 10)]
        diet = slots.get('diet')
        if diet:
            rows = [r for r in rows if _diet_ok(r, diet)]
        return rows

    rows = materialise(qs)
    if not rows and kws:
        notes.append("I couldn't find an exact match for what you described, so these are popular dishes that fit "
                     "your other choices.")
        rows = materialise(base)

    open_cache = {}

    def vendor_open(v):
        if v.pk not in open_cache:
            try:
                open_cache[v.pk] = bool(is_open_now(v))
            except Exception:
                open_cache[v.pk] = True
        return open_cache[v.pk]

    def kw_hits(r):
        blob = f'{r.food_title} {r.category.category_name} {r.description}'.lower()
        return sum(1 for k in kws if k in blob)

    def bayes(r):
        n = r.n_reviews or 0
        return ((float(r.avg_rating) * n) + 3.5 * 2) / (n + 2) if n else 0.0

    def dist_km(r):
        d = getattr(r, 'dist', None)
        return d.km if d is not None else 9999.0

    min_rating = slots.get('min_rating') or 0
    rated = [r for r in rows if (r.n_reviews or 0) > 0 and (not min_rating or float(r.avg_rating) >= min_rating)]
    unrated = [r for r in rows if (r.n_reviews or 0) == 0]
    rated.sort(key=lambda r: (-kw_hits(r), -bayes(r), dist_km(r)))
    unrated.sort(key=lambda r: (-kw_hits(r), dist_km(r), float(r.price)))

    picked, per_vendor = [], {}

    def take(pool, cap):
        for r in pool:
            if len(picked) >= cap:
                return
            if per_vendor.get(r.vendor_id, 0) >= 2:
                continue
            picked.append(r)
            per_vendor[r.vendor_id] = per_vendor.get(r.vendor_id, 0) + 1

    take(rated, limit)
    if len(picked) < 4:
        take(unrated, min(limit, max(4, len(picked) + 3)))
    if min_rating and not rated:
        notes.append(f"Nothing is rated {min_rating:g}+ yet for this, so I'm showing new dishes without ratings.")

    cards = []
    for r in picked:
        img = None
        try:
            if r.image:
                img = r.image.url
        except Exception:
            img = None
        km = dist_km(r)
        n = r.n_reviews or 0
        cards.append({
            'id': r.pk,
            'title': r.food_title,
            'vendor': r.vendor.vendor_name,
            'vendor_slug': r.vendor.vendor_slug,
            'category': r.category.category_name,
            'price': float(r.price),
            'image_url': img,
            'rating': round(float(r.avg_rating), 1) if n else None,
            'reviews': n,
            'distance_km': round(km, 1) if km < 9000 else None,
            'open': vendor_open(r.vendor),
            'tag': 'Top rated' if n and float(r.avg_rating) >= 4.3 else ('Rated' if n else 'New'),
            'reason': _reason(r, n, km, kws),
        })
    cards.sort(key=lambda c: (not c['open'],))  # stable: open restaurants first
    return cards, notes


def _reason(r, n, km, kws):
    bits = []
    if n:
        bits.append(f'{float(r.avg_rating):.1f}★ from {n} review{"s" if n != 1 else ""}')
    else:
        bits.append('New on FoodOnline, no ratings yet')
    if km < 9000:
        bits.append(f'{km:.1f} km away' if km >= 1 else 'under 1 km away')
    hit = [k for k in kws if k in f'{r.food_title} {r.category.category_name}'.lower()]
    if hit:
        bits.append(f'matches "{hit[0]}"')
    return ' · '.join(bits)


def _quick_diet():
    return [{'label': '🥦 Veg', 'text': 'veg'}, {'label': '🍗 Non-veg', 'text': 'non veg'},
            {'label': '🌱 Vegan', 'text': 'vegan'}, {'label': 'Any', 'text': 'any diet'}]


def _quick_craving():
    return [{'label': '🌶️ Spicy', 'text': 'spicy'}, {'label': '🍰 Sweet', 'text': 'sweet'},
            {'label': '🥗 Light', 'text': 'healthy and light'}, {'label': '🍛 Comfort', 'text': 'comfort food'},
            {'label': '🎲 Surprise me', 'text': 'surprise me'}]


def food_flow(request, user, text, payload):
    st = _state(request)
    flow = st.get('food') or {'slots': {}, 'seen': [], 'asked': []}
    slots = flow['slots']
    step = flow.get('step')
    new = parse_slots(text)
    low = (text or '').lower().strip()

    # A location sent from the browser's "use my location" button.
    loc = (payload or {}).get('location')
    if isinstance(loc, dict):
        try:
            lat, lng = float(loc.get('lat')), float(loc.get('lng'))
            if -90 <= lat <= 90 and -180 <= lng <= 180:
                flow['coords'] = [lat, lng]
                flow['loc_done'] = True
        except (TypeError, ValueError):
            pass

    for k in ('diet', 'max_price', 'min_rating'):
        if k in new:
            slots[k] = new[k]
    if new.get('diet_any'):
        slots['diet'] = None
        flow['diet_done'] = True
    if 'diet' in new:
        flow['diet_done'] = True
    if new.get('keywords'):
        slots['keywords'] = new['keywords']
        flow['craving_done'] = True
    if new.get('craving_any'):
        flow['craving_done'] = True
        slots.pop('keywords', None)

    if step == 'location' and not flow.get('loc_done'):
        if re.search(r'\b(saved|my address|home|profile|registered)\b', low):
            flow['use_saved'] = True
            flow['loc_done'] = True
        elif re.search(r'\b(skip|no|any|anywhere|dont|don.t|later)\b', low):
            flow['loc_done'] = True
    if step == 'diet' and not flow.get('diet_done') and low:
        flow['diet_done'] = True  # they answered something; treat unknown as "no preference"
    if step == 'craving' and not flow.get('craving_done') and low:
        flow['craving_done'] = True

    # Follow-ups on an existing result set.
    if flow.get('shown') and re.search(r'\b(more|else|different|another|other options|next)\b', low):
        flow['again'] = True
    if re.search(r'\bcheaper|less expensive|lower price\b', low) and flow.get('last_max'):
        slots['max_price'] = max(50, int(flow['last_max'] * 0.7))

    point = None
    saved_point, city = _profile_location(user)
    if flow.get('coords'):
        from django.contrib.gis.geos import Point
        point = Point(flow['coords'][1], flow['coords'][0], srid=4326)
    elif saved_point and (flow.get('use_saved') or not flow.get('asked_loc')):
        point = saved_point

    # Ask only what is still missing, one question at a time.
    if not flow.get('diet_done'):
        flow['step'] = 'diet'
        st['food'] = flow
        _save_state(request, st)
        return _reply("Happy to find you something! 🍽️ Are you in the mood for veg, non-veg or vegan?",
                      quick=_quick_diet(), in_flow=True)
    if not flow.get('craving_done'):
        flow['step'] = 'craving'
        st['food'] = flow
        _save_state(request, st)
        return _reply("Nice. What are you craving? A dish, a taste (spicy, sweet, light) or a budget "
                      "like \"under 200\" all work.", quick=_quick_craving(), in_flow=True)
    if point is None and not flow.get('loc_done'):
        flow['step'] = 'location'
        flow['asked_loc'] = True
        st['food'] = flow
        _save_state(request, st)
        return _reply("Where should I look? I can use your current location to show the closest "
                      "restaurants first.",
                      quick=[{'label': '📍 Use my current location', 'action': 'geolocate'},
                             {'label': '🏠 Use my saved address', 'text': 'use my saved address'},
                             {'label': 'Skip', 'text': 'skip'}], in_flow=True)

    cards, notes = find_foods(user, slots, point=point, exclude_ids=flow['seen'] if flow.get('again') else ())
    flow['again'] = False
    flow['step'] = None
    flow['last_max'] = slots.get('max_price')
    if not cards:
        st['food'] = {'slots': {}, 'seen': []}
        _save_state(request, st)
        return _reply("I couldn't find anything available that matches that right now. Try a different "
                      "dish or remove the budget.", quick=_quick_craving())
    flow['seen'] = list(dict.fromkeys(flow['seen'] + [c['id'] for c in cards]))[-60:]
    flow['shown'] = True
    st['food'] = flow
    _save_state(request, st)

    desc = []
    if slots.get('diet'):
        desc.append({'veg': 'veg', 'nonveg': 'non-veg', 'vegan': 'vegan'}[slots['diet']])
    if slots.get('keywords'):
        desc.append('/'.join(slots['keywords'][:2]))
    if slots.get('max_price'):
        desc.append(f"under {_rupees(slots['max_price'])}")
    where = ' near you' if point is not None else ''
    n_rated = sum(1 for c in cards if c['reviews'])
    head = f"Here are {len(cards)} {' '.join(desc) + ' ' if desc else ''}options{where}"
    head += f", {n_rated} rated by customers. " if n_rated else ", all new so no ratings yet. "
    head += "Use ◀ ▶ to browse, then tap Order now to go to checkout."
    if notes:
        head = ' '.join(notes) + ' ' + head
    if slots.get('diet'):
        head += " (Veg/non-veg is matched from dish names, so check with the restaurant for allergies.)"
    return _reply(head, cards={'type': 'food', 'items': cards},
                  quick=[{'label': '🔄 Show different options', 'text': 'show me different options'},
                         {'label': '💸 Cheaper', 'text': 'cheaper options'},
                         {'label': '⭐ Top rated only', 'text': 'top rated only'}],
                  sources=['dishes, ratings and distances on FoodOnline'])


# ═══════════════════════════════════════════════════════════════════════════════
# CUSTOMER: SUPPORT
# ═══════════════════════════════════════════════════════════════════════════════

def _orders_for(user):
    from orders.models import Order
    return Order.objects.filter(user=user, is_ordered=True).order_by('-created_at')


def _pick_order(user, text):
    m = re.search(r'\b(\d{4,}|[A-Z]{0,3}-?\d{5,})\b', text or '')
    qs = _orders_for(user)
    if m:
        hit = qs.filter(order_number__icontains=m.group(1)).first()
        if hit:
            return hit
    return qs.first()


def _category_for(text):
    low = text.lower()
    if re.search(r'wrong|missing|not what i ordered|different item', low):
        return 'wrong_item'
    if re.search(r'late|delay|slow|not (yet )?(arrived|delivered|come)|never (came|arrived)', low):
        return 'late'
    if re.search(r'cold|stale|spoil|bad taste|quality|hair|raw|undercooked', low):
        return 'quality'
    if re.search(r'charged|payment|paid|deducted|double', low):
        return 'payment'
    return 'refund'


def _vendor_of(order):
    return order.vendors.first()


def support_flow(request, user, text):
    low = text.lower()
    order = _pick_order(user, text)
    if re.search(r'\bmy tickets?\b|ticket status|status of (my )?ticket', low):
        return my_tickets(user)
    if not order:
        return _reply("I can't see any paid orders on your account yet, so there's nothing to cancel or report. "
                      "Once you've placed an order I can help right here.")

    vendor = _vendor_of(order)
    vname = vendor.vendor_name if vendor else 'the restaurant'
    summary = f"order {order.order_number} ({_rupees(order.total)}, {order.status}) from {vname}"

    if re.search(r'\bcancel', low):
        if order.status in NOT_STARTED:
            btn = _offer(request, user, 'cancel_order', 'Yes, cancel it', order_number=order.order_number)
            return _reply(f"Your {summary} hasn't been started by the restaurant yet, so I can cancel it now. "
                          "Do you want me to cancel it?",
                          actions=[btn, {'label': 'No, keep it', 'dismiss': True}], in_flow=True)
        if order.status == 'Cancelled':
            return _reply(f"Order {order.order_number} is already cancelled.")
        btn = _offer(request, user, 'raise_ticket', 'Raise a ticket', order_number=order.order_number,
                     category='refund', message=text[:500])
        return _reply(f"Your {summary} is already {order.status.lower()}, so I can't cancel it myself. "
                      "I can raise a ticket so the restaurant and our team can look at it.",
                      actions=[btn, {'label': 'No thanks', 'dismiss': True}], in_flow=True)

    category = _category_for(text)
    label = dict(_ticket_categories())[category]
    btn = _offer(request, user, 'raise_ticket', 'Raise ticket', order_number=order.order_number,
                 category=category, message=text[:500])
    extra = ''
    if category == 'payment' and order.payment:
        extra = f" Payment id on file: {order.payment.transaction_id}."
    return _reply(f"I'm sorry about that. I can raise a \"{label}\" ticket for your {summary}.{extra} "
                  "The restaurant and our team will see it, and I'll show you its status any time. "
                  "Refunds are decided by them, I can't promise one. Raise the ticket?",
                  actions=[btn, {'label': 'No thanks', 'dismiss': True}], in_flow=True,
                  sources=['your recent orders'])


def _ticket_categories():
    from .models import SupportTicket
    return SupportTicket.CATEGORY_CHOICES


def _act_cancel_order(request, user, role, order_number):
    from orders.models import Order
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(order_number=order_number, user=user,
                                                         is_ordered=True).first()
        if not order:
            return _reply("I couldn't find that order on your account.")
        if order.status not in NOT_STARTED:
            return _reply(f"Order {order.order_number} is now {order.status}, so it can no longer be "
                          "cancelled here. I can raise a ticket instead.")
        order.status = 'Cancelled'
        order.save(update_fields=['status', 'updated_at'])
        from orders.views import _return_points_safely
        _return_points_safely(order)
        ticket = None
        if order.payment_id:
            ticket = _create_ticket(user, order, 'cancelled',
                                    f'Order cancelled by customer before cooking started. Please refund the amount paid (Rs {order.total}).')
    msg = f"Done, order {order.order_number} is cancelled."
    if order.wallet_used and order.wallet_used > 0:
        msg += f" Your {order.wallet_used:.0f} wallet points were returned to your wallet."
    if ticket:
        msg += (f" Because you had paid, I opened refund ticket {ticket.ticket_number} so the restaurant and "
                "our team process it. I can't confirm a refund time, but you can ask me for your ticket status.")
    return _reply(msg)


def _create_ticket(user, order, category, message):
    from .models import SupportTicket
    return SupportTicket.objects.create(customer=user, order=order, vendor=_vendor_of(order) if order else None,
                                        category=category, message=message[:1000] or 'No details given')


def _act_raise_ticket(request, user, role, order_number, category, message):
    from orders.models import Order
    order = Order.objects.filter(order_number=order_number, user=user, is_ordered=True).first()
    if not order:
        return _reply("I couldn't find that order on your account.")
    from .models import SupportTicket
    dup = SupportTicket.objects.filter(customer=user, order=order, category=category,
                                       status__in=['open', 'in_progress']).first()
    if dup:
        return _reply(f"You already have an open ticket for this: {dup.ticket_number}. "
                      "The restaurant and our team can see it.")
    t = _create_ticket(user, order, category, message)
    return _reply(f"Ticket {t.ticket_number} is raised for order {order.order_number}. "
                  "The restaurant and our team can see it now. Ask me \"my tickets\" any time to see the status.")


def my_tickets(user):
    from .models import SupportTicket
    rows = SupportTicket.objects.filter(customer=user).select_related('order')[:5]
    if not rows:
        return _reply("You haven't raised any tickets.")
    lines = [f"- {t.ticket_number}: {t.get_category_display()} for order "
             f"{t.order.order_number if t.order else '-'} is {t.get_status_display().lower()}"
             f"{' (' + t.resolution_note + ')' if t.resolution_note else ''}" for t in rows]
    return _reply("Your latest tickets:\n" + '\n'.join(lines), sources=['your support tickets'])


def wallet_flow(user):
    """Wallet balance and offers left, straight from the database."""
    from django.conf import settings as dj
    from promotions.pricing import completed_order_count
    from promotions.wallet import balance_of
    if not getattr(dj, 'PROMOS_ENABLED', True):
        return _reply("Offers and the wallet are not active right now.")
    bal = balance_of(user)
    n = int(getattr(dj, 'FIRST_ORDERS_COUNT', 3))
    left = max(0, n - completed_order_count(user))
    lines = [f"Your wallet has {bal:.0f} points (1 point = ₹1). You can use points for up to "
             f"{dj.WALLET_MAX_PERCENT}% of a bill at checkout."]
    if left:
        lines.append(f"You have {left} first-order offer{'s' if left != 1 else ''} left: "
                     f"{dj.FIRST_ORDERS_PERCENT}% off your food (up to ₹{dj.FIRST_ORDERS_MAX_DISCOUNT}) "
                     f"on orders of ₹{dj.FIRST_ORDERS_MIN_ORDER} or more. It applies automatically at checkout.")
    else:
        lines.append("Your first-order offers are all used. Coupon codes can still be typed at checkout.")
    return _reply(' '.join(lines), sources=['your wallet and orders'])


# ═══════════════════════════════════════════════════════════════════════════════
# VENDOR TOOLS
# ═══════════════════════════════════════════════════════════════════════════════

# Payment marks an order 'Accepted' immediately, so both states mean "the restaurant
# has not started cooking yet".
NOT_STARTED = ('New', 'Accepted')
NEXT_STATUS = {'New': 'Accepted', 'Accepted': 'Preparing', 'Preparing': 'Out for Delivery',
               'Out for Delivery': 'Completed'}


def _vendor_of_user(user):
    from vendor.models import Vendor
    return Vendor.objects.filter(user=user).first()


def _vendor_orders(vendor):
    from orders.models import Order
    return Order.objects.filter(vendors=vendor, is_ordered=True)


def vendor_flow(request, user, text):
    vendor = _vendor_of_user(user)
    if not vendor:
        return _reply("I can't find a restaurant linked to your account.")
    low = text.lower()

    if re.search(r'sold out|out of stock|unavailable|available again|back in stock|mark .* (available|sold)', low):
        return _vendor_stock(request, user, vendor, text)
    if re.search(r'complaint|ticket', low):
        return _vendor_tickets(request, user, vendor)
    if re.search(r'sales|revenue|earn', low):
        return _vendor_sales(vendor)
    if re.search(r'menu summary|my menu|how many items', low):
        from menu.models import FoodItem
        qs = FoodItem.objects.filter(vendor=vendor)
        return _reply(f"Your menu has {qs.count()} items: {qs.filter(is_available=True).count()} available, "
                      f"{qs.filter(is_available=False).count()} marked unavailable.", sources=['your menu'])

    orders = _vendor_orders(vendor)
    if re.search(r'today', low):
        from django.utils import timezone
        orders = orders.filter(created_at__date=timezone.localdate())
        title = "today's orders"
    elif re.search(r'pending|new|waiting|accept', low):
        orders = orders.filter(status__in=NOT_STARTED)
        title = 'orders waiting to be started'
    else:
        orders = orders.exclude(status__in=['Completed', 'Cancelled'])
        title = 'active orders'
    orders = list(orders.select_related('payment').order_by('-created_at')[:6])
    if not orders:
        return _reply(f"You have no {title} right now. 🎉")
    items = []
    from orders.models import OrderedFood
    for o in orders:
        lines = OrderedFood.objects.filter(order=o, fooditem__vendor=vendor).select_related('fooditem')
        mine = sum((l.amount for l in lines), Decimal('0'))
        acts = []
        nxt = NEXT_STATUS.get(o.status)
        if nxt:
            acts.append(_offer(request, user, 'advance_order', f'Mark {nxt}', order_number=o.order_number,
                               status=nxt))
        if o.status == 'New':  # a paid order is never 'New', so rejecting is only for unpaid edge cases
            acts.append(_offer(request, user, 'advance_order', 'Reject', order_number=o.order_number,
                               status='Cancelled'))
        items.append({
            'order_number': o.order_number, 'status': o.status, 'customer': o.name,
            'phone': o.phone, 'total': float(mine),
            'summary': ', '.join(f'{l.quantity}x {l.fooditem.food_title}' for l in lines[:4]),
            'placed': o.created_at.strftime('%d %b %I:%M %p'), 'actions': acts,
        })
    return _reply(f"Here are your {title} ({len(items)}). Tap a button to move an order forward.",
                  cards={'type': 'vendor_orders', 'items': items}, sources=['your orders'])


def _act_advance_order(request, user, role, order_number, status):
    from orders.views import ALLOWED_TRANSITIONS
    from orders.models import Order
    vendor = _vendor_of_user(user)
    if not vendor:
        return _reply("I can't find a restaurant linked to your account.")
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(order_number=order_number, vendors=vendor,
                                                         is_ordered=True).first()
        if not order:
            return _reply("I couldn't find that order for your restaurant.")
        if status not in ALLOWED_TRANSITIONS.get(order.status, ()):
            return _reply(f"Order {order.order_number} is {order.status}; it can't move to {status}.")
        order.status = status
        order.save(update_fields=['status', 'updated_at'])
    return _reply(f"Order {order.order_number} is now {status}.")


def _vendor_sales(vendor):
    from django.db.models import Sum
    from django.utils import timezone
    from orders.models import OrderedFood
    base = OrderedFood.objects.filter(fooditem__vendor=vendor, order__is_ordered=True) \
        .exclude(order__status='Cancelled')
    today = base.filter(order__created_at__date=timezone.localdate())
    t_total = today.aggregate(s=Sum('amount'))['s'] or 0
    all_total = base.aggregate(s=Sum('amount'))['s'] or 0
    t_orders = today.values('order').distinct().count()
    top = base.values('fooditem__food_title').annotate(q=Sum('quantity')).order_by('-q').first()
    msg = (f"Today: {t_orders} order{'s' if t_orders != 1 else ''}, {_rupees(t_total)} in items. "
           f"All time: {_rupees(all_total)} (cancelled orders excluded).")
    if top:
        msg += f" Your best seller is {top['fooditem__food_title']} ({top['q']} sold)."
    return _reply(msg, sources=['your orders'])


def _vendor_stock(request, user, vendor, text):
    from menu.models import FoodItem
    low = text.lower()
    make_available = bool(re.search(r'available again|back in stock|mark .* available', low))
    tokens = [t for t in re.findall(r'[a-z]{3,}', low) if t not in _STOP and t not in
              {'sold', 'out', 'mark', 'stock', 'unavailable', 'available', 'again', 'back', 'item', 'menu', 'as'}]
    items = FoodItem.objects.filter(vendor=vendor, is_available=not make_available)
    hits = []
    if tokens:
        q = Q()
        for t in tokens:
            q |= Q(food_title__icontains=t)
        hits = list(items.filter(q)[:5])
    if not hits:
        return _reply("Which item? Tell me its name, for example \"mark Paneer Tikka sold out\".")
    acts = [_offer(request, user, 'set_stock', f"{h.food_title}: {'Available' if make_available else 'Sold out'}",
                   food_id=h.pk, available=make_available) for h in hits]
    return _reply("Tap the item to confirm:", actions=acts, in_flow=True)


def _act_set_stock(request, user, role, food_id, available):
    from menu.models import FoodItem
    vendor = _vendor_of_user(user)
    item = FoodItem.objects.filter(pk=food_id, vendor=vendor).first() if vendor else None
    if not item:
        return _reply("I couldn't find that item on your menu.")
    item.is_available = bool(available)
    item.save(update_fields=['is_available', 'updated_at'])
    cache.delete('foi_vocab')
    return _reply(f"{item.food_title} is now {'available' if available else 'marked sold out'}.")


def _vendor_tickets(request, user, vendor):
    from .models import SupportTicket
    rows = list(SupportTicket.objects.filter(vendor=vendor, status__in=['open', 'in_progress'])
                .select_related('order', 'customer')[:5])
    if not rows:
        return _reply("No open customer complaints for your restaurant. 👍")
    items = []
    for t in rows:
        items.append({
            'order_number': f'{t.ticket_number}', 'status': t.get_status_display(),
            'customer': t.customer.first_name or t.customer.email,
            'summary': f"{t.get_category_display()} · order {t.order.order_number if t.order else '-'}: {t.message[:90]}",
            'total': float(t.order.total) if t.order else 0, 'placed': t.created_at.strftime('%d %b %I:%M %p'),
            'phone': '',
            'actions': [_offer(request, user, 'close_ticket', 'Mark resolved', ticket_id=t.pk, status='resolved'),
                        _offer(request, user, 'close_ticket', 'Reject', ticket_id=t.pk, status='rejected')],
        })
    return _reply(f"{len(items)} open complaint{'s' if len(items) != 1 else ''} for your restaurant:",
                  cards={'type': 'vendor_orders', 'items': items}, sources=['customer tickets'])


def _act_close_ticket(request, user, role, ticket_id, status):
    from .models import SupportTicket
    vendor = _vendor_of_user(user)
    t = SupportTicket.objects.filter(pk=ticket_id, vendor=vendor).first() if vendor else None
    if not t or status not in ('resolved', 'rejected'):
        return _reply("I couldn't find that ticket for your restaurant.")
    t.status = status
    t.resolution_note = 'Handled by the restaurant'
    t.save(update_fields=['status', 'resolution_note', 'updated_at'])
    return _reply(f"Ticket {t.ticket_number} is marked {status}.")


ACTIONS = {
    'cancel_order': _act_cancel_order,
    'raise_ticket': _act_raise_ticket,
    'advance_order': _act_advance_order,
    'set_stock': _act_set_stock,
    'close_ticket': _act_close_ticket,
}

# Which actions each role may ever run (defence in depth on top of per-object checks).
ROLE_ACTIONS = {
    'customer': {'cancel_order', 'raise_ticket'},
    'vendor': {'advance_order', 'set_stock', 'close_ticket'},
}


# ═══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

def handle(request, user, role, text, payload=None):
    """Return a response dict, or None to let the normal grounded chat answer."""
    payload = payload or {}
    try:
        if role == 'customer':
            if _WALLET_SIGNALS.search(text or '') and not looks_like_support_request(text):
                return wallet_flow(user)
            st = _state(request)
            fl = st.get('food') or {}
            in_food = bool(fl.get('step')) or bool(
                fl.get('shown') and re.search(r'\b(different|more|another|else|cheaper|cheap|rated|options)\b', text.lower()))
            if looks_like_support_request(text) and not in_food:
                _clear_state(request)
                return support_flow(request, user, text)
            if in_food or looks_like_food_request(text) or payload.get('location'):
                if not in_food and re.search(r'\b(near me|nearby|restaurants?)\b', text.lower()) \
                        and not parse_slots(text).keys() - {'diet_any'}:
                    return None  # plain "restaurants near me": the restaurant cards already handle it
                return food_flow(request, user, text, payload)
            return None
        if role == 'vendor':
            if looks_like_vendor_request(text):
                return vendor_flow(request, user, text)
            return None
    except Exception:
        logger.exception('[agent] failed')
        return None
    return None


def allowed_action(role, action):
    return action in ROLE_ACTIONS.get(role, set())
