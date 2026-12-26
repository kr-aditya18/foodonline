"""Create (or remove) demo restaurants so the marketplace is not empty.

    python manage.py seed_demo_restaurants                 # 8 restaurants near Knowledge Park III
    python manage.py seed_demo_restaurants --lat 12.97 --lng 77.59 --city Bengaluru
    python manage.py seed_demo_restaurants --remove        # delete every demo restaurant again

Demo accounts use emails ending in @demo.foodonline.invalid and have no usable password.
No emails are sent, no reviews or orders are faked.
"""
import random
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils.text import slugify

from accounts.models import User, UserProfile
from menu.models import Category, FoodItem
from vendor.models import OpeningHour, Vendor

DOMAIN = '@demo.foodonline.invalid'

# name, short cuisine line, delivery radius, picture, [(category, [(dish, description, price, picture)])]
RESTAURANTS = [
    ('Biryani Junction', 'Biryani and Mughlai', 10, 'biryani', [
        ('Biryani', [('Veg Dum Biryani', 'Slow-cooked basmati rice with vegetables and whole spices', 220, 'biryani'),
                     ('Chicken Biryani', 'Hyderabadi style, with raita', 280, 'biryani')]),
        ('Curries', [('Butter Chicken', 'Creamy tomato gravy, soft chicken pieces', 300, 'curry'),
                     ('Dal Makhani', 'Black lentils simmered overnight', 220, 'curry')])]),
    ('Dosa Corner', 'South Indian', 8, 'dosa', [
        ('Dosa', [('Masala Dosa', 'Crisp dosa with potato masala, chutney and sambar', 120, 'dosa'),
                  ('Paneer Dosa', 'Spiced paneer filling', 150, 'dosa')]),
        ('Rice and Noodles', [('Lemon Rice', 'Tangy rice with peanuts and curry leaves', 110, 'biryani')])]),
    ('Slice of Italy', 'Pizza and pasta', 12, 'pizza', [
        ('Pizza', [('Margherita Pizza', 'Tomato, mozzarella and fresh basil', 249, 'pizza'),
                   ('Farmhouse Pizza', 'Capsicum, onion, olives and sweet corn', 329, 'pizza')]),
        ('Sandwiches', [('Grilled Veg Sandwich', 'Cheese and veggies, toasted', 140, 'sandwich')])]),
    ('Brew and Bean', 'Coffee and desserts', 6, 'coffee', [
        ('Coffee', [('Cold Coffee', 'Thick and chilled, with a scoop of ice cream', 160, 'coffee'),
                    ('Filter Coffee', 'South Indian style, strong and hot', 90, 'coffee')]),
        ('Desserts', [('Chocolate Brownie', 'Warm brownie with a cherry on top', 140, 'dessert')])]),
    ('Green Bowl', 'Salads and healthy bowls', 8, 'salad', [
        ('Salads', [('Garden Fresh Salad', 'Greens, tomato, cucumber and lemon dressing', 180, 'salad'),
                    ('Quinoa Salad Bowl', 'Quinoa, veggies and a light vinaigrette', 240, 'salad')]),
        ('Drinks', [('Fresh Orange Juice', 'Pressed to order, no sugar added', 110, 'juice')])]),
    ('Burger Barn', 'Burgers and fries', 10, 'burger', [
        ('Burgers', [('Classic Veg Burger', 'Crispy patty, lettuce, cheese and house sauce', 150, 'burger'),
                     ('Double Cheese Burger', 'Two patties, double cheese', 220, 'burger')]),
        ('Sandwiches', [('Club Sandwich', 'Three layers, fries on the side', 190, 'sandwich')])]),
    ('Wok and Roll', 'Chinese and noodles', 10, 'noodles', [
        ('Noodles', [('Hakka Noodles', 'Wok-tossed with crunchy vegetables', 170, 'noodles'),
                     ('Schezwan Noodles', 'Fiery and garlicky', 190, 'noodles')]),
        ('Starters', [('Chilli Paneer', 'Dry, with peppers and spring onion', 230, 'curry')])]),
    ('Sweet Tooth', 'Desserts and shakes', 6, 'dessert', [
        ('Desserts', [('Chocolate Lava Cake', 'Molten centre, served warm', 150, 'dessert'),
                      ('Brownie Sundae', 'Brownie, ice cream and chocolate sauce', 200, 'dessert')]),
        ('Drinks', [('Mango Shake', 'Thick, made with ripe mangoes', 130, 'juice')])]),
]


def _img(name):
    path = finders.find('ui/food/%s.jpg' % name)
    if not path:
        path = str(Path(settings.BASE_DIR) / 'foodonline_main' / 'static' / 'ui' / 'food' / ('%s.jpg' % name))
    return ContentFile(Path(path).read_bytes(), name='%s.jpg' % name)


class Command(BaseCommand):
    help = 'Create demo restaurants with menus (or remove them with --remove).'

    def add_arguments(self, parser):
        parser.add_argument('--lat', type=float, default=28.4744)
        parser.add_argument('--lng', type=float, default=77.5040)
        parser.add_argument('--city', default='Greater Noida')
        parser.add_argument('--state', default='Uttar Pradesh')
        parser.add_argument('--country', default='India')
        parser.add_argument('--remove', action='store_true')

    def handle(self, *args, **o):
        if o['remove']:
            qs = User.objects.filter(email__endswith=DOMAIN)
            n = qs.count()
            qs.delete()
            self.stdout.write(self.style.SUCCESS('Removed %d demo restaurant account(s).' % n))
            return
        rnd = random.Random(42)
        made = 0
        for name, line, radius, pic, cats in RESTAURANTS:
            slug = 'demo-' + slugify(name)
            if Vendor.objects.filter(vendor_slug=slug).exists():
                continue
            user = User.objects.create_user(first_name=name, last_name='Demo', username=slug.replace('-', '_'),
                                            email='%s%s' % (slug, DOMAIN))
            user.role = 1
            user.is_active = True
            user.set_unusable_password()
            user.save()
            prof, _ = UserProfile.objects.get_or_create(user=user)
            lat = o['lat'] + rnd.uniform(-0.03, 0.03)
            lng = o['lng'] + rnd.uniform(-0.03, 0.03)
            prof.address = '%s, %s' % (line, o['city'])
            prof.city, prof.state, prof.country = o['city'], o['state'], o['country']
            prof.latitude, prof.longitude = '%.6f' % lat, '%.6f' % lng
            prof.profile_picture.save('%s-logo.jpg' % slug, _img(pic), save=False)
            prof.cover_photo.save('%s-cover.jpg' % slug, _img(pic), save=False)
            prof.save()
            vendor = Vendor(user=user, user_profile=prof, vendor_name=name, vendor_slug=slug,
                            is_approved=True, delivery_radius_km=radius)
            vendor.vendor_license.save('%s-license.jpg' % slug, _img(pic), save=False)
            vendor.save()
            for day in range(1, 8):
                OpeningHour.objects.create(vendor=vendor, day=day, from_hour='09:00 AM', to_hour='11:30 PM')
            for cname, dishes in cats:
                cat = Category.objects.create(vendor=vendor, category_name=cname, slug='%s-%s' % (slug, slugify(cname)),
                                              description='')
                for title, desc, price, dpic in dishes:
                    f = FoodItem(vendor=vendor, category=cat, food_title=title, description=desc, price=price,
                                 slug='%s-%s' % (slug, slugify(title)), is_available=True)
                    f.image.save('%s-%s.jpg' % (slug, slugify(title)), _img(dpic), save=False)
                    f.save()
            made += 1
        self.stdout.write(self.style.SUCCESS('Created %d demo restaurant(s). Undo with: seed_demo_restaurants --remove' % made))
