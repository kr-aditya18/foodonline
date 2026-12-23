from django.urls import path

from . import views

urlpatterns = [
    path('preview/', views.preview, name='promo_preview'),
    path('wallet/', views.wallet_page, name='wallet'),
]
