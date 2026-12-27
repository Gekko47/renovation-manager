from django.urls import path

from apps.sorting.views import SortPhotoViewSet

urlpatterns = [
    path(
        "projects/<uuid:project_id>/sort-photos/",
        SortPhotoViewSet.as_view({"get": "list", "post": "create"}),
        name="project-sort-photos",
    ),
    path(
        "projects/<uuid:project_id>/sort-photos/place/",
        SortPhotoViewSet.as_view({"post": "place"}),
        name="project-sort-photos-place",
    ),
    path(
        "projects/<uuid:project_id>/sort-photos/dismiss/",
        SortPhotoViewSet.as_view({"post": "dismiss"}),
        name="project-sort-photos-dismiss",
    ),
]
