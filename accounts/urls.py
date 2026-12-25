from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="pages/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("register/", views.register, name="register"),
    path("verify/", views.verify_phone, name="verify_phone"),
    path("pending/", views.pending, name="pending"),
    path("approvals/", views.approvals, name="approvals"),
    path("team/", views.team, name="team"),
    path("notifications/", views.notifications, name="notifications"),
    path("people/", views.people, name="people"),
    path("people/<int:user_id>/impersonate/", views.impersonate, name="impersonate"),
    path("stop-impersonate/", views.stop_impersonate, name="stop_impersonate"),
    path("sms-codes/", views.sms_codes, name="sms_codes"),
    path("reset/", views.reset_start, name="reset_start"),
    path("reset/code/", views.reset_verify, name="reset_verify"),
    path("reset/<uidb64>/<token>/",
         auth_views.PasswordResetConfirmView.as_view(
             template_name="pages/reset_confirm.html",
             success_url="/accounts/login/"),
         name="password_reset_confirm"),
    path("password-link/<int:user_id>/", views.password_link, name="password_link"),
]
