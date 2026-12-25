from django.urls import path

from . import views

urlpatterns = [
    path("ask/", views.ask, name="chat_ask"),
    path("ask/stream/", views.ask_stream, name="chat_ask_stream"),
    path("team/", views.team_room, name="team_chat"),
    path("online/", views.team_online, name="team_online"),
]
