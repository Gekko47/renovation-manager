from django.urls import path

from apps.visits.views import (
    SupplierOverviewViewSet,
    SupplierProductViewSet,
    SupplierVisitViewSet,
    VisitActionViewSet,
)

urlpatterns = [
    path(
        "projects/<uuid:project_id>/supplier-overviews/",
        SupplierOverviewViewSet.as_view({"get": "list"}),
        name="project-supplier-overviews",
    ),
    path(
        "projects/<uuid:project_id>/suppliers/<uuid:supplier_id>/products/",
        SupplierProductViewSet.as_view({"get": "list"}),
        name="project-supplier-products",
    ),
    path(
        "projects/<uuid:project_id>/visits/",
        SupplierVisitViewSet.as_view({"get": "list", "post": "create"}),
        name="project-visits",
    ),
    path(
        "projects/<uuid:project_id>/visits/<uuid:pk>/",
        SupplierVisitViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="project-visit-detail",
    ),
    path(
        "projects/<uuid:project_id>/visits/<uuid:pk>/archive/",
        SupplierVisitViewSet.as_view({"post": "archive"}),
        name="project-visit-archive",
    ),
    path(
        "projects/<uuid:project_id>/visits/<uuid:pk>/restore/",
        SupplierVisitViewSet.as_view({"post": "restore"}),
        name="project-visit-restore",
    ),
    path(
        "projects/<uuid:project_id>/visits/<uuid:visit_id>/actions/",
        VisitActionViewSet.as_view({"get": "list", "post": "create"}),
        name="project-visit-actions",
    ),
    path(
        "projects/<uuid:project_id>/visits/<uuid:visit_id>/actions/<uuid:pk>/",
        VisitActionViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="project-visit-action-detail",
    ),
    path(
        "projects/<uuid:project_id>/visits/<uuid:visit_id>/actions/<uuid:pk>/complete/",
        VisitActionViewSet.as_view({"post": "complete"}),
        name="project-visit-action-complete",
    ),
]
