"""notify(): create an in-app notification. Never raises, so it can never break an order flow."""
import logging

logger = logging.getLogger('orders')


def notify(user, title, body='', url=''):
    try:
        if user is None:
            return None
        from .models import Notification
        return Notification.objects.create(user=user, title=title[:120], body=body[:240], url=url[:200])
    except Exception:
        logger.exception('notification not saved: %s', title)
        return None
