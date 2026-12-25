from django.urls import path

from . import views

urlpatterns = [
    path("articles/", views.articles, name="articles"),
    path("articles/scientific/", views.articles, {"kind": "scientific"}, name="articles_scientific"),
    path("articles/analysis/", views.articles, {"kind": "analysis"}, name="articles_analysis"),
    path("article/<str:slug>/", views.article_detail, name="article"),
    path("news/", views.news, name="news"),
    path("documents/", views.documents, name="documents"),
    path("guide/", views.guide, name="guide"),
    path("feedback/", views.feedback, name="feedback"),
    # هوش مصنوعی محتوا: ترجمهٔ کامل و تحلیل
    path("ai/<str:kind>/<int:pk>/<str:task>/", views.ai_start, name="ai_start"),
    path("ai/<str:kind>/<int:pk>/status/", views.ai_status, name="ai_status"),
    # دانش سرمربی
    path("coach-method/", views.coach_method, name="coach_method"),
    # کتابخانهٔ حرکت
    path("techniques/", views.techniques, name="techniques"),
    path("techniques/<str:category>/", views.techniques, name="techniques_category"),
    path("technique/<str:slug>/", views.technique_detail, name="technique_detail"),
    path("technique/<str:slug>/compare/", views.technique_compare, name="technique_compare"),
    path("technique-manage/", views.technique_manage, name="technique_manage"),
    path("technique-manage/<int:pk>/", views.technique_manage, name="technique_manage_edit"),
    # منبع‌شناسی و معرفی سیستم
    path("sources/", views.sources, name="sources"),
    path("system/", views.system_intro, name="system_intro"),
]
