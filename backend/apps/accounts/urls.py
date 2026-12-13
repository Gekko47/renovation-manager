from django.urls import path

from apps.accounts.views import (
    csrf_view,
    login_view,
    logout_view,
    me_view,
    mfa_verify_view,
    password_change_view,
    password_reset_confirm_view,
    password_reset_request_view,
    recovery_codes_regenerate_view,
    revoke_all_view,
    totp_confirm_view,
    totp_disable_view,
    totp_setup_view,
)

urlpatterns = [
    path("auth/csrf/", csrf_view, name="auth-csrf"),
    path("auth/login/", login_view, name="auth-login"),
    path("auth/mfa/verify/", mfa_verify_view, name="auth-mfa-verify"),
    path("auth/mfa/totp/setup/", totp_setup_view, name="auth-mfa-totp-setup"),
    path("auth/mfa/totp/confirm/", totp_confirm_view, name="auth-mfa-totp-confirm"),
    path("auth/mfa/totp/disable/", totp_disable_view, name="auth-mfa-totp-disable"),
    path(
        "auth/mfa/totp/recovery-codes/regenerate/",
        recovery_codes_regenerate_view,
        name="auth-mfa-recovery-regenerate",
    ),
    path("auth/logout/", logout_view, name="auth-logout"),
    path("auth/me/", me_view, name="auth-me"),
    path("auth/password/change/", password_change_view, name="auth-password-change"),
    path(
        "auth/password/reset/request/",
        password_reset_request_view,
        name="auth-password-reset-request",
    ),
    path(
        "auth/password/reset/confirm/",
        password_reset_confirm_view,
        name="auth-password-reset-confirm",
    ),
    path("auth/sessions/revoke-all/", revoke_all_view, name="auth-sessions-revoke-all"),
]
