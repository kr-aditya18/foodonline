"""Vendors see friendly messages, never model output or exception text."""
from unittest.mock import Mock, patch

from django.test import RequestFactory, SimpleTestCase

from . import llm, views
from .vendor_utils import generate_food_item_structured

GOOD = ('{"title": "Butter Chicken", "description": "Creamy.", '
        '"category": "Main Course", "price": "₹320", "tags": ["rich"]}')
CUT_OFF = '{"title": "Butter Chicken", "description": "Tender chicken simmered'


def reply(text):
    return llm.LLMResult(True, text, 'm', 'p')


@patch('ai_assistant.vendor_utils.get_market_price_hint', return_value='')
class FoodGenerationTests(SimpleTestCase):
    def test_retries_after_a_cut_off_reply(self, _hint):
        with patch.object(llm, 'complete', side_effect=[reply(CUT_OFF), reply(GOOD)]) as call:
            item = generate_food_item_structured('butter chicken')
        self.assertEqual(item['price'], 320.0)
        self.assertEqual(call.call_count, 2)

    def test_gives_up_after_two_bad_replies(self, _hint):
        with patch.object(llm, 'complete', return_value=reply(CUT_OFF)) as call:
            with self.assertRaises(ValueError):
                generate_food_item_structured('butter chicken')
        self.assertEqual(call.call_count, 2)


class NoLeakTests(SimpleTestCase):
    def test_exception_text_stays_out_of_the_reply(self):
        request = RequestFactory().post('/', '{"prompt": "dal"}', content_type='application/json')
        request.user = Mock(is_authenticated=True)
        with patch.object(views, 'get_user_role', return_value='vendor'), \
             patch('vendor.models.Vendor.objects.get', side_effect=Exception), \
             patch.object(views, 'generate_food_item_structured',
                          side_effect=ValueError('AI returned non-JSON: secret internals')):
            response = views.generate_food_item_view(request)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn(b'secret internals', response.content)
