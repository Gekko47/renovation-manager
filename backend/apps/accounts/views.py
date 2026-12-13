"""Accounts views (ADR 0007): thin wrappers over services."""

from typing import Any, cast

from django.http import HttpRequest, HttpResponse
from django.middleware.csrf import CsrfViewMiddleware, get_token
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts import services
from apps.accounts.models import User
from apps.accounts.serializers import (
    EmptySerializer,
    LoginSerializer,
    MeSerializer,
    MfaVerifySerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RecoveryCodesSerializer,
    TotpConfirmSerializer,
    TotpDisableSerializer,
    TotpSetupSerializer,
)


def _dummy_view(request: HttpRequest) -> HttpResponse:
    return HttpResponse(status=204)


def enforce_csrf(request: Request) -> None:
    """Explicit Django CSRF enforcement for public POSTs (ADR 0007 #5)."""
    middleware = CsrfViewMiddleware(_dummy_view)
    result = middleware.process_view(request._request, _dummy_view, (), {})
    if result is not None:
        raise PermissionDenied("CSRF verification failed.")


def _user(request: Request) -> User:
    return cast(User, request.user)


@extend_schema(responses={204: EmptySerializer}, auth=[])
@api_view(["GET"])
@permission_classes([AllowAny])
def csrf_view(request: Request) -> Response:
    get_token(request._request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(request=LoginSerializer, responses={200: MeSerializer}, auth=[])
@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request: Request) -> Response:
    enforce_csrf(request)
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    result = services.attempt_login(
        request._request,
        serializer.validated_data["email"],
        serializer.validated_data["password"],
    )
    if result["mfa_required"]:
        return Response({"mfa_required": True}, status=status.HTTP_200_OK)
    return Response(services.me_payload(result["user"]), status=status.HTTP_200_OK)


@extend_schema(request=MfaVerifySerializer, responses={200: MeSerializer}, auth=[])
@api_view(["POST"])
@permission_classes([AllowAny])
def mfa_verify_view(request: Request) -> Response:
    enforce_csrf(request)
    serializer = MfaVerifySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = services.verify_mfa(request._request, serializer.validated_data["code"])
    return Response(services.me_payload(user), status=status.HTTP_200_OK)


@extend_schema(request=EmptySerializer, responses={204: EmptySerializer})
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request: Request) -> Response:
    services.logout_user(request._request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(responses={200: MeSerializer})
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me_view(request: Request) -> Response:
    return Response(services.me_payload(_user(request)))


@extend_schema(request=PasswordChangeSerializer, responses={204: EmptySerializer})
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def password_change_view(request: Request) -> Response:
    serializer = PasswordChangeSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    services.change_password(
        request._request,
        _user(request),
        serializer.validated_data["current_password"],
        serializer.validated_data["new_password"],
    )
    return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(request=PasswordResetRequestSerializer, responses={204: EmptySerializer}, auth=[])
@api_view(["POST"])
@permission_classes([AllowAny])
def password_reset_request_view(request: Request) -> Response:
    enforce_csrf(request)
    serializer = PasswordResetRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    services.request_password_reset(request._request, serializer.validated_data["email"])
    return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(request=PasswordResetConfirmSerializer, responses={204: EmptySerializer}, auth=[])
@api_view(["POST"])
@permission_classes([AllowAny])
def password_reset_confirm_view(request: Request) -> Response:
    enforce_csrf(request)
    serializer = PasswordResetConfirmSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    services.confirm_password_reset(
        request._request,
        serializer.validated_data["token"],
        serializer.validated_data["new_password"],
    )
    return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(request=EmptySerializer, responses={204: EmptySerializer})
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def revoke_all_view(request: Request) -> Response:
    services.revoke_all_sessions(request._request, _user(request))
    return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(request=EmptySerializer, responses={200: TotpSetupSerializer})
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def totp_setup_view(request: Request) -> Response:
    data = services.setup_totp(_user(request))
    return Response(data, status=status.HTTP_200_OK)


@extend_schema(request=TotpConfirmSerializer, responses={200: RecoveryCodesSerializer})
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def totp_confirm_view(request: Request) -> Response:
    serializer = TotpConfirmSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    codes = services.confirm_totp(
        request._request, _user(request), serializer.validated_data["code"]
    )
    return Response({"recovery_codes": codes}, status=status.HTTP_200_OK)


@extend_schema(request=TotpDisableSerializer, responses={204: EmptySerializer})
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def totp_disable_view(request: Request) -> Response:
    serializer = TotpDisableSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    services.disable_totp(
        request._request,
        _user(request),
        serializer.validated_data["password"],
        serializer.validated_data["code"],
    )
    return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(request=TotpDisableSerializer, responses={200: RecoveryCodesSerializer})
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def recovery_codes_regenerate_view(request: Request) -> Response:
    serializer = TotpDisableSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    codes = services.regenerate_recovery_codes(
        request._request,
        _user(request),
        serializer.validated_data["password"],
        serializer.validated_data["code"],
    )
    return Response({"recovery_codes": codes}, status=status.HTTP_200_OK)


_ = Any
