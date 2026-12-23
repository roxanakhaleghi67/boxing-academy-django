from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("academy.urls")),
    path("accounts/", include("accounts.urls")),
    path("training/", include("training.urls")),
    path("schedule/", include("schedule.urls")),
    path("shop/", include("shop.urls")),
    path("content/", include("content.urls")),
    path("chat/", include("chat.urls")),
    path("twin/", include("twin.urls")),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
