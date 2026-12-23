from django.urls import path
from . import views

urlpatterns = [
    path("", views.plans, name="plans"),
    path("generate/", views.generate, name="generate_plans"),
    path("approve/<int:plan_id>/", views.approve, name="approve_plan"),
]
