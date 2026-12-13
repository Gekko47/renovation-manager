from typing import Any

from drf_spectacular.extensions import OpenApiAuthenticationExtension

from apps.core.authentication import SessionAuthentication401


class SessionAuthentication401Extension(OpenApiAuthenticationExtension):
    target_class = SessionAuthentication401
    name = "sessionAuth"

    def get_security_definition(self, auto_schema: Any) -> dict[str, Any]:
        return {
            "type": "apiKey",
            "in": "cookie",
            "name": "sessionid",
            "description": "Django session cookie",
        }
