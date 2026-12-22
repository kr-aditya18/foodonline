# foodonline_main/settings_aws.py
# Production settings for AWS: one EC2 host running Docker Compose.
#
#   Nginx (TLS)  ->  Gunicorn/Django  ->  PostGIS container (private network)
#   Media        : Amazon S3, private bucket, signed URLs, EC2 IAM role (no keys)
#   Static       : WhiteNoise
#   Email        : Brevo HTTPS API
#
# Everything is driven by environment variables (see deploy/env.aws.example).
# settings_render.py is untouched and keeps serving Render.

import os

from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F401,F403
from .settings import BASE_DIR, MIDDLEWARE  # noqa: F401


def _env(name, default=''):
    return os.environ.get(name, default)


def _env_list(name, default=''):
    return [i.strip() for i in _env(name, default).split(',') if i.strip()]


def _env_bool(name, default):
    return _env(name, str(default)).strip().lower() in ('1', 'true', 'yes', 'on')


# ── Core ──────────────────────────────────────────────────────────────────────
TIME_ZONE = 'Asia/Kolkata'
USE_TZ = True

SECRET_KEY = _env('SECRET_KEY')
if not SECRET_KEY:
    raise ImproperlyConfigured('SECRET_KEY must be set.')
DEBUG = False

# ── Domain ────────────────────────────────────────────────────────────────────
CANONICAL_HOST = _env('CANONICAL_HOST', 'foodonline.online')

# EXTRA_ALLOWED_HOSTS lets you test through the raw EC2 IP before DNS is
# switched. Leave it empty once the domain works.
ALLOWED_HOSTS = [CANONICAL_HOST, f'www.{CANONICAL_HOST}'] + _env_list('EXTRA_ALLOWED_HOSTS')

# ── HTTPS (Nginx terminates TLS) ──────────────────────────────────────────────
# HTTPS_ENABLED=false is only for the first test over plain HTTP on the raw IP
# (secure cookies would otherwise stop login from working). Set it to true as
# soon as the certificate is installed.
HTTPS_ENABLED = _env_bool('HTTPS_ENABLED', True)

CSRF_TRUSTED_ORIGINS = _env_list(
    'CSRF_TRUSTED_ORIGINS',
    f'https://{CANONICAL_HOST},https://www.{CANONICAL_HOST}',
)

# Only Nginx can reach Gunicorn (internal Docker network), and Nginx always
# overwrites X-Forwarded-Proto, so trusting this header is safe here.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = HTTPS_ENABLED
SESSION_COOKIE_SECURE = HTTPS_ENABLED
CSRF_COOKIE_SECURE = HTTPS_ENABLED
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin-allow-popups'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_HSTS_SECONDS = int(_env('HSTS_SECONDS', '0')) if HTTPS_ENABLED else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0

# ── GDAL / GEOS (symlinks created in the Dockerfile) ──────────────────────────
if os.path.exists('/usr/lib/libgdal.so'):
    GDAL_LIBRARY_PATH = '/usr/lib/libgdal.so'
if os.path.exists('/usr/lib/libgeos_c.so'):
    GEOS_LIBRARY_PATH = '/usr/lib/libgeos_c.so'

# ── Database: PostGIS container on the private Compose network ────────────────
DATABASES = {
    'default': {
        'ENGINE': 'django.contrib.gis.db.backends.postgis',
        'NAME': _env('DB_NAME', 'foodonline'),
        'USER': _env('DB_USER', 'foodonline'),
        'PASSWORD': _env('DB_PASSWORD'),
        'HOST': _env('DB_HOST', 'db'),
        'PORT': _env('DB_PORT', '5432'),
        # Reuse connections: 1 worker x 4 threads on a tiny host.
        'CONN_MAX_AGE': 60,
        'CONN_HEALTH_CHECKS': True,
        # Traffic never leaves the Docker network. Use `require` for RDS.
        'OPTIONS': {
            'sslmode': _env('DB_SSLMODE', 'disable'),
            'connect_timeout': 15,
        },
    }
}
if not DATABASES['default']['PASSWORD']:
    raise ImproperlyConfigured('DB_PASSWORD must be set.')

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

# ── Media: Amazon S3 (private bucket, signed URLs) ────────────────────────────
# No access keys: boto3 picks up the EC2 instance profile role automatically.
# Static keys are used only if AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY are set.
AWS_STORAGE_BUCKET_NAME = _env('AWS_STORAGE_BUCKET_NAME')
AWS_S3_REGION_NAME = _env('AWS_S3_REGION_NAME', 'ap-south-1')

if not AWS_STORAGE_BUCKET_NAME:
    # Never fall back to the container disk: it is wiped on every redeploy.
    raise ImproperlyConfigured('AWS_STORAGE_BUCKET_NAME must be set.')

STORAGES = {
    'default': {
        'BACKEND': 'storages.backends.s3.S3Storage',
        'OPTIONS': {
            'bucket_name': AWS_STORAGE_BUCKET_NAME,
            'region_name': AWS_S3_REGION_NAME,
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

# ── Email (Brevo HTTPS API) ───────────────────────────────────────────────────
EMAIL_BACKEND = 'foodonline_main.email_backend.BrevoAPIEmailBackend'
BREVO_API_KEY = _env('BREVO_API_KEY')
DEFAULT_FROM_EMAIL = _env('DEFAULT_FROM_EMAIL', 'FoodOnline <noreply@foodonline.online>')

# ── AI assistant (optional; the site starts without the keys) ─────────────────
OPENROUTER_API_KEY = _env('OPENROUTER_API_KEY')
GROQ_API_KEY = _env('GROQ_API_KEY')
AI_ENABLED = _env_bool('AI_ENABLED', True)            # kill switch: AI_ENABLED=false in .env
AI_GROQ_MODELS = _env('AI_GROQ_MODELS')               # optional comma list, skips auto-discovery
AI_OPENROUTER_MODELS = _env('AI_OPENROUTER_MODELS')   # optional comma list
SITE_URL = f'https://{CANONICAL_HOST}'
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
INR_PER_USD = float(_env('INR_PER_USD', '88'))

# ── Logging (stdout; Docker rotates the files) ────────────────────────────────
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
