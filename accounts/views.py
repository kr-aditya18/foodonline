import logging
from django.shortcuts import render,redirect
from django.http import HttpResponse
from .forms import UserForm
from .models import User,UserProfile
from django.contrib import messages,auth
from vendor.forms import VendorForm
from .utils import (detectUser, send_verification_email, get_client_ip,
                    throttle_blocked, throttle_hit, throttle_clear)
from django.contrib.auth.decorators import login_required,user_passes_test
from django.core.exceptions import PermissionDenied, ValidationError
from django.contrib.auth.password_validation import validate_password
from django.utils.http import urlsafe_base64_decode
from django.contrib.auth.tokens import default_token_generator
from vendor.models import Vendor
from django.template.defaultfilters import slugify
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_SECONDS = 15 * 60


# Restrict the vendor from accessing the customer page
def check_role_vendor(user):
    if user.role == 1:
        return True
    else:
        raise PermissionDenied

# Restrict the customer from accessing the vendor page
def check_role_customer(user):
    if user.role == 2:
        return True
    else:
        raise PermissionDenied


def registerUser(request):
    if request.user.is_authenticated:
        messages.warning(request,"You are already logged in")
        return redirect('myAccount')
    elif request.method == 'POST':
        form = UserForm(request.POST)
        if form.is_valid():
            first_name = form.cleaned_data['first_name']
            last_name = form.cleaned_data['last_name']
            username = form.cleaned_data['username']
            email = form.cleaned_data['email']
            password = form.cleaned_data['password']
            user = User.objects.create_user(first_name=first_name,last_name=last_name,username=username,email=email,password=password)
            user.role = User.CUSTOMER
            user.save()
            # send verification email
            mail_subject = 'Please activate your account'
            email_template = 'accounts/emails/account_verification_email.html'
            sent = send_verification_email(request,user,mail_subject,email_template)
            if sent:
                messages.success(request, f"Account created. We sent an activation link to {email}. Open it to activate your account, then log in. Check your spam folder if you do not see it.")
            else:
                messages.warning(request, "Account created, but we could not send the activation email. Please contact support so we can activate your account.")
            return redirect('registerUser')
    else:
        form = UserForm()

    context = {
        'form':form,
    }
    return render(request,'accounts/registerUser.html',context)

def registerVendor(request):
    if request.user.is_authenticated:
        messages.warning(request,"You are already logged in")
        return redirect('myAccount')
    elif request.method == 'POST':
        form = UserForm(request.POST)
        v_form = VendorForm(request.POST,request.FILES)
        
        if form.is_valid() and v_form.is_valid():
            first_name = form.cleaned_data['first_name']
            last_name = form.cleaned_data['last_name']
            username = form.cleaned_data['username']
            email = form.cleaned_data['email']
            password = form.cleaned_data['password']
            user = User.objects.create_user(first_name=first_name,last_name=last_name,username=username,email=email,password=password)
            user.role = User.VENDOR
            user.save()
            vendor = v_form.save(commit=False)
            vendor.user = user
            vendor_name = v_form.cleaned_data['vendor_name']
            vendor.vendor_slug = slugify(vendor_name)+'-'+str(user.id)
            # FIXED: use get_or_create instead of get to safely get the profile
            user_profile, created = UserProfile.objects.get_or_create(user=user)
            vendor.user_profile = user_profile
            vendor.save()
            # send verification email
            mail_subject = 'Please activate your account'
            email_template = 'accounts/emails/account_verification_email.html'
            sent = send_verification_email(request,user,mail_subject,email_template)
            if sent:
                messages.success(request, f"Restaurant account created. We sent an activation link to {email}. Open it to activate your account. After that, your restaurant goes live once we approve it.")
            else:
                messages.warning(request, "Restaurant account created, but we could not send the activation email. Please contact support so we can activate your account.")
            return redirect('registerVendor')
        else:
            print('Invalid form')
            print(form.errors)
    else:
        form = UserForm()
        v_form = VendorForm()
    
    context = {
        'form' : form,
        'v_form':v_form,
    }
    return render(request,'accounts/registerVendor.html',context)

def activate(request, uidb64, token):
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = User._default_manager.get(pk=uid)
    except(TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is not None and default_token_generator.check_token(user, token):
        was_active = user.is_active
        user.is_active = True
        user.save()
        if not was_active and user.role == User.CUSTOMER:
            try:
                from promotions.wallet import grant_signup_bonus
                if grant_signup_bonus(user):
                    messages.success(request, "Welcome gift: 200 FoodOnline wallet points are in your wallet.")
            except Exception:
                logging.getLogger(__name__).exception('signup bonus failed')
        if user.role == User.VENDOR:
            messages.success(request, "Your email is verified and your account is active. Please log in. Your restaurant goes live once we approve it.")
        else:
            messages.success(request, "Your email is verified and your account is active. Please log in.")
        return redirect('myAccount' if request.user.is_authenticated else 'login')
    else:
        messages.error(request, 'This activation link is invalid or has expired. Please register again or contact support.')
        return redirect('login')

def login(request):
    if request.user.is_authenticated:
        messages.warning(request,"You are already logged in")
        return redirect('myAccount')
    elif request.method == 'POST':
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        fail_key = f'login_fail:{get_client_ip(request)}:{email.lower()}'
        if throttle_blocked(fail_key, LOGIN_MAX_FAILURES):
            messages.error(request, 'Too many failed attempts. Please try again in 15 minutes.')
            return redirect('login')
        user = auth.authenticate(email=email, password=password)
        if user is not None:
            throttle_clear(fail_key)
            auth.login(request,user)
            messages.success(request,"You are now logged in")
            return redirect('myAccount')
        else:
            throttle_hit(fail_key, LOGIN_LOCK_SECONDS)
            messages.error(request,'Invalid Login Credentials')
            return redirect('login')
    return render(request,'accounts/login.html')

def logout(request):
    auth.logout(request)
    messages.info(request,"You are now logged out.")
    return redirect('login')

@login_required(login_url='login')
def myAccount(request):
    user = request.user
    redirectUrl = detectUser(user)
    return redirect(redirectUrl)


@login_required(login_url='login')
@user_passes_test(check_role_customer)
def custdashboard(request):
    from orders.models import Order
    orders = Order.objects.filter(
        user=request.user, is_ordered=True
    ).order_by('-created_at')[:5]   # only last 5 for dashboard
    return render(request, 'accounts/custdashboard.html', {'orders': orders})


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def vendordashboard(request):
    return render(request, 'accounts/vendordashboard.html')

def forgot_password(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        reset_key = f'pwreset:{get_client_ip(request)}'
        if throttle_blocked(reset_key, 5):
            messages.error(request, 'Too many requests. Please try again later.')
            return redirect('forgot_password')
        throttle_hit(reset_key, 3600)
        user = User.objects.filter(email__iexact=email).first()
        if user:
            mail_subject = 'Reset Your Password'
            email_template = 'accounts/emails/reset_password_email.html'
            send_verification_email(request,user,mail_subject,email_template)
        # Same answer whether or not the account exists (no email enumeration).
        messages.success(request,'If an account exists for that email, a reset link has been sent.')
        return redirect('login')
    return render(request,'accounts/forgot_password.html')

def reset_password_validate(request,uidb64,token):
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = User._default_manager.get(pk=uid)
    except(TypeError,ValueError,OverflowError,User.DoesNotExist):
        user = None
        
    if user is not None and default_token_generator.check_token(user,token):
        request.session['uid'] = uid
        messages.info(request,'Please reset your password')
        return redirect('reset_password')
    else:
        messages.error(request,'This link has been expired !')
        return redirect('myAccount')

def reset_password(request):
    if request.method == 'POST':
        password = request.POST['password']
        confirm_password = request.POST['confirm_password']
        if password == confirm_password:
            pk = request.session.get('uid')
            user = User.objects.filter(pk=pk).first() if pk else None
            if user is None:
                messages.error(request,'Reset session expired. Please request a new link.')
                return redirect('forgot_password')
            try:
                validate_password(password, user)
            except ValidationError as e:
                for msg in e.messages:
                    messages.error(request, msg)
                return redirect('reset_password')
            user.set_password(password)
            user.save()
            request.session.pop('uid', None)
            messages.success(request,'Password reset successful')
            return redirect('login')
        else:
            messages.error(request,'Password do not match!')
            return redirect('reset_password')
    return render(request,'accounts/reset_password.html')

# ── In-app notifications (new UI bell) ──────────────────────────────
from django.http import JsonResponse as _JsonResponse
from django.views.decorators.http import require_POST as _require_POST


@login_required(login_url='login')
def notifications_feed(request):
    from .models import Notification
    qs = Notification.objects.filter(user=request.user)
    items = [{'id': n.id, 'title': n.title, 'body': n.body, 'url': n.url, 'read': n.is_read,
              'at': n.created_at.strftime('%d %b, %I:%M %p')} for n in qs[:10]]
    return _JsonResponse({'unread': qs.filter(is_read=False).count(), 'items': items})


@login_required(login_url='login')
@_require_POST
def notifications_read(request):
    from .models import Notification
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return _JsonResponse({'ok': True})


@login_required(login_url='login')
def notifications_page(request):
    from .models import Notification
    return render(request, 'accounts/notifications.html', {'notifications': Notification.objects.filter(user=request.user)[:100]})
