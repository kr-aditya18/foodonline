# foodonline_main/settings.py
# Local development settings only.
# Production overrides are in settings_render.py.

import os
from pathlib import Path
from decouple import config

BASE_DIR = Path(__file__).resolve().parent.parent

import platform
if platform.system() == 'Windows':
    GDAL_LIBRARY_PATH = 'env/Lib/site-packages/osgeo/gdal.dll'
    GEOS_LIBRARY_PATH = 'env/Lib/site-packages/osgeo/geos_c.dll'

SECRET_KEY = config('SECRET_KEY', default='')
DEBUG = config('DEBUG', default=False, cast=bool)
ALLOWED_HOSTS = []

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.gis',
    'django.contrib.sitemaps',
    'accounts.apps.AccountsConfig',
    'vendor',
    'menu',
    'marketplace',
    'customers',
    'orders',
    'ai_assistant',
    'promotions',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'orders.middleware.VendorOrderMiddleware',
]

ROOT_URLCONF = 'foodonline_main.urls'

# New UI switch. Off (default) = the original site, unchanged.
# On = files in templates_v2/ override same-named files in templates/.
NEW_UI = config('NEW_UI', default=False, cast=bool)

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': (['templates_v2'] if NEW_UI else []) + ['templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'accounts.context_processors.get_vendor',
                'marketplace.context_processors.get_cart_counter',
                'marketplace.context_processors.get_cart_amounts',
                'accounts.context_processors.get_user_profile',
                'accounts.context_processors.get_paypal_client_id',
                'ai_assistant.context_processors.ai_assistant_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'foodonline_main.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.contrib.gis.db.backends.postgis',
        'NAME': config('DB_NAME', default=''),
        'USER': config('DB_USER', default=''),
        'PASSWORD': config('DB_PASSWORD', default=''),
        'HOST': config('DB_HOST', default=''),
        'PORT': config('DB_PORT', default=''),
    }
}

AUTH_USER_MODEL = 'accounts.User'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'static'
STATICFILES_DIRS = [
    BASE_DIR / 'foodonline_main' / 'static'
]

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

from django.contrib.messages import constants as messages
MESSAGE_TAGS = {
    messages.DEBUG: 'secondary',
    messages.INFO: 'info',
    messages.SUCCESS: 'success',
    messages.WARNING: 'warning',
    messages.ERROR: 'danger',
}

# ── Email — local development ─────────────────────────────────────────────────
# Console backend prints emails to terminal — no SMTP needed locally.
# Production email (Brevo SMTP) is configured in settings_render.py only.
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
DEFAULT_FROM_EMAIL = 'UrbanEats <django.urbaneats@gmail.com>'

# Payments
PAYPAL_CLIENT_ID = config('PAYPAL_CLIENT_ID', default='')
PAYPAL_SECRET    = config('PAYPAL_SECRET', default='')
PAYPAL_MODE      = 'sandbox'
# PayPal charges in USD; INR totals are converted at this rate.
INR_PER_USD      = float(os.environ.get('INR_PER_USD', '88'))
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin-allow-popups"

RAZORPAY_KEY_ID     = config('RAZORPAY_KEY_ID', default='')
RAZORPAY_KEY_SECRET = config('RAZORPAY_KEY_SECRET', default='')

OPENROUTER_API_KEY = config('OPENROUTER_API_KEY', default='')


# ── Phase 10: Admin email alerts ──────────────────────────────────────────────
# Add your email here to receive critical error alerts locally too
ADMINS = [
    ('FoodOnline Admin', config('ADMIN_EMAIL', default='')),
]
MANAGERS = ADMINS

# # ── Phase 10: Rate limit config (override any time) ───────────────────────────
# AI_RATE_LIMITS = {
#     'user_per_minute': 10,
#     'user_per_day':    200,
#     'guest_per_day':   20,
# }

AI_RATE_LIMITS = {
    'user_per_minute': 10,
    'user_per_day':    200,
    'guest_per_day':   20,
}

# ── Phase 10: Logging (local dev) ────────────────────────────────────────────
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '[{levelname}] {asctime} {name} — {message}',
            'style': '{',
        },
        'simple': {
            'format': '[{levelname}] {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class':     'logging.StreamHandler',
            'formatter': 'simple',
        },
    },
    'loggers': {
        'ai_assistant': {
            'handlers':  ['console'],
            'level':     'DEBUG',
            'propagate': False,
        },
        'django': {
            'handlers':  ['console'],
            'level':     'WARNING',
            'propagate': True,
        },
    },
}

# Delivery-area check (straight-line distance vs each restaurant's delivery radius).
# Set DELIVERY_RADIUS_ENFORCED=False to turn the check off without a deploy of code.
DELIVERY_RADIUS_ENFORCED = config('DELIVERY_RADIUS_ENFORCED', default=True, cast=bool)

# ── Wallet and offers (switch everything off with PROMOS_ENABLED=False) ──────
PROMOS_ENABLED = config('PROMOS_ENABLED', default=True, cast=bool)
WALLET_SIGNUP_BONUS = config('WALLET_SIGNUP_BONUS', default=200, cast=int)        # points; 1 point = Rs 1
WALLET_MAX_PERCENT = config('WALLET_MAX_PERCENT', default=50, cast=int)           # max share of a bill paid by points
FIRST_ORDERS_COUNT = config('FIRST_ORDERS_COUNT', default=3, cast=int)
FIRST_ORDERS_PERCENT = config('FIRST_ORDERS_PERCENT', default=50, cast=int)
FIRST_ORDERS_MAX_DISCOUNT = config('FIRST_ORDERS_MAX_DISCOUNT', default=100, cast=int)
FIRST_ORDERS_MIN_ORDER = config('FIRST_ORDERS_MIN_ORDER', default=149, cast=int)

# Photos reach the assistant as base64 inside JSON. A 5 MB photo becomes about
# 6.7 MB, above Django's 2.5 MB default, so the request was rejected with a 400.
DATA_UPLOAD_MAX_MEMORY_SIZE = 8 * 1024 * 1024
