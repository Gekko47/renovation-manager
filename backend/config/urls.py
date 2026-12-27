from django.urls import include, path, re_path

from apps.core.handlers import handler404
from apps.core.spa import spa_view
from apps.core.views import healthz_live

handler404 = handler404

urlpatterns = [
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.projects.urls")),
    path("api/v1/", include("apps.media.urls")),
    path("api/v1/", include("apps.suppliers.urls")),
    path("api/v1/", include("apps.decisions.urls")),
    path("api/v1/", include("apps.comments.urls")),
    path("api/v1/", include("apps.requirements.urls")),
    path("api/v1/", include("apps.products.urls")),
    path("api/v1/", include("apps.visits.urls")),
    path("api/v1/", include("apps.dashboard.urls")),
    path("api/v1/", include("apps.purchasing.urls")),
    path("api/v1/", include("apps.budgets.urls")),
    path("api/v1/", include("apps.exports.urls")),
    path("api/v1/", include("apps.imports.urls")),
    path("api/v1/", include("apps.ocr.urls")),
    path("api/v1/", include("apps.sorting.urls")),
    # Phase 6A.3 (ADR 0048): /healthz is a liveness JSON alias for
    # /api/v1/health/live; the canonical readiness path stays
    # /api/v1/health/ready (no /health/ready alias).
    path("healthz", healthz_live, name="healthz"),
    # Single-origin SPA shell for known exported route shapes only (last).
    re_path(r"^.*$", spa_view, name="spa"),
]
