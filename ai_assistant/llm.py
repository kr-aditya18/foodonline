"""
LLM gateway: one place that talks to Groq and OpenRouter.

Why it exists
-------------
The old code tried a hard-coded list of OpenRouter ``:free`` models. Free models
get retired often, so the whole assistant stopped answering. This module:

* discovers which models actually exist right now (cached 6 hours),
* tries several models across two providers in a sensible order,
* remembers failures (circuit breaker) so a dead model is skipped instantly,
* keeps the total wait short (default 15 s) so a web thread is never stuck,
* returns a plain result object and never raises.

Keys come from settings: GROQ_API_KEY, OPENROUTER_API_KEY.
Optional overrides (comma separated model ids) skip discovery:
AI_GROQ_MODELS, AI_OPENROUTER_MODELS.
"""
import logging
import re
import threading
import time
from dataclasses import dataclass

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

OPENROUTER_CHAT_URL = 'https://openrouter.ai/api/v1/chat/completions'
OPENROUTER_MODELS_URL = 'https://openrouter.ai/api/v1/models'
GROQ_CHAT_URL = 'https://api.groq.com/openai/v1/chat/completions'
GROQ_MODELS_URL = 'https://api.groq.com/openai/v1/models'

DISCOVERY_TTL = 6 * 3600
DISCOVERY_FAIL_TTL = 600

# Best first. Used only if they exist in Groq's live model list.
GROQ_BIG = ['llama-3.3-70b-versatile', 'openai/gpt-oss-120b', 'qwen/qwen3-32b']
GROQ_SMALL = ['llama-3.1-8b-instant', 'openai/gpt-oss-20b', 'gemma2-9b-it']
GROQ_STATIC = GROQ_BIG[:1] + GROQ_SMALL[:1]

NOT_CHAT = ('whisper', 'guard', 'tts', 'playai', 'orpheus', 'embed', 'rerank',
            'decider', 'raven', 'span', 'toolcall', 'moderation', 'safeguard')


@dataclass
class LLMResult:
    ok: bool
    text: str = ''
    model: str = ''
    provider: str = ''
    ms: int = 0
    error: str = ''


# ── circuit breaker (per process; Gunicorn runs one worker here) ─────────────
_blocked = {}
_lock = threading.Lock()


def _is_blocked(key):
    with _lock:
        until = _blocked.get(key, 0)
    return until > time.time()


def _block(key, seconds):
    with _lock:
        _blocked[key] = time.time() + seconds
    logger.warning('[LLM] %s paused for %ss', key, int(seconds))


def reset_state():
    """Clear breaker and discovery cache (used by tests)."""
    with _lock:
        _blocked.clear()
    cache.delete_many(['llm:groq:models', 'llm:openrouter:models'])


# ── model discovery ──────────────────────────────────────────────────────────
def _csv_setting(name):
    raw = getattr(settings, name, '') or ''
    return [m.strip() for m in str(raw).split(',') if m.strip()]


def _discover_groq():
    override = _csv_setting('AI_GROQ_MODELS')
    if override:
        return override
    key = getattr(settings, 'GROQ_API_KEY', '')
    if not key:
        return []
    cached = cache.get('llm:groq:models')
    if cached is not None:
        return cached
    models = None
    try:
        r = requests.get(GROQ_MODELS_URL, headers={'Authorization': f'Bearer {key}'}, timeout=(3, 5))
        if r.status_code == 200:
            rows = [m for m in r.json().get('data', []) if m.get('active', True)]
            ids = [m['id'] for m in rows if not any(x in m['id'].lower() for x in NOT_CHAT)]
            ctx = {m['id']: m.get('context_window') or 0 for m in rows}
            preferred = [m for m in GROQ_BIG + GROQ_SMALL if m in ids]
            others = sorted((m for m in ids if m not in preferred), key=lambda m: -ctx.get(m, 0))
            models = (preferred + others)[:6]
    except Exception as exc:  # network, JSON, anything
        logger.warning('[LLM] Groq model discovery failed: %s', exc)
    if not models:
        cache.set('llm:groq:models', GROQ_STATIC, DISCOVERY_FAIL_TTL)
        return GROQ_STATIC
    cache.set('llm:groq:models', models, DISCOVERY_TTL)
    return models


def _discover_openrouter():
    override = _csv_setting('AI_OPENROUTER_MODELS')
    if override:
        return override
    if not getattr(settings, 'OPENROUTER_API_KEY', ''):
        return []
    cached = cache.get('llm:openrouter:models')
    if cached is not None:
        return cached
    models = ['openrouter/free']  # OpenRouter's own router: always picks a live free model
    try:
        r = requests.get(OPENROUTER_MODELS_URL, timeout=(3, 6))
        if r.status_code == 200:
            free = []
            for m in r.json().get('data', []):
                mid = m.get('id', '')
                price = m.get('pricing') or {}
                if not mid.endswith(':free'):
                    continue
                if str(price.get('prompt')) != '0' or str(price.get('completion')) != '0':
                    continue
                if any(x in mid.lower() for x in NOT_CHAT):
                    continue
                free.append((m.get('context_length') or 0, mid))
            free.sort(reverse=True)
            models += [mid for ctx, mid in free if ctx >= 32000][:3]
    except Exception as exc:
        logger.warning('[LLM] OpenRouter model discovery failed: %s', exc)
        cache.set('llm:openrouter:models', models, DISCOVERY_FAIL_TTL)
        return models
    cache.set('llm:openrouter:models', models, DISCOVERY_TTL)
    return models


def get_chain(task='quality'):
    """
    Ordered list of (provider, model).
    'quality': biggest Groq model first (chat, support).
    'fast'   : small Groq model first (short intros, JSON generation).
    """
    groq = _discover_groq()
    orr = _discover_openrouter()
    small = [m for m in groq if m in GROQ_SMALL] or groq[-1:]
    big = [m for m in groq if m not in small]
    groq_order = (small + big) if task == 'fast' else (big + small)
    chain = []
    if groq_order:
        chain.append(('groq', groq_order[0]))
    if orr:
        chain.append(('openrouter', orr[0]))
    chain += [('groq', m) for m in groq_order[1:3]]
    chain += [('openrouter', m) for m in orr[1:]]
    # de-duplicate, keep order
    seen, out = set(), []
    for item in chain:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


# ── calling ──────────────────────────────────────────────────────────────────
_THINK = re.compile(r'<think>.*?</think>', re.DOTALL | re.IGNORECASE)


def _clean(text):
    return _THINK.sub('', text or '').strip()


def _retry_after(resp, default=60):
    try:
        return min(max(int(float(resp.headers.get('retry-after', default))), 5), 600)
    except (TypeError, ValueError):
        return default


def complete(messages, task='quality', max_tokens=512, temperature=0.7,
             json_mode=False, budget_s=15):
    """Run a chat completion. Never raises; check ``result.ok``."""
    started = time.time()
    keys = {
        'groq': getattr(settings, 'GROQ_API_KEY', ''),
        'openrouter': getattr(settings, 'OPENROUTER_API_KEY', ''),
    }
    chain = [c for c in get_chain(task) if keys.get(c[0])]
    if not chain:
        return LLMResult(False, error='no_api_keys')

    last_error = 'all_models_unavailable'
    for provider, model in chain:
        remaining = budget_s - (time.time() - started)
        if remaining < 2:
            last_error = 'time_budget_exhausted'
            break
        bkey = f'{provider}:{model}'
        if _is_blocked(bkey) or _is_blocked(provider):
            continue

        if provider == 'groq':
            url = GROQ_CHAT_URL
            headers = {'Authorization': f'Bearer {keys["groq"]}', 'Content-Type': 'application/json'}
        else:
            url = OPENROUTER_CHAT_URL
            headers = {
                'Authorization': f'Bearer {keys["openrouter"]}',
                'Content-Type': 'application/json',
                'HTTP-Referer': getattr(settings, 'SITE_URL', 'https://foodonline.online'),
                'X-Title': 'FoodOnline AI Assistant',
            }
        payload = {'model': model, 'messages': messages,
                   'max_tokens': max_tokens, 'temperature': temperature}
        if json_mode and provider == 'groq':
            payload['response_format'] = {'type': 'json_object'}

        try:
            resp = requests.post(url, headers=headers, json=payload,
                                 timeout=(4, max(2, min(remaining, 10))))
        except requests.exceptions.Timeout:
            _block(bkey, 30)
            last_error = f'{bkey}: timeout'
            continue
        except requests.exceptions.RequestException as exc:
            _block(bkey, 30)
            last_error = f'{bkey}: {type(exc).__name__}'
            continue

        code = resp.status_code
        if code == 200:
            try:
                data = resp.json()
                text = _clean(data['choices'][0]['message'].get('content') or '')
            except (ValueError, KeyError, IndexError, TypeError):
                _block(bkey, 60)
                last_error = f'{bkey}: bad_response'
                continue
            if not text:
                _block(bkey, 30)
                last_error = f'{bkey}: empty'
                continue
            return LLMResult(True, text, data.get('model', model), provider,
                             int((time.time() - started) * 1000))
        if code == 429:
            _block(bkey, _retry_after(resp))
        elif code in (401, 403):
            _block(provider, 600)
        elif code == 402:
            _block(provider, 600)
        elif code in (400, 404):
            _block(bkey, 3600)
        else:
            _block(bkey, 30)
        last_error = f'{bkey}: http_{code}'
        logger.warning('[LLM] %s -> %s %s', bkey, code, (resp.text or '')[:160])

    return LLMResult(False, error=last_error, ms=int((time.time() - started) * 1000))
