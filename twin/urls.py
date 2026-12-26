from django.urls import path
from . import views

urlpatterns = [
    path("", views.lab, name="lab"),
    path("refresh/", views.refresh, name="twin_refresh"),
    path("ingest/", views.ingest, name="twin_ingest"),
    path("photo/", views.photo_upload, name="twin_photo"),
    path("health-import/", views.health_import, name="twin_health_import"),
    path("simulate/", views.simulate_view, name="twin_simulate"),
    path("body/", views.body_measure, name="twin_body_measure"),
    path("mesh/", views.anny_mesh, name="twin_mesh"),
    path("mesh/joints/", views.anny_joints, name="twin_joints"),
    path("mesh/anatomy/<str:layer>/", views.anatomy_layer, name="twin_anatomy"),
    path("body/pain/", views.body_pain, name="twin_body_pain"),
    path("mesh/reset/", views.mesh_reset, name="twin_mesh_reset"),
    path("device/add/", views.device_add, name="device_add"),
    path("device/toggle/<int:pk>/", views.device_toggle, name="device_toggle"),
    path("device/delete/<int:pk>/", views.device_delete, name="device_delete"),
    path("channel/start/", views.channel_start, name="channel_start"),
    path("channel/verify/<int:pk>/", views.channel_verify, name="channel_verify"),
    path("channel/delete/<int:pk>/", views.channel_delete, name="channel_delete"),
    path("external/add/", views.external_add, name="external_add"),
    path("external/delete/<int:pk>/", views.external_delete, name="external_delete"),
    path("alerts/read/", views.alerts_read, name="alerts_read"),
    path("coach/", views.coach_lab, name="coach_lab"),
    path("coach/scan/", views.scan, name="scan_boxers"),
    path("telegram/webhook/", views.telegram_webhook, name="telegram_webhook"),
]
