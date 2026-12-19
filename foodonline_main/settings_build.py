"""
Settings used only for `collectstatic` while building the Docker image.

No secrets exist at build time, so harmless placeholders are provided here.
These values are never used at runtime (the container runs settings_render).
"""
import os

os.environ.setdefault('SECRET_KEY', 'build-only-not-a-secret')
os.environ.setdefault('R2_ACCOUNT_ID', 'build')
os.environ.setdefault('R2_ACCESS_KEY_ID', 'build')
os.environ.setdefault('R2_SECRET_ACCESS_KEY', 'build')

from .settings_render import *  # noqa: E402,F401,F403
