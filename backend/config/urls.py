from django.urls import include, path

from apps.core.handlers import handler404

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
]
