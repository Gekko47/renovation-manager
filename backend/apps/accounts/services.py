"""Accounts services (ADR 0007). Writes inside transaction.atomic().

Views only call these services/selectors (AGENTS.md).
"""

import hashlib
import hmac
import json
import logging
import time
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib.auth import authenticate, update_session_auth_hash
from django.contrib.auth import login as auth_login
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from django_otp import login as otp_login
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.exceptions import AuthenticationFailed, Throttled, ValidationError

from apps.accounts import lockout
from apps.accounts.models import (
    PasswordResetToken,
    SecurityEvent,
    SecurityEventType,
    User,
    normalize_email,
)
from apps.core.disk_space import storage_warning
from apps.core.tasking import enqueue_after_commit
from apps.core.tokens import (
    RESET_TOKEN_PURPOSE,
    derive_email_token,
    new_token_nonce,
    verify_email_token,
)

logger = logging.getLogger(__name__)

GENERIC_LOGIN_ERROR = "Invalid email or password"
MFA_PENDING_KEY = "mfa_pending"
MFA_PENDING_SECONDS = 300
RESET_TOKEN_SECONDS = 3600


# ---------------------------------------------------------------------------
# Hashing helpers (never raw email in cache keys / logs / events)
# ---------------------------------------------------------------------------


def _hmac_key() -> bytes:
    return hashlib.sha256(str(settings.SECRET_KEY).encode()).digest()


def hmac_hash(value: str) -> str:
    return hmac.new(_hmac_key(), value.encode(), hashlib.sha256).hexdigest()


def email_hash(email: str) -> str:
    return hmac_hash(normalize_email(email)) if email else ""


def token_hash(plain: str) -> str:
    return hashlib.sha256(plain.encode()).hexdigest()


def get_client_ip(request: Any) -> str:
    """Trusted client IP set by TrustedProxyMiddleware (never raw XFF)."""
    client_ip = getattr(request, "client_ip", "")
    if client_ip:
        return str(client_ip)
    meta = getattr(request, "META", None) or {}
    return str(meta.get("REMOTE_ADDR", "") or "")


def request_id_of(request: Any) -> str:
    if request is None:
        return ""
    return str(
        getattr(request, "request_id", "")
        or getattr(request, "META", {}).get("HTTP_X_REQUEST_ID", "")
        or ""
    )


def record_event(
    user: User | None,
    event_type: str,
    *,
    email_for_hash: str = "",
    request_id: str = "",
) -> SecurityEvent:
    eh = email_hash(email_for_hash or (user.email if user else ""))
    return SecurityEvent.objects.create(
        user=user,
        event_type=event_type,
        email_hash=eh,
        request_id=request_id[:64],
    )


# ---------------------------------------------------------------------------
# Cache fixed-window throttling (atomic reserve/consume; fail closed)
# ---------------------------------------------------------------------------


def _throttle_key(scope: str, identifier: str) -> str:
    return f"acct:thr:{scope}:{hmac_hash(scope + ':' + identifier)}"


def _cache_retry_after(key: str, window: int) -> int:
    ttl_fn = getattr(cache, "ttl", None)
    if callable(ttl_fn):
        try:
            ttl = ttl_fn(key)
            if ttl is not None and ttl > 0:
                return int(ttl)
        except Exception:
            pass
    return window


def _atomic_increment(key: str, window: int) -> int:
    """Increment a fixed-window counter atomically; never swallow errors.

    ``cache.add`` guarantees at most one initializer; the backend's atomic
    ``incr`` (``AtomicDatabaseCache.incr`` uses SELECT ... FOR UPDATE) then
    serializes every increment. A key that expired between add and incr is
    re-initialized and retried once. Backend failures propagate so callers
    can fail closed instead of treating the counter as 0.
    """
    for attempt in range(2):
        try:
            if cache.add(key, 0, timeout=window):
                return int(cache.incr(key))
            return int(cache.incr(key))
        except ValueError:
            if attempt == 1:
                raise
    raise RuntimeError("unreachable")


def increment_throttle(scope: str, identifier: str, window: int) -> int:
    return _atomic_increment(_throttle_key(scope, identifier), window)


def reserve_throttle(scope: str, identifier: str, limit: int, window: int) -> int:
    """Atomically consume one slot and reject when over ``limit``.

    The increment and comparison happen in one operation (no check-then-act
    race). Cache-backend failures deny the request (fail closed) rather than
    allowing it as if the count were 0.
    """
    key = _throttle_key(scope, identifier)
    try:
        count = _atomic_increment(key, window)
    except Exception:
        logger.warning("security throttle backend unavailable for scope %s", scope)
        raise Throttled(wait=window) from None
    if count > limit:
        raise Throttled(wait=_cache_retry_after(key, window))
    return count


def clear_throttle(scope: str, identifier: str) -> None:
    # Best-effort clear on successful authentication; failure leaves a
    # conservative (possibly throttled) counter rather than failing open.
    try:
        cache.delete(_throttle_key(scope, identifier))
    except Exception:
        logger.warning("security throttle clear failed")


def _reserve_login_attempt(email_norm: str, ip: str) -> int:
    """Take one sign-in attempt or raise 429; returns its number (ADR 0067)."""
    reserve_throttle("login_ip", ip, 30, 15 * 60)
    lock_key = _throttle_key(lockout.LOCK_SCOPE, email_norm)
    longest_lock = lockout.LOCK_STEPS[0][1]
    try:
        if cache.get(lock_key) is not None:
            raise Throttled(wait=_cache_retry_after(lock_key, longest_lock))
        attempt = _atomic_increment(
            _throttle_key(lockout.FAILURES_SCOPE, email_norm), lockout.FAILURE_WINDOW_SECONDS
        )
        seconds = lockout.lock_seconds(attempt)
        # Locked before the password is checked; a correct password unlocks.
        if seconds and not cache.add(lock_key, 1, timeout=seconds):
            raise Throttled(wait=_cache_retry_after(lock_key, seconds))
    except Throttled:
        raise
    except Exception:
        logger.warning("security throttle backend unavailable for sign-in lockout")
        raise Throttled(wait=longest_lock) from None
    return attempt


def clear_login_lock(email: str) -> None:
    """Forget failed sign-ins for an address (sign-in, reset, operator unlock)."""
    email_norm = normalize_email(email)
    clear_throttle(lockout.LOCK_SCOPE, email_norm)
    clear_throttle(lockout.FAILURES_SCOPE, email_norm)


def _note_failed_login(user: User | None, email_norm: str, attempt: int, request_id: str) -> None:
    record_event(
        user, SecurityEventType.LOGIN_FAILURE, email_for_hash=email_norm, request_id=request_id
    )
    if attempt < lockout.NOTICE_AT_FAILURES:
        return
    record_event(
        user, SecurityEventType.LOGIN_LOCKED, email_for_hash=email_norm, request_id=request_id
    )
    if (
        attempt == lockout.NOTICE_AT_FAILURES
        and user is not None
        and user.is_active
        and email_configured()
    ):
        from apps.accounts.tasks import send_lockout_notice

        enqueue_after_commit(send_lockout_notice, str(user.id))


# ---------------------------------------------------------------------------
# Selectors
# ---------------------------------------------------------------------------


def confirmed_totp_device(user: User) -> TOTPDevice | None:
    return TOTPDevice.objects.filter(user=user, confirmed=True).order_by("-created_at").first()


def has_confirmed_mfa(user: User) -> bool:
    return confirmed_totp_device(user) is not None


def admin_mfa_missing(user: User) -> bool:
    """``REQUIRE_ADMIN_MFA`` is on and this admin account has not set it up."""
    return bool(
        getattr(settings, "REQUIRE_ADMIN_MFA", False)
        and user.can_create_projects
        and not has_confirmed_mfa(user)
    )


def me_payload(user: User) -> dict[str, Any]:
    return {
        "id": str(user.id),
        "email": user.email,
        "display_name": user.display_name,
        "can_create_projects": bool(user.can_create_projects),
        "mfa_enabled": has_confirmed_mfa(user),
        "must_change_password": bool(user.must_change_password),
        "mfa_setup_required": admin_mfa_missing(user),
        "low_storage": storage_warning() if user.can_create_projects else None,
        "features": {"ocr_import": bool(settings.FEATURE_OCR_IMPORT)},
    }


def _set_session_fields(request: Any, user: User) -> None:
    now = int(time.time())
    request.session["login_at"] = now
    request.session["last_activity"] = now
    request.session["session_epoch"] = int(user.session_epoch)
    request.session.modified = True


def _complete_login(request: Any, user: User, device: Any = None) -> None:
    auth_login(request, user)
    if device is not None:
        otp_login(request, device)
    _set_session_fields(request, user)


# ---------------------------------------------------------------------------
# Login / MFA verify / logout
# ---------------------------------------------------------------------------


def attempt_login(request: Any, email: str, password: str) -> dict[str, Any]:
    email_norm = normalize_email(email or "")
    ip = get_client_ip(request)
    attempt = _reserve_login_attempt(email_norm, ip)

    user = authenticate(request, username=email_norm, password=password)
    # Lookup for event attribution (authenticate returns None for inactive too).
    known_user: User | None = None
    if user is None:
        try:
            known_user = User.objects.get(email=email_norm)
        except User.DoesNotExist:
            known_user = None

    if user is None or not user.is_active or user.anonymised_at is not None:
        _note_failed_login(known_user, email_norm, attempt, request_id_of(request))
        raise AuthenticationFailed(GENERIC_LOGIN_ERROR)

    clear_throttle("login_ip", ip)
    clear_login_lock(email_norm)
    device = confirmed_totp_device(user)
    if device is not None:
        # Pending marker WITHOUT authenticating; rotate key (flush anon session).
        request.session.flush()
        request.session[MFA_PENDING_KEY] = {
            "user_id": str(user.id),
            "expires_at": int(time.time()) + MFA_PENDING_SECONDS,
        }
        request.session.modified = True
        return {"mfa_required": True, "user": None}

    _complete_login(request, user)
    record_event(
        user,
        SecurityEventType.LOGIN_SUCCESS,
        email_for_hash=email_norm,
        request_id=request_id_of(request),
    )
    return {"mfa_required": False, "user": user}


def _pending_user(request: Any) -> tuple[User, dict[str, Any]]:
    pending = request.session.get(MFA_PENDING_KEY)
    if not isinstance(pending, dict):
        raise AuthenticationFailed(GENERIC_LOGIN_ERROR)
    expires_at = int(pending.get("expires_at", 0) or 0)
    if expires_at < int(time.time()):
        request.session.pop(MFA_PENDING_KEY, None)
        raise AuthenticationFailed(GENERIC_LOGIN_ERROR)
    try:
        user = User.objects.get(id=str(pending.get("user_id") or ""))
    except (User.DoesNotExist, ValueError, TypeError):
        request.session.pop(MFA_PENDING_KEY, None)
        raise AuthenticationFailed(GENERIC_LOGIN_ERROR) from None
    if not user.is_active or user.anonymised_at is not None:
        request.session.pop(MFA_PENDING_KEY, None)
        raise AuthenticationFailed(GENERIC_LOGIN_ERROR)
    return user, pending


def verify_mfa(request: Any, code: str) -> User:
    user, _pending = _pending_user(request)
    scope_id = str(user.id)
    # Atomically reserve one attempt before verify; exhaustion expires the
    # pending marker (fail closed if the throttle backend is unavailable).
    try:
        count = reserve_throttle("mfa_verify", scope_id, 5, 5 * 60)
    except Throttled:
        request.session.pop(MFA_PENDING_KEY, None)
        raise

    code_clean = (code or "").strip()
    verified_device: Any = None
    ok = False

    totp_device = confirmed_totp_device(user)
    if totp_device is not None and code_clean.isdigit() and len(code_clean) == totp_device.digits:
        if totp_device.verify_token(code_clean):
            ok = True
            verified_device = totp_device

    if not ok:
        # Recovery codes via StaticDevice, consumed atomically under row lock.
        with transaction.atomic():
            static_device = (
                StaticDevice.objects.select_for_update()
                .filter(user=user)
                .order_by("-created_at")
                .first()
            )
            if static_device is not None and code_clean:
                if static_device.verify_token(code_clean):
                    ok = True
                    verified_device = static_device

    if not ok:
        record_event(
            user,
            SecurityEventType.LOGIN_FAILURE,
            email_for_hash=user.email,
            request_id=request_id_of(request),
        )
        if count >= 5:
            request.session.pop(MFA_PENDING_KEY, None)
        raise AuthenticationFailed(GENERIC_LOGIN_ERROR)

    clear_throttle("mfa_verify", scope_id)
    request.session.pop(MFA_PENDING_KEY, None)
    _complete_login(request, user, device=verified_device)
    record_event(
        user,
        SecurityEventType.LOGIN_SUCCESS,
        email_for_hash=user.email,
        request_id=request_id_of(request),
    )
    return user


def logout_user(request: Any) -> None:
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        record_event(
            user,
            SecurityEventType.LOGOUT,
            email_for_hash=user.email,
            request_id=request_id_of(request),
        )
    request.session.flush()


# ---------------------------------------------------------------------------
# Password change / session revocation
# ---------------------------------------------------------------------------


def _validate_new_password(new_password: str, user: User | None) -> None:
    try:
        validate_password(new_password, user=user)
    except DjangoValidationError as exc:
        raise ValidationError({"new_password": list(exc.messages)}) from exc


def consume_bootstrap_credentials(user_email: str) -> bool:
    """Unlink the generated bootstrap credentials file for this admin only.

    Never reads or logs the file contents. Returns True only when a matching
    deployment bootstrap credentials file existed and was removed (ADR 0044).
    """
    path_value = str(getattr(settings, "BOOTSTRAP_ADMIN_CREDENTIALS_FILE", "") or "")
    if not path_value:
        return False
    path = Path(path_value)
    try:
        if not path.is_file():
            return False
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        # Malformed file: leave it for the operator, never unlink blindly.
        return False
    if not isinstance(data, dict):
        return False
    stored_email = normalize_email(str(data.get("email", "") or ""))
    if not stored_email or stored_email != normalize_email(user_email):
        return False
    try:
        path.unlink()
        return True
    except OSError:
        return False


def change_password(request: Any, user: User, current_password: str, new_password: str) -> None:
    if not user.check_password(current_password or ""):
        raise ValidationError({"current_password": ["Current password is incorrect."]})
    _validate_new_password(new_password, user)
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        locked.set_password(new_password)
        locked.session_epoch = int(locked.session_epoch) + 1
        # ADR 0044: the first successful password change lifts the forced-change
        # restriction in the same transaction as the credential/session update.
        locked.must_change_password = False
        locked.save(
            update_fields=[
                "password",
                "session_epoch",
                "must_change_password",
                "updated_at",
            ]
        )
        record_event(
            locked,
            SecurityEventType.PASSWORD_CHANGED,
            email_for_hash=locked.email,
            request_id=request_id_of(request),
        )
        user.session_epoch = locked.session_epoch
        user.password = locked.password
        user.must_change_password = False
    # Consume the one-time credentials file only after the password change
    # committed, and only when it matches this deployment's bootstrap admin.
    consume_bootstrap_credentials(user.email)
    # Current session survives with new epoch; others die via epoch mismatch.
    cycle = getattr(request.session, "cycle_key", None) or getattr(
        request.session, "rotate_key", None
    )
    if callable(cycle):
        cycle()
    update_session_auth_hash(request, user)
    request.session["session_epoch"] = int(user.session_epoch)
    request.session["last_activity"] = int(time.time())
    request.session.modified = True


def revoke_sessions_for_user(user: User, request_id: str = "") -> None:
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        locked.session_epoch = int(locked.session_epoch) + 1
        locked.save(update_fields=["session_epoch", "updated_at"])
        record_event(
            locked,
            SecurityEventType.SESSIONS_REVOKED,
            email_for_hash=locked.email,
            request_id=request_id,
        )
        user.session_epoch = locked.session_epoch


def revoke_all_sessions(request: Any, user: User) -> None:
    revoke_sessions_for_user(user, request_id=request_id_of(request))
    request.session.flush()


# ---------------------------------------------------------------------------
# TOTP MFA lifecycle
# ---------------------------------------------------------------------------


def _generate_recovery_codes(user: User) -> list[str]:
    """Replace static device tokens; return plain codes once (stored by django-otp)."""
    StaticDevice.objects.filter(user=user).delete()
    device = StaticDevice.objects.create(user=user, name="recovery-codes")
    codes: list[str] = []
    for _ in range(10):
        code = StaticToken.random_token()
        codes.append(code)
        StaticToken.objects.create(device=device, token=code)
    return codes


def setup_totp(user: User) -> dict[str, str]:
    if has_confirmed_mfa(user):
        from rest_framework.exceptions import APIException

        class Conflict(APIException):
            status_code = 409
            default_code = "conflict"
            default_detail = "MFA is already enabled."

        raise Conflict()
    with transaction.atomic():
        TOTPDevice.objects.filter(user=user, confirmed=False).delete()
        device = TOTPDevice.objects.create(user=user, name="totp", confirmed=False)
        from base64 import b32encode

        secret_b32 = b32encode(device.bin_key).decode()
        return {"secret": secret_b32, "provisioning_uri": device.config_url}


def confirm_totp(request: Any, user: User, code: str) -> list[str]:
    device = TOTPDevice.objects.filter(user=user, confirmed=False).order_by("-created_at").first()
    code_clean = (code or "").strip()
    if (
        device is None
        or not code_clean.isdigit()
        or len(code_clean) != device.digits
        or not device.verify_token(code_clean)
    ):
        raise ValidationError({"code": ["Invalid code."]})
    with transaction.atomic():
        device.confirmed = True
        device.save(update_fields=["confirmed"])
        codes = _generate_recovery_codes(user)
        record_event(
            user,
            SecurityEventType.MFA_ENABLED,
            email_for_hash=user.email,
            request_id=request_id_of(request),
        )
    return codes


def _verify_password_and_totp(user: User, password: str, code: str) -> None:
    if not user.check_password(password or ""):
        raise ValidationError({"password": ["Password is incorrect."]})
    device = confirmed_totp_device(user)
    code_clean = (code or "").strip()
    # Only a well-shaped TOTP (exactly `digits` numeric chars) reaches
    # django-otp verify_token. Recovery codes (8-char base32) and other
    # malformed input are rejected here without consuming the device's
    # exponential throttle (1s/2s/... backoff), which otherwise locks out
    # a genuine TOTP entered immediately afterwards (CI run #5 failure:
    # test_mfa_disable_and_regenerate_reject_recovery_codes control step
    # got 400 "Invalid code." inside the backoff window on the faster
    # runner). Genuine 6-digit guesses still go through verify_token
    # and remain throttled.
    if (
        device is None
        or not code_clean.isdigit()
        or len(code_clean) != device.digits
        or not device.verify_token(code_clean)
    ):
        raise ValidationError({"code": ["Invalid code."]})


def disable_totp(request: Any, user: User, password: str, code: str) -> None:
    _verify_password_and_totp(user, password, code)
    with transaction.atomic():
        TOTPDevice.objects.filter(user=user).delete()
        StaticDevice.objects.filter(user=user).delete()
        record_event(
            user,
            SecurityEventType.MFA_DISABLED,
            email_for_hash=user.email,
            request_id=request_id_of(request),
        )


def regenerate_recovery_codes(request: Any, user: User, password: str, code: str) -> list[str]:
    _verify_password_and_totp(user, password, code)
    with transaction.atomic():
        return _generate_recovery_codes(user)


# ---------------------------------------------------------------------------
# Password reset
# ---------------------------------------------------------------------------


def email_configured() -> bool:
    return bool(getattr(settings, "EMAIL_CONFIGURED", False))


def request_password_reset(request: Any, email: str) -> None:
    email_norm = normalize_email(email or "")
    ip = get_client_ip(request)
    # Always-identical responses; every request atomically consumes a slot
    # for both buckets (fail closed if the throttle backend is unavailable).
    reserve_throttle("reset_req_email", email_norm, 5, 3600)
    reserve_throttle("reset_req_ip", ip, 20, 3600)

    if not email_configured():
        return
    try:
        user = User.objects.get(email=email_norm)
    except User.DoesNotExist:
        return
    if not user.is_active or user.anonymised_at is not None:
        return

    token_id = uuid.uuid4()
    nonce = new_token_nonce()
    plain = derive_email_token(RESET_TOKEN_PURPOSE, token_id, nonce)
    with transaction.atomic():
        now = timezone.now()
        PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(used_at=now)
        token = PasswordResetToken.objects.create(
            id=token_id,
            user=user,
            token_nonce=nonce,
            token_hash=token_hash(plain),
            expires_at=now + timedelta(seconds=RESET_TOKEN_SECONDS),
        )
    # Id-only task after commit: the worker re-derives the token from the row
    # nonce + SECRET_KEY and verifies the stored hash (ADR 0046).
    from apps.accounts.tasks import send_email

    enqueue_after_commit(send_email, str(token.id))


def _reset_token_verified(token: PasswordResetToken) -> bool:
    """Fail closed for legacy blank nonces, tampered rows and rotated keys."""
    return (
        verify_email_token(
            RESET_TOKEN_PURPOSE,
            token.id,
            token.token_nonce,
            token.token_hash,
        )
        is not None
    )


def confirm_password_reset(request: Any, plain_token: str, new_password: str) -> None:
    ip = get_client_ip(request)
    reserve_throttle("reset_confirm_ip", ip, 10, 15 * 60)
    hashed = token_hash(plain_token or "")
    now = timezone.now()
    token = (
        PasswordResetToken.objects.select_related("user")
        .filter(token_hash=hashed, used_at__isnull=True, expires_at__gt=now)
        .first()
    )
    if token is None or not _reset_token_verified(token):
        raise ValidationError({"token": ["Invalid or expired token."]})
    user = token.user
    if not user.is_active or user.anonymised_at is not None:
        raise ValidationError({"token": ["Invalid or expired token."]})
    try:
        _validate_new_password(new_password, user)
    except ValidationError:
        raise

    with transaction.atomic():
        locked_token = (
            PasswordResetToken.objects.select_for_update()
            .filter(pk=token.pk, used_at__isnull=True, expires_at__gt=timezone.now())
            .first()
        )
        if locked_token is None or not _reset_token_verified(locked_token):
            raise ValidationError({"token": ["Invalid or expired token."]})
        lock_now = timezone.now()
        locked_token.used_at = lock_now
        locked_token.save(update_fields=["used_at", "updated_at"])
        locked = User.objects.select_for_update().get(pk=user.pk)
        locked.set_password(new_password)
        locked.session_epoch = int(locked.session_epoch) + 1
        locked.save(update_fields=["password", "session_epoch", "updated_at"])
        PasswordResetToken.objects.filter(user=locked, used_at__isnull=True).update(
            used_at=lock_now
        )
        record_event(
            locked,
            SecurityEventType.PASSWORD_RESET,
            email_for_hash=locked.email,
            request_id=request_id_of(request),
        )
        # The mailbox owner proved who they are: a reset also ends a lockout.
        transaction.on_commit(lambda: clear_login_lock(locked.email))


# ---------------------------------------------------------------------------
# Anonymisation (ADR 0035)
# ---------------------------------------------------------------------------


@transaction.atomic
def anonymise_account(user: User, request_id: str = "") -> bool:
    """Anonymise an account in place (ADR 0035).

    Returns ``True`` when the row was changed and ``False`` when it was
    already anonymised (idempotent). The user row is never deleted.
    """
    locked = User.objects.select_for_update().get(pk=user.pk)
    if locked.anonymised_at is not None:
        return False
    now = timezone.now()
    locked.email = f"anonymised-{uuid.uuid4()}@invalid"
    locked.display_name = "Anonymised user"
    locked.is_active = False
    locked.anonymised_at = now
    locked.session_epoch = int(locked.session_epoch) + 1
    locked.set_unusable_password()
    locked.save(
        update_fields=[
            "email",
            "display_name",
            "is_active",
            "anonymised_at",
            "session_epoch",
            "password",
            "updated_at",
        ]
    )
    PasswordResetToken.objects.filter(user=locked, used_at__isnull=True).update(used_at=now)
    TOTPDevice.objects.filter(user=locked).delete()
    StaticToken.objects.filter(device__user=locked).delete()
    StaticDevice.objects.filter(user=locked).delete()
    record_event(
        locked,
        SecurityEventType.USER_ANONYMISED,
        request_id=request_id,
    )
    user.email = locked.email
    user.display_name = locked.display_name
    user.is_active = locked.is_active
    user.anonymised_at = locked.anonymised_at
    user.session_epoch = locked.session_epoch
    user.password = locked.password
    return True


# ---------------------------------------------------------------------------
# Purge
# ---------------------------------------------------------------------------


def purge_expired() -> dict[str, int]:
    retention_days = int(getattr(settings, "SECURITY_EVENT_RETENTION_DAYS", 180))
    now = timezone.now()
    events_cutoff = now - timedelta(days=retention_days)
    events_deleted, _ = SecurityEvent.objects.filter(created_at__lt=events_cutoff).delete()
    token_cutoff = now - timedelta(days=7)
    tokens_deleted, _ = PasswordResetToken.objects.filter(used_at__lt=token_cutoff).delete()
    expired_deleted, _ = PasswordResetToken.objects.filter(
        used_at__isnull=True, expires_at__lt=token_cutoff
    ).delete()
    return {
        "security_events": int(events_deleted),
        "password_reset_tokens": int(tokens_deleted) + int(expired_deleted),
    }
