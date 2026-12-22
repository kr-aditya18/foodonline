# foodonline_main/settings_render.py
# Production settings for Render (free web service) behind Render's proxy.
#
# External services:
#   Database : Neon PostgreSQL + PostGIS   (DATABASE_URL, or DB_* variables)
#   Media    : Cloudflare R2 (S3 API)      (R2_* variables)
#   Static   : WhiteNoise
#   Email    : Brevo HTTPS API             (BREVO_API_KEY)

import os
from urllib.parse import parse_qsl, unquote, urlparse

from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F401,F403
from .settings import BASE_DIR, INSTALLED_APPS, MIDDLEWARE  # noqa: F401


def _env(name, default=''):
    return os.environ.get(name, default)


def _env_list(name, default):
    return [item.strip() for item in _env(name, default).split(',') if item.strip()]


# ── Core ──────────────────────────────────────────────────────────────────────
TIME_ZONE = 'Asia/Kolkata'
USE_TZ = True

SECRET_KEY = _env('SECRET_KEY')
if not SECRET_KEY:
    raise ImproperlyConfigured('SECRET_KEY must be set.')
DEBUG = False

# ── Domain ────────────────────────────────────────────────────────────────────
CANONICAL_HOST = _env('CANONICAL_HOST', 'foodonline.online')

ALLOWED_HOSTS = _env_list(
    'ALLOWED_HOSTS',
    f'{CANONICAL_HOST},www.{CANONICAL_HOST},.onrender.com',
)
CSRF_TRUSTED_ORIGINS = _env_list(
    'CSRF_TRUSTED_ORIGINS',
    f'https://{CANONICAL_HOST},https://www.{CANONICAL_HOST}',
)

# ── HTTPS behind Render's proxy ───────────────────────────────────────────────
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin-allow-popups'
SECURE_CONTENT_TYPE_NOSNIFF = True
# HSTS stays off until HTTPS on the custom domain is confirmed; then set
# HSTS_SECONDS=31536000 in Render.
SECURE_HSTS_SECONDS = int(_env('HSTS_SECONDS', '0'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0

# ── GDAL / GEOS ───────────────────────────────────────────────────────────────
# The Dockerfile creates convenience symlinks. Only use one if it really loads
# and exports the expected symbol; otherwise let Django auto-detect the library.
def _usable_lib(path, symbol):
    try:
        import ctypes
        getattr(ctypes.CDLL(path), symbol)
        return True
    except (OSError, AttributeError):
        return False


if _usable_lib('/usr/lib/libgdal.so', 'GDALVersionInfo'):
    GDAL_LIBRARY_PATH = '/usr/lib/libgdal.so'
if _usable_lib('/usr/lib/libgeos_c.so', 'GEOSversion'):
    GEOS_LIBRARY_PATH = '/usr/lib/libgeos_c.so'


# ── Database ──────────────────────────────────────────────────────────────────
def _database_from_url(url):
    parsed = urlparse(url)
    options = {
        'sslmode': 'require',
        'keepalives': 1,
        'keepalives_idle': 30,
        'keepalives_interval': 10,
        'keepalives_count': 5,
        'connect_timeout': 15,
    }
    for key, value in parse_qsl(parsed.query):
        if key in ('sslmode', 'channel_binding'):
            options[key] = value
    return {
        'ENGINE': 'django.contrib.gis.db.backends.postgis',
        'NAME': parsed.path.lstrip('/'),
        'USER': unquote(parsed.username or ''),
        'PASSWORD': unquote(parsed.password or ''),
        'HOST': parsed.hostname or '',
        'PORT': str(parsed.port or 5432),
        'CONN_MAX_AGE': 0,
        # Safe with Neon's pooled (pgbouncer) endpoint.
        'DISABLE_SERVER_SIDE_CURSORS': True,
        'OPTIONS': options,
    }


if _env('DATABASE_URL'):
    DATABASES = {'default': _database_from_url(_env('DATABASE_URL'))}
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.contrib.gis.db.backends.postgis',
            'NAME': _env('DB_NAME'),
            'USER': _env('DB_USER'),
            'PASSWORD': _env('DB_PASSWORD'),
            'HOST': _env('DB_HOST'),
            'PORT': _env('DB_PORT', '5432'),
            'CONN_MAX_AGE': 0,
            'DISABLE_SERVER_SIDE_CURSORS': True,
            'OPTIONS': {
                'sslmode': 'require',
                'keepalives': 1,
                'keepalives_idle': 30,
                'keepalives_interval': 10,
                'keepalives_count': 5,
                'connect_timeout': 15,
            },
        }
    }

# Health check answers first, before host validation and HTTPS redirects.
_health = 'foodonline_main.middleware.HealthCheckMiddleware'
if _health not in MIDDLEWARE:
    MIDDLEWARE.insert(0, _health)

# ── Static files (WhiteNoise) ─────────────────────────────────────────────────
_whitenoise = 'whitenoise.middleware.WhiteNoiseMiddleware'
if _whitenoise not in MIDDLEWARE:
    MIDDLEWARE.insert(1, _whitenoise)

STATIC_URL = '/static/'
STATICFILES_DIRS = [os.path.join(BASE_DIR, 'foodonline_main', 'static')]
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')

# ── Media (Cloudflare R2) ─────────────────────────────────────────────────────
# The bucket stays private. Every media URL is a short-lived signed URL, so
# vendor licence images are never reachable anonymously.
R2_ACCOUNT_ID = _env('R2_ACCOUNT_ID')
R2_ACCESS_KEY_ID = _env('R2_ACCESS_KEY_ID')
R2_SECRET_ACCESS_KEY = _env('R2_SECRET_ACCESS_KEY')
R2_BUCKET_NAME = _env('R2_BUCKET_NAME', 'foodonline-media')

_missing_r2 = [
    name for name, value in (
        ('R2_ACCOUNT_ID', R2_ACCOUNT_ID),
        ('R2_ACCESS_KEY_ID', R2_ACCESS_KEY_ID),
        ('R2_SECRET_ACCESS_KEY', R2_SECRET_ACCESS_KEY),
    ) if not value
]
# Without R2, uploads go to the container disk, which is wiped on every
# restart. That is only acceptable for a demo, so it must be switched on
# explicitly with ALLOW_LOCAL_MEDIA=1.
SERVE_MEDIA_LOCALLY = False
if _missing_r2 and _env('ALLOW_LOCAL_MEDIA') != '1':
    raise ImproperlyConfigured(
        'Cloudflare R2 is not configured: ' + ', '.join(_missing_r2)
        + ' (or set ALLOW_LOCAL_MEDIA=1 for a temporary demo)'
    )
if _missing_r2:
    SERVE_MEDIA_LOCALLY = True

STORAGES = {
    'default': {
        'BACKEND': 'storages.backends.s3.S3Storage',
        'OPTIONS': {
            'access_key': R2_ACCESS_KEY_ID,
            'secret_key': R2_SECRET_ACCESS_KEY,
            'bucket_name': R2_BUCKET_NAME,
            'endpoint_url': f'https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com',
            'region_name': 'auto',
            'signature_version': 's3v4',
            'querystring_auth': True,
            'querystring_expire': 3600,
            'file_overwrite': False,
            'default_acl': None,
        },
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}

# ── Email (HTTPS API; Render Free blocks SMTP) ────────────────────────────────
EMAIL_BACKEND = 'foodonline_main.email_backend.BrevoAPIEmailBackend'
BREVO_API_KEY = _env('BREVO_API_KEY')
DEFAULT_FROM_EMAIL = _env('DEFAULT_FROM_EMAIL', 'FoodOnline <noreply@foodonline.online>')

# ── AI assistant ──────────────────────────────────────────────────────────────
OPENROUTER_API_KEY = _env('OPENROUTER_API_KEY')
GROQ_API_KEY = _env('GROQ_API_KEY')
AI_RATE_LIMITS = {
    'user_per_minute': 10,
    'user_per_day': 200,
    'guest_per_day': 20,
}

# ── Payments (sandbox / test credentials only) ────────────────────────────────
PAYPAL_CLIENT_ID = _env('PAYPAL_CLIENT_ID')
PAYPAL_SECRET = _env('PAYPAL_SECRET')
PAYPAL_MODE = _env('PAYPAL_MODE', 'sandbox')
RAZORPAY_KEY_ID = _env('RAZORPAY_KEY_ID')
RAZORPAY_KEY_SECRET = _env('RAZORPAY_KEY_SECRET')
# PayPal cannot charge INR here, so totals are converted to USD at this rate.
INR_PER_USD = float(_env('INR_PER_USD', '88'))

# ── Logging (stdout only; the filesystem is ephemeral) ────────────────────────
ADMIN_EMAIL = _env('ADMIN_EMAIL')
ADMINS = [('FoodOnline Admin', ADMIN_EMAIL)] if ADMIN_EMAIL else []
MANAGERS = ADMINS

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'simple': {'format': '[{levelname}] {asctime} {name} — {message}', 'style': '{'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'simple'},
    },
    'loggers': {
        'ai_assistant': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
        'accounts.utils': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
        'django': {'handlers': ['console'], 'level': 'WARNING', 'propagate': False},
    },
}


if SERVE_MEDIA_LOCALLY:
    STORAGES['default'] = {'BACKEND': 'django.core.files.storage.FileSystemStorage'}
