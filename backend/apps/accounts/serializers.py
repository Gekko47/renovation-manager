from typing import Any

from rest_framework import serializers


class CsrfSerializer(serializers.Serializer[Any]):
    pass


class LoginSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class MfaRequiredSerializer(serializers.Serializer[Any]):
    mfa_required = serializers.BooleanField()


class LowStorageSerializer(serializers.Serializer[Any]):
    free_bytes = serializers.IntegerField(read_only=True)


class MeSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    display_name = serializers.CharField()
    can_create_projects = serializers.BooleanField()
    mfa_enabled = serializers.BooleanField()
    must_change_password = serializers.BooleanField(read_only=True)
    # True while the server requires two-factor authentication and it is not set up yet.
    mfa_setup_required = serializers.BooleanField(read_only=True)
    # Only for accounts that can create projects, and only when space is low.
    low_storage = LowStorageSerializer(read_only=True, allow_null=True)
    features = serializers.DictField(child=serializers.BooleanField(), allow_empty=True)


class MfaVerifySerializer(serializers.Serializer[Any]):
    code = serializers.CharField(max_length=64)


class PasswordChangeSerializer(serializers.Serializer[Any]):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)


class PasswordResetRequestSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer[Any]):
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)


class TotpSetupSerializer(serializers.Serializer[Any]):
    secret = serializers.CharField()
    provisioning_uri = serializers.CharField()


class TotpConfirmSerializer(serializers.Serializer[Any]):
    code = serializers.CharField(max_length=16)


class RecoveryCodesSerializer(serializers.Serializer[Any]):
    recovery_codes = serializers.ListField(child=serializers.CharField())


class TotpDisableSerializer(serializers.Serializer[Any]):
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    code = serializers.CharField(max_length=16)


class EmptySerializer(serializers.Serializer[Any]):
    pass
