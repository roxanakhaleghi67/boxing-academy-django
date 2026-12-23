from django.urls import path
from . import views

urlpatterns = [
    path("", views.product_list, name="shop"),
    path("product/<str:slug>/", views.product_detail, name="product"),
    path("add/<int:product_id>/", views.add_to_cart, name="add_to_cart"),
    path("remove/<int:product_id>/", views.remove_from_cart, name="remove_from_cart"),
    path("cart/", views.cart_view, name="cart"),
    path("checkout/", views.checkout, name="checkout"),
]
