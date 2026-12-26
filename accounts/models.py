from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.contrib.gis.db import models as gismodels
from django.contrib.gis.geos import Point
class UserManager(BaseUserManager):

    def create_user(self, first_name, last_name, username, email, password=None):
        if not email:
            raise ValueError('User must have an email address')
        if not username:
            raise ValueError('User must have a username')

        user = self.model(
            email=self.normalize_email(email),
            username=username,
            first_name=first_name,
            last_name=last_name,
        )

        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, first_name, last_name, username, email, password=None):
        user = self.create_user(
            email=email,
            username=username,
            password=password,
            first_name=first_name,
            last_name=last_name,
        )

        user.is_admin = True
        user.is_staff = True
        user.is_active = True
        user.is_superuser = True
        user.save(using=self._db)
        return user


class User(AbstractBaseUser, PermissionsMixin):

    VENDOR = 1
    CUSTOMER = 2

    ROLE_CHOICE = (
        (VENDOR, 'Vendor'),
        (CUSTOMER, 'Customer'),
    )

    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    username = models.CharField(max_length=50, unique=True)
    email = models.EmailField(max_length=100, unique=True)
    phone_number = models.CharField(max_length=12, blank=True)
    role = models.PositiveSmallIntegerField(choices=ROLE_CHOICE, blank=True, null=True)

    date_joined = models.DateTimeField(auto_now_add=True)
    last_login = models.DateTimeField(auto_now_add=True, null=True, blank=True)

    is_admin = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username', 'first_name', 'last_name']

    def __str__(self):
        return self.email

    def has_perm(self, perm, obj=None):
        return self.is_admin

    def has_module_perms(self, app_label):
        return True

    def get_role(self):
        if self.role == self.VENDOR:
            return 'Vendor'
        elif self.role == self.CUSTOMER:
            return 'Customer'
        return None

class UserProfile(models.Model):
    user = models.OneToOneField(User,on_delete=models.CASCADE,blank=True,null=True)
    profile_picture = models.ImageField(upload_to='users/profile_pictures', blank=True, null=True)
    cover_photo     = models.ImageField(upload_to='users/cover_photos', blank=True, null=True)
    address= models.CharField(max_length=250,blank=True,null=True)
    country= models.CharField(max_length=50,blank=True,null=True)
    state= models.CharField(max_length=50,blank=True,null=True)
    city= models.CharField(max_length=50,blank=True,null=True)
    pincode= models.CharField(max_length=50,blank=True,null=True)
    latitude= models.CharField(max_length=50,blank=True,null=True)
    longitude= models.CharField(max_length=50,blank=True,null=True)
    location = gismodels.PointField(blank=True,null=True,srid=4326) #srid is default 
    created_at = models.DateTimeField(auto_now_add=True)
    modified_at = models.DateTimeField(auto_now=True)
    
    # def full_address(self):
    #     return f'{self.address_line1}, {self.address_line2}'
    def __str__(self):
        return self.user.email
    
    
    def save(self, *args, **kwargs):
        if self.latitude and self.longitude:
            try:
                self.location = Point(
                float(self.longitude),
                float(self.latitude),
                srid=4326
            )
            except (ValueError, TypeError):
                self.location = None
        super(UserProfile, self).save(*args, **kwargs)


class Notification(models.Model):
    """Small in-app message shown under the bell in the new UI. Purely additive: emails are unaffected."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=120)
    body = models.CharField(max_length=240, blank=True)
    url = models.CharField(max_length=200, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['user', 'is_read'])]

    def __str__(self):
        return f'{self.user_id}: {self.title}'
