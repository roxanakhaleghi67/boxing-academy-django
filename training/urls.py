from django.urls import path
from . import views

urlpatterns = [
    path("", views.plans, name="plans"),
    path("coach/", views.coach_console, name="coach_console"),
    path("coach/<int:boxer_id>/", views.coach_boxer, name="coach_boxer"),
    path("generate/", views.generate, name="generate_plans"),
    path("generate/<int:boxer_id>/", views.generate, name="generate_for_boxer"),
    path("approve/<int:plan_id>/", views.approve, name="approve_plan"),
    path("approve-nutrition/<int:plan_id>/", views.approve_nutrition, name="approve_nutrition"),
    path("note/<str:kind>/<int:obj_id>/", views.save_note, name="save_plan_note"),
    path("reopen/<str:kind>/<int:obj_id>/", views.reopen, name="reopen_plan"),
    path("sheet/<int:boxer_id>/", views.test_sheet, name="test_sheet"),
    path("sheet/<int:boxer_id>/save/", views.test_sheet_save, name="test_sheet_save"),
]
