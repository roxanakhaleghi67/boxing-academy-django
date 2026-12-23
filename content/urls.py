from django.urls import path
from . import views

urlpatterns = [
    path("articles/", views.articles, name="articles"),
    path("articles/scientific/", views.articles, {"kind": "scientific"}, name="articles_scientific"),
    path("articles/analysis/", views.articles, {"kind": "analysis"}, name="articles_analysis"),
    path("article/<str:slug>/", views.article_detail, name="article"),
    path("news/", views.news, name="news"),
    path("documents/", views.documents, name="documents"),
    path("feedback/", views.feedback, name="feedback"),
]
