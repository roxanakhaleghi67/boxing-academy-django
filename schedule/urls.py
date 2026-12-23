from django.urls import path
from . import views

urlpatterns = [
    path("", views.timetable, name="timetable"),
    path("enroll/<int:session_id>/", views.enroll, name="enroll"),
]
