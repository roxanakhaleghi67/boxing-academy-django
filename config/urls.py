from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path
from django.views.generic import TemplateView

from config import seo as seo_views


def service_worker(request):
    """Serve the PWA service worker from the site root so it controls the whole app."""
    path = settings.BASE_DIR / "static" / "sw.js"
    return HttpResponse(path.read_text(encoding="utf-8"), content_type="application/javascript")


urlpatterns = [
    path("robots.txt", seo_views.robots_txt, name="robots_txt"),
    path("sitemap.xml", seo_views.sitemap_xml, name="sitemap_xml"),
    path("admin/", admin.site.urls),
    path("sw.js", service_worker, name="service_worker"),
    path("offline/", TemplateView.as_view(template_name="pages/offline.html"), name="offline"),
    path("app/", TemplateView.as_view(template_name="pages/app.html"), name="app_page"),
    path("", include("academy.urls")),
    path("accounts/", include("accounts.urls")),
    path("training/", include("training.urls")),
    path("schedule/", include("schedule.urls")),
    path("shop/", include("shop.urls")),
    path("content/", include("content.urls")),
    path("chat/", include("chat.urls")),
    path("twin/", include("twin.urls")),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
