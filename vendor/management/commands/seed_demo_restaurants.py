"""Create (or remove) demo restaurants so the marketplace is not empty.

    python manage.py seed_demo_restaurants                 # 25 restaurants: Delhi, Gurugram, Noida, Greater Noida, Bangalore
    python manage.py seed_demo_restaurants --city Delhi    # only one city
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

# Menus by cuisine: category -> [(dish, description, price, picture)]. "Veg" / "Non-veg" in the text helps search.
MENUS = {
    'north': [
        ('Starters', [('Paneer Tikka', 'Veg. Char-grilled cottage cheese with mint chutney', 260, 'kebab'), ('Chicken Tikka', 'Non-veg. Smoky tandoori chicken', 290, 'kebab'), ('Hara Bhara Kebab', 'Veg. Spinach and green pea patties', 220, 'kebab')]),
        ('Main Course', [('Butter Chicken', 'Non-veg. Creamy tomato gravy, soft chicken pieces', 340, 'curry'), ('Dal Makhani', 'Veg. Black lentils simmered overnight', 240, 'curry'), ('Paneer Butter Masala', 'Veg. Rich, mildly sweet gravy', 290, 'curry')]),
        ('Breads', [('Butter Naan', 'Veg. Soft tandoor bread with butter', 55, 'wrap'), ('Garlic Naan', 'Veg. Garlic and coriander', 65, 'wrap'), ('Laccha Paratha', 'Veg. Flaky layered bread', 60, 'wrap')]),
        ('Rice', [('Jeera Rice', 'Veg. Basmati with cumin', 150, 'biryani'), ('Veg Pulao', 'Veg. Fragrant rice with vegetables', 190, 'biryani'), ('Steamed Rice', 'Veg. Plain basmati rice', 120, 'biryani')]),
        ('Desserts', [('Gulab Jamun', 'Veg. Two warm milk dumplings in syrup', 110, 'dessert'), ('Rasmalai', 'Veg. Soft paneer discs in saffron milk', 140, 'dessert'), ('Kulfi', 'Veg. Traditional frozen milk dessert', 120, 'icecream')]),
    ],
    'biryani': [
        ('Biryani', [('Hyderabadi Chicken Biryani', 'Non-veg. Dum biryani with raita', 320, 'biryani'), ('Veg Dum Biryani', 'Veg. Slow-cooked with whole spices', 260, 'biryani'), ('Mutton Biryani', 'Non-veg. Tender mutton, saffron rice', 390, 'biryani')]),
        ('Kebabs', [('Seekh Kebab', 'Non-veg. Minced meat on skewers', 280, 'kebab'), ('Chicken Malai Tikka', 'Non-veg. Creamy marinade', 300, 'kebab'), ('Paneer Achari Tikka', 'Veg. Pickle-spiced paneer', 260, 'kebab')]),
        ('Curries', [('Mirchi ka Salan', 'Veg. Peanut and sesame chilli gravy', 180, 'curry'), ('Chicken Korma', 'Non-veg. Mild, nutty gravy', 310, 'curry'), ('Dal Tadka', 'Veg. Yellow lentils with ghee tadka', 200, 'curry')]),
        ('Sides', [('Boondi Raita', 'Veg. Cool yoghurt with boondi', 70, 'idli'), ('Onion Salad', 'Veg. Onion, lemon and green chilli', 50, 'salad'), ('Papad', 'Veg. Crisp roasted papad', 40, 'wrap')]),
        ('Desserts', [('Double ka Meetha', 'Veg. Hyderabadi bread pudding', 130, 'dessert'), ('Phirni', 'Veg. Chilled rice pudding', 110, 'dessert'), ('Qubani ka Meetha', 'Veg. Apricot dessert with cream', 150, 'dessert')]),
    ],
    'south': [
        ('Dosa', [('Masala Dosa', 'Veg. Crisp dosa, potato masala, chutney, sambar', 130, 'dosa'), ('Ghee Roast Dosa', 'Veg. Paper-thin, ghee roasted', 150, 'dosa'), ('Mysore Masala Dosa', 'Veg. Red chutney spread inside', 160, 'dosa')]),
        ('Idli and Vada', [('Idli Sambar', 'Veg. Three steamed idlis', 90, 'idli'), ('Medu Vada', 'Veg. Crisp lentil doughnuts', 100, 'idli'), ('Podi Idli', 'Veg. Idli tossed in spicy podi', 110, 'idli')]),
        ('Rice', [('Lemon Rice', 'Veg. Tangy rice with peanuts', 110, 'biryani'), ('Curd Rice', 'Veg. Cooling yoghurt rice', 100, 'biryani'), ('Bisi Bele Bath', 'Veg. Spicy lentil rice', 140, 'biryani')]),
        ('Meals', [('South Indian Thali', 'Veg. Rice, sambar, rasam, curries, curd', 220, 'thali'), ('Mini Tiffin', 'Veg. Idli, vada, dosa and kesari', 180, 'thali'), ('Andhra Chicken Meals', 'Non-veg. Spicy chicken curry meal', 280, 'thali')]),
        ('Beverages', [('Filter Coffee', 'Veg. South Indian style, strong and hot', 70, 'coffee'), ('Masala Chai', 'Veg. Ginger and cardamom tea', 50, 'tea'), ('Buttermilk', 'Veg. Spiced chaas', 50, 'juice')]),
    ],
    'italian': [
        ('Pizza', [('Margherita Pizza', 'Veg. Tomato, mozzarella and basil', 299, 'pizza'), ('Farmhouse Pizza', 'Veg. Capsicum, onion, olives, corn', 369, 'pizza'), ('Pepperoni Pizza', 'Non-veg. Classic pepperoni', 429, 'pizza')]),
        ('Pasta', [('Penne Arrabbiata', 'Veg. Spicy tomato sauce', 289, 'noodles'), ('Alfredo Pasta', 'Veg. Creamy white sauce', 309, 'noodles'), ('Chicken Pesto Pasta', 'Non-veg. Basil pesto and grilled chicken', 349, 'noodles')]),
        ('Garlic Bread', [('Garlic Bread', 'Veg. Toasted with garlic butter', 149, 'wrap'), ('Cheesy Garlic Bread', 'Veg. Loaded with mozzarella', 189, 'wrap'), ('Stuffed Garlic Bread', 'Veg. Corn and cheese filling', 219, 'wrap')]),
        ('Salads and Sides', [('Caesar Salad', 'Veg. Romaine, croutons, parmesan', 239, 'salad'), ('French Fries', 'Veg. Salted, crisp', 129, 'fries'), ('Peri Peri Fries', 'Veg. Spicy seasoning', 149, 'fries')]),
        ('Desserts', [('Tiramisu', 'Veg. Coffee-soaked layers, mascarpone', 249, 'dessert'), ('Chocolate Lava Cake', 'Veg. Molten centre', 169, 'dessert'), ('Gelato Scoop', 'Veg. Choose vanilla or chocolate', 129, 'icecream')]),
    ],
    'chinese': [
        ('Noodles', [('Hakka Noodles', 'Veg. Wok-tossed with vegetables', 190, 'noodles'), ('Schezwan Noodles', 'Veg. Fiery and garlicky', 210, 'noodles'), ('Chicken Chowmein', 'Non-veg. Classic street style', 240, 'noodles')]),
        ('Momos', [('Veg Steamed Momos', 'Veg. Cabbage, carrot, spring onion', 140, 'momos'), ('Chicken Fried Momos', 'Non-veg. Crisp outside, juicy inside', 190, 'momos'), ('Paneer Tandoori Momos', 'Veg. Smoky and spicy', 180, 'momos')]),
        ('Starters', [('Chilli Paneer', 'Veg. Dry, with peppers and spring onion', 250, 'kebab'), ('Chilli Chicken', 'Non-veg. Tossed in soy and green chilli', 290, 'kebab'), ('Veg Manchurian', 'Veg. Crisp balls in tangy gravy', 220, 'kebab')]),
        ('Rice', [('Veg Fried Rice', 'Veg. Smoky wok rice', 180, 'biryani'), ('Egg Fried Rice', 'Non-veg. With scrambled egg', 200, 'biryani'), ('Schezwan Fried Rice', 'Veg. Spicy and garlicky', 200, 'biryani')]),
        ('Soups', [('Hot and Sour Soup', 'Veg. Peppery and tangy', 140, 'curry'), ('Sweet Corn Soup', 'Veg. Creamy sweet corn', 130, 'curry'), ('Chicken Manchow Soup', 'Non-veg. With crispy noodles', 160, 'curry')]),
    ],
    'cafe': [
        ('Coffee', [('Cappuccino', 'Veg. Espresso with silky milk foam', 170, 'coffee'), ('Cold Coffee', 'Veg. Thick and chilled', 180, 'coffee'), ('Iced Latte', 'Veg. Espresso over ice and milk', 190, 'coffee')]),
        ('Tea', [('Masala Chai', 'Veg. Ginger and cardamom', 80, 'tea'), ('Lemon Iced Tea', 'Veg. Cold and zesty', 130, 'tea'), ('Green Tea', 'Veg. Light and calming', 100, 'tea')]),
        ('Sandwiches', [('Grilled Veg Sandwich', 'Veg. Cheese and veggies, toasted', 170, 'sandwich'), ('Chicken Club Sandwich', 'Non-veg. Three layers with fries', 240, 'sandwich'), ('Paneer Tikka Wrap', 'Veg. Smoky paneer in a roll', 210, 'wrap')]),
        ('Bakes', [('Chocolate Brownie', 'Veg. Warm, with a cherry on top', 150, 'dessert'), ('Blueberry Muffin', 'Veg. Soft, fruity', 120, 'dessert'), ('Cheesecake Slice', 'Veg. Baked New York style', 220, 'dessert')]),
        ('Snacks', [('Peri Peri Fries', 'Veg. Spicy and crisp', 150, 'fries'), ('Nachos with Cheese', 'Veg. Corn chips, cheese sauce', 190, 'fries'), ('Veg Burger', 'Veg. Crisp patty and house sauce', 180, 'burger')]),
    ],
    'healthy': [
        ('Salads', [('Garden Fresh Salad', 'Veg. Greens, tomato, cucumber, lemon dressing', 199, 'salad'), ('Quinoa Salad Bowl', 'Veg. Quinoa, veggies, light vinaigrette', 259, 'salad'), ('Grilled Chicken Salad', 'Non-veg. Greens and grilled chicken', 289, 'salad')]),
        ('Bowls', [('Burrito Bowl', 'Veg. Rice, beans, corn, salsa', 279, 'curry'), ('Teriyaki Chicken Bowl', 'Non-veg. Brown rice and veggies', 319, 'curry'), ('Paneer Protein Bowl', 'Veg. Grilled paneer and quinoa', 299, 'curry')]),
        ('Wraps', [('Falafel Wrap', 'Veg. Crisp falafel, hummus, salad', 219, 'wrap'), ('Chicken Caesar Wrap', 'Non-veg. Light caesar dressing', 249, 'wrap'), ('Hummus Veggie Wrap', 'Veg. Fresh and filling', 199, 'wrap')]),
        ('Juices', [('Fresh Orange Juice', 'Veg. Pressed to order, no sugar', 120, 'juice'), ('Watermelon Juice', 'Veg. Cold and light', 110, 'juice'), ('Green Detox Juice', 'Veg. Spinach, apple, cucumber', 150, 'juice')]),
        ('Smoothies', [('Berry Smoothie', 'Veg. Mixed berries and yoghurt', 180, 'juice'), ('Banana Peanut Smoothie', 'Veg. Protein-rich', 190, 'juice'), ('Mango Smoothie', 'Veg. Ripe mango and curd', 170, 'juice')]),
    ],
    'burgers': [
        ('Burgers', [('Classic Veg Burger', 'Veg. Crisp patty, lettuce, cheese, house sauce', 160, 'burger'), ('Double Cheese Burger', 'Veg. Two patties, double cheese', 230, 'burger'), ('Crispy Chicken Burger', 'Non-veg. Fried chicken, slaw, mayo', 250, 'burger')]),
        ('Fries and Sides', [('French Fries', 'Veg. Salted and crisp', 110, 'fries'), ('Peri Peri Fries', 'Veg. Spicy seasoning', 140, 'fries'), ('Onion Rings', 'Veg. Beer-battered style', 130, 'fries')]),
        ('Sandwiches', [('Club Sandwich', 'Veg. Three layers, fries on the side', 190, 'sandwich'), ('Chicken Mayo Sandwich', 'Non-veg. Creamy filling', 200, 'sandwich'), ('Cheese Chilli Toast', 'Veg. Spicy and cheesy', 150, 'sandwich')]),
        ('Wraps', [('Paneer Wrap', 'Veg. Spiced paneer, onions, mint', 190, 'wrap'), ('Chicken Kathi Roll', 'Non-veg. Egg-coated paratha roll', 210, 'wrap'), ('Veg Kathi Roll', 'Veg. Potato and paneer', 170, 'wrap')]),
        ('Shakes', [('Chocolate Shake', 'Veg. Thick and cold', 160, 'juice'), ('Oreo Shake', 'Veg. Crushed cookies', 180, 'juice'), ('Mango Shake', 'Veg. Ripe mango', 150, 'juice')]),
    ],
    'dessert': [
        ('Cakes', [('Chocolate Lava Cake', 'Veg. Molten centre, served warm', 160, 'dessert'), ('Red Velvet Slice', 'Veg. Cream cheese frosting', 190, 'dessert'), ('Black Forest Pastry', 'Veg. Cherry and cream', 140, 'dessert')]),
        ('Ice Cream', [('Brownie Sundae', 'Veg. Brownie, ice cream, chocolate sauce', 210, 'icecream'), ('Butterscotch Cone', 'Veg. Crunchy butterscotch', 90, 'icecream'), ('Kulfi Falooda', 'Veg. Rose syrup and vermicelli', 170, 'icecream')]),
        ('Indian Sweets', [('Gulab Jamun', 'Veg. Two warm dumplings in syrup', 110, 'dessert'), ('Rasmalai', 'Veg. Saffron milk and paneer discs', 150, 'dessert'), ('Jalebi with Rabri', 'Veg. Hot, crisp and sweet', 140, 'dessert')]),
        ('Shakes', [('Mango Shake', 'Veg. Thick, made with ripe mangoes', 140, 'juice'), ('Kitkat Shake', 'Veg. Chocolate wafer blend', 170, 'juice'), ('Cold Coffee Float', 'Veg. With a scoop of vanilla', 160, 'coffee')]),
        ('Hot Drinks', [('Hot Chocolate', 'Veg. Rich and creamy', 150, 'coffee'), ('Masala Chai', 'Veg. Ginger and cardamom', 60, 'tea'), ('Filter Coffee', 'Veg. Strong and hot', 70, 'coffee')]),
    ],
    'street': [
        ('Chaat', [('Aloo Tikki Chaat', 'Veg. Crisp potato patties, chutneys, curd', 110, 'idli'), ('Papdi Chaat', 'Veg. Crisp papdi, chickpeas, curd', 100, 'idli'), ('Dahi Bhalla', 'Veg. Soft lentil dumplings in curd', 110, 'idli')]),
        ('Chole Bhature', [('Chole Bhature', 'Veg. Spicy chickpeas with fluffy bhature', 150, 'curry'), ('Amritsari Kulcha', 'Veg. Stuffed kulcha with chole', 160, 'wrap'), ('Chole Rice', 'Veg. Chickpeas on steamed rice', 140, 'biryani')]),
        ('Parathas', [('Aloo Paratha', 'Veg. Stuffed with spiced potato, curd and pickle', 110, 'wrap'), ('Paneer Paratha', 'Veg. Stuffed with paneer', 130, 'wrap'), ('Gobi Paratha', 'Veg. Spiced cauliflower filling', 120, 'wrap')]),
        ('Snacks', [('Samosa', 'Veg. Two crisp samosas with chutney', 50, 'momos'), ('Vada Pav', 'Veg. Mumbai street classic', 50, 'burger'), ('Pav Bhaji', 'Veg. Buttery mashed vegetables with pav', 160, 'curry')]),
        ('Drinks and Sweets', [('Sweet Lassi', 'Veg. Thick, chilled', 80, 'juice'), ('Masala Chai', 'Veg. Kulhad chai', 40, 'tea'), ('Jalebi', 'Veg. Hot and crisp', 90, 'dessert')]),
    ],
}

# city key -> centre (lat, lng), city, state
CITIES = {
    'Noida': (28.5700, 77.3219, 'Noida', 'Uttar Pradesh'),
    'Greater Noida': (28.4744, 77.5040, 'Greater Noida', 'Uttar Pradesh'),
    'Gurugram': (28.4950, 77.0890, 'Gurugram', 'Haryana'),
    'Delhi': (28.6315, 77.2167, 'Delhi', 'Delhi'),
    'Bangalore': (12.9784, 77.6408, 'Bengaluru', 'Karnataka'),
}

# name, city, cuisine, tagline, delivery radius km, logo picture
RESTAURANTS = [
    ('Dilli Darbar', 'Delhi', 'north', 'North Indian and Mughlai', 12, 'curry'),
    ('Chandni Chowk Chaat House', 'Delhi', 'street', 'Street food and parathas', 8, 'idli'),
    ('Old Delhi Biryani Co.', 'Delhi', 'biryani', 'Biryani and kebabs', 12, 'biryani'),
    ('Connaught Coffee Room', 'Delhi', 'cafe', 'Cafe, coffee and bakes', 8, 'coffee'),
    ('Rajouri Roll Station', 'Delhi', 'burgers', 'Burgers, rolls and shakes', 10, 'burger'),
    ('Cyber Tandoor', 'Gurugram', 'north', 'Tandoor and North Indian', 12, 'kebab'),
    ('Millennium Pizzeria', 'Gurugram', 'italian', 'Wood-fired pizza and pasta', 12, 'pizza'),
    ('Wok This Way', 'Gurugram', 'chinese', 'Chinese, momos and noodles', 10, 'noodles'),
    ('The Green Plate', 'Gurugram', 'healthy', 'Salads, bowls and juices', 8, 'salad'),
    ('Golf Course Road Creamery', 'Gurugram', 'dessert', 'Cakes, ice cream and shakes', 8, 'icecream'),
    ('Sector 18 Burger Co.', 'Noida', 'burgers', 'Burgers and fries', 10, 'burger'),
    ('Noida Dosa Plaza', 'Noida', 'south', 'South Indian', 10, 'dosa'),
    ('Brew Lab Cafe', 'Noida', 'cafe', 'Coffee and sandwiches', 8, 'coffee'),
    ('Momo Station', 'Noida', 'chinese', 'Momos and Chinese', 10, 'momos'),
    ('Sweet Bengal Desserts', 'Noida', 'dessert', 'Mithai, cakes and shakes', 8, 'dessert'),
    ('Knowledge Park Kitchen', 'Greater Noida', 'north', 'Home-style North Indian', 10, 'thali'),
    ('Pizza Junction GN', 'Greater Noida', 'italian', 'Pizza, pasta and garlic bread', 12, 'pizza'),
    ('Alpha Biryani House', 'Greater Noida', 'biryani', 'Biryani and kebabs', 10, 'biryani'),
    ('Campus Chai and Chaat', 'Greater Noida', 'street', 'Chaat, chai and parathas', 8, 'tea'),
    ('Namma Dosa House', 'Bangalore', 'south', 'Dosa, idli and filter coffee', 10, 'idli'),
    ('Indiranagar Brew Works', 'Bangalore', 'cafe', 'Specialty coffee and bakes', 8, 'coffee'),
    ('MG Road Biryani Co.', 'Bangalore', 'biryani', 'Dum biryani and kebabs', 12, 'biryani'),
    ('Koramangala Wood Fired', 'Bangalore', 'italian', 'Pizza, pasta and salads', 10, 'pizza'),
    ('Lalbagh Healthy Kitchen', 'Bangalore', 'healthy', 'Bowls, wraps and smoothies', 8, 'salad'),
    ('Church Street Chinese', 'Bangalore', 'chinese', 'Noodles, momos and soups', 10, 'noodles'),
]


def _img(name):
    path = finders.find('ui/food/%s.jpg' % name)
    if not path:
        path = str(Path(settings.BASE_DIR) / 'foodonline_main' / 'static' / 'ui' / 'food' / ('%s.jpg' % name))
    return ContentFile(Path(path).read_bytes(), name='%s.jpg' % name)


class Command(BaseCommand):
    help = 'Create demo restaurants with menus (or remove them with --remove).'

    def add_arguments(self, parser):
        parser.add_argument('--city', default='all', help='all, Delhi, Gurugram, Noida, "Greater Noida" or Bangalore')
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
        wanted = o['city']
        for name, city, cuisine, line, radius, pic in RESTAURANTS:
            if wanted and wanted != 'all' and city != wanted:
                continue
            clat, clng, cname_, cstate = CITIES[city]
            cats = MENUS[cuisine]
            slug = 'demo-' + slugify(name)
            if Vendor.objects.filter(vendor_slug=slug).exists():
                continue
            user = User.objects.create_user(first_name=name[:30], last_name='Demo', username=slug.replace('-', '_')[:150],
                                            email='%s%s' % (slug, DOMAIN))
            user.role = 1
            user.is_active = True
            user.set_unusable_password()
            user.save()
            prof, _ = UserProfile.objects.get_or_create(user=user)
            lat = clat + rnd.uniform(-0.025, 0.025)
            lng = clng + rnd.uniform(-0.025, 0.025)
            prof.address = '%s, %s' % (line, cname_)
            prof.city, prof.state, prof.country = cname_, cstate, 'India'
            prof.pincode = ''
            prof.latitude, prof.longitude = '%.6f' % lat, '%.6f' % lng
            prof.profile_picture.save('%s-logo.jpg' % slug, _img(pic), save=False)
            prof.cover_photo.save('%s-cover.jpg' % slug, _img(pic), save=False)
            prof.save()
            vendor = Vendor(user=user, user_profile=prof, vendor_name=name[:50], vendor_slug=slug,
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
