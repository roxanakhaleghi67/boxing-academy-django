from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("academy/", views.academy_view, name="academy"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("compare/", views.compare, name="compare"),
]
