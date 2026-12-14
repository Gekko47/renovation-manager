from django.urls import path

from apps.media.views import MediaAssetViewSet

urlpatterns = [
    path(
        "projects/<uuid:project_id>/assets/",
        MediaAssetViewSet.as_view({"get": "list", "post": "create"}),
        name="project-assets",
    ),
    path(
        "projects/<uuid:project_id>/assets/<uuid:pk>/",
        MediaAssetViewSet.as_view(
            {"get": "retrieve", "patch": "partial_update", "delete": "destroy"}
        ),
        name="project-asset-detail",
    ),
    path(
        "projects/<uuid:project_id>/assets/<uuid:pk>/share/",
        MediaAssetViewSet.as_view({"post": "share"}),
        name="project-asset-share",
    ),
    path(
        "projects/<uuid:project_id>/assets/<uuid:pk>/unshare/",
        MediaAssetViewSet.as_view({"post": "unshare"}),
        name="project-asset-unshare",
    ),
    path(
        "projects/<uuid:project_id>/assets/<uuid:pk>/links/",
        MediaAssetViewSet.as_view({"post": "create_link"}),
        name="project-asset-links",
    ),
    path(
        "projects/<uuid:project_id>/assets/<uuid:pk>/links/<uuid:link_id>/",
        MediaAssetViewSet.as_view({"delete": "unlink"}),
        name="project-asset-link-delete",
    ),
    path(
        "projects/<uuid:project_id>/assets/<uuid:pk>/content/",
        MediaAssetViewSet.as_view({"get": "content"}),
        name="project-asset-content",
    ),
]
