from django.urls import path
from . import views

urlpatterns = [
    path("trends/", views.trends, name="trends"),
    path("trends/<int:boxer_id>/", views.trends, name="trends_for"),
    path("trends/<int:boxer_id>/ai/", views.trend_ai_start, name="trend_ai_start"),
    path("trends/<int:boxer_id>/ai/status/", views.trend_ai_status, name="trend_ai_status"),
    path("trends/<int:boxer_id>/export/", views.export_data, name="export_for"),
    path("export/", views.export_data, name="export_data"),
    path("", views.home, name="home"),
    path("academy/", views.academy_view, name="academy"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("compare/", views.compare, name="compare"),
]
