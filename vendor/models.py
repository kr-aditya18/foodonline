from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from accounts.models import User, UserProfile
from accounts.utils import send_notification
from datetime import time

class Vendor(models.Model):
    user = models.OneToOneField(User, related_name='user', on_delete=models.CASCADE)
    user_profile = models.OneToOneField(UserProfile, related_name='UserProfile', on_delete=models.CASCADE)
    vendor_name = models.CharField(max_length=50)
    vendor_slug = models.SlugField(max_length=100, unique=True)
    vendor_license = models.ImageField(upload_to='vendor/license')
    is_approved = models.BooleanField(default=False)
    delivery_radius_km = models.PositiveSmallIntegerField(
        default=10, validators=[MinValueValidator(1), MaxValueValidator(50)],
        help_text='How far (in km, straight line) this restaurant delivers.')
    created_at = models.DateTimeField(auto_now_add=True)
    modified_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.vendor_name

    def save(self, *args, **kwargs):
        if self.pk is not None:
            orig = Vendor.objects.filter(pk=self.pk).first()
            if orig and orig.is_approved != self.is_approved:
                mail_template = 'accounts/emails/admin_approval_email.html'
                context = {
                    'user':        self.user,
                    'is_approved': self.is_approved,
                    'to_email':    self.user.email,
                }
                if self.is_approved:
                    mail_subject = "Congratulations! Your restaurant has been approved."
                else:
                    mail_subject = "We're sorry! You are not eligible for publishing your food menu on our marketplace."
                send_notification(mail_subject, mail_template, context)
        super().save(*args, **kwargs)


DAYS = [
    (1, "Monday"),
    (2, "Tuesday"),
    (3, "Wednesday"),
    (4, "Thursday"),
    (5, "Friday"),
    (6, "Saturday"),
    (7, "Sunday"),
]

# ✅ FIXED: was range(0, 31) which generated every minute 0-30
HOUR_OF_DAY_24 = [
    (time(h, m).strftime('%I:%M %p'), time(h, m).strftime('%I:%M %p'))
    for h in range(0, 24)
    for m in (0, 30)
]


class OpeningHour(models.Model):
    vendor    = models.ForeignKey(Vendor, on_delete=models.CASCADE)
    day       = models.IntegerField(choices=DAYS)
    from_hour = models.CharField(choices=HOUR_OF_DAY_24, max_length=10, blank=True)
    to_hour   = models.CharField(choices=HOUR_OF_DAY_24, max_length=10, blank=True)
    is_closed = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.get_day_display()} | {self.from_hour} – {self.to_hour}"

    class Meta:
        ordering = ['day', 'from_hour']