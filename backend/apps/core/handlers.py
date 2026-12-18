from django.http import HttpRequest, JsonResponse

from apps.core.middleware import resolve_request_id


def handler404(request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
    request_id = getattr(request, "request_id", "") or resolve_request_id(
        request.headers.get("X-Request-ID")
    )
    return JsonResponse(
        {
            "error": {
                "code": "not_found",
                "message": "Not found.",
                "details": {},
                "request_id": request_id,
            }
        },
        status=404,
    )
