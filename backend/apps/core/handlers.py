from django.http import HttpRequest, JsonResponse


def handler404(request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
    request_id = getattr(request, "request_id", "") or request.headers.get("X-Request-ID", "")
    return JsonResponse(
        {
            "error": {
                "code": "not_found",
                "message": "Not found.",
                "details": {},
                "request_id": str(request_id),
            }
        },
        status=404,
    )
