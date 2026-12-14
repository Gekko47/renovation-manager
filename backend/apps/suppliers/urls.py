from django.urls import path

from apps.suppliers.views import SupplierBranchViewSet, SupplierViewSet

urlpatterns = [
    path(
        "projects/<uuid:project_id>/suppliers/",
        SupplierViewSet.as_view({"get": "list", "post": "create"}),
        name="project-suppliers",
    ),
    path(
        "projects/<uuid:project_id>/suppliers/<uuid:pk>/",
        SupplierViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="project-supplier-detail",
    ),
    path(
        "projects/<uuid:project_id>/suppliers/<uuid:pk>/archive/",
        SupplierViewSet.as_view({"post": "archive"}),
        name="project-supplier-archive",
    ),
    path(
        "projects/<uuid:project_id>/suppliers/<uuid:pk>/restore/",
        SupplierViewSet.as_view({"post": "restore"}),
        name="project-supplier-restore",
    ),
    path(
        "projects/<uuid:project_id>/suppliers/<uuid:supplier_id>/branches/",
        SupplierBranchViewSet.as_view({"get": "list", "post": "create"}),
        name="project-supplier-branches",
    ),
    path(
        "projects/<uuid:project_id>/suppliers/<uuid:supplier_id>/branches/<uuid:pk>/",
        SupplierBranchViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="project-supplier-branch-detail",
    ),
    path(
        "projects/<uuid:project_id>/suppliers/<uuid:supplier_id>/branches/<uuid:pk>/archive/",
        SupplierBranchViewSet.as_view({"post": "archive"}),
        name="project-supplier-branch-archive",
    ),
    path(
        "projects/<uuid:project_id>/suppliers/<uuid:supplier_id>/branches/<uuid:pk>/restore/",
        SupplierBranchViewSet.as_view({"post": "restore"}),
        name="project-supplier-branch-restore",
    ),
]
