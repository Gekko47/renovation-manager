from django.urls import path

from apps.requirements.views import CategoryViewSet, RequirementViewSet, RoomViewSet

urlpatterns = [
    path(
        "projects/<uuid:project_id>/categories/",
        CategoryViewSet.as_view({"get": "list", "post": "create"}),
        name="project-categories",
    ),
    path(
        "projects/<uuid:project_id>/categories/<uuid:pk>/",
        CategoryViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="project-category-detail",
    ),
    path(
        "projects/<uuid:project_id>/categories/<uuid:pk>/archive/",
        CategoryViewSet.as_view({"post": "archive"}),
        name="project-category-archive",
    ),
    path(
        "projects/<uuid:project_id>/categories/<uuid:pk>/restore/",
        CategoryViewSet.as_view({"post": "restore"}),
        name="project-category-restore",
    ),
    path(
        "projects/<uuid:project_id>/rooms/",
        RoomViewSet.as_view({"get": "list", "post": "create"}),
        name="project-rooms",
    ),
    path(
        "projects/<uuid:project_id>/rooms/<uuid:pk>/",
        RoomViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="project-room-detail",
    ),
    path(
        "projects/<uuid:project_id>/rooms/<uuid:pk>/archive/",
        RoomViewSet.as_view({"post": "archive"}),
        name="project-room-archive",
    ),
    path(
        "projects/<uuid:project_id>/rooms/<uuid:pk>/restore/",
        RoomViewSet.as_view({"post": "restore"}),
        name="project-room-restore",
    ),
    path(
        "projects/<uuid:project_id>/requirements/",
        RequirementViewSet.as_view({"get": "list", "post": "create"}),
        name="project-requirements",
    ),
    path(
        "projects/<uuid:project_id>/requirements/<uuid:pk>/",
        RequirementViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="project-requirement-detail",
    ),
    path(
        "projects/<uuid:project_id>/requirements/<uuid:pk>/archive/",
        RequirementViewSet.as_view({"post": "archive"}),
        name="project-requirement-archive",
    ),
    path(
        "projects/<uuid:project_id>/requirements/<uuid:pk>/restore/",
        RequirementViewSet.as_view({"post": "restore"}),
        name="project-requirement-restore",
    ),
    path(
        "projects/<uuid:project_id>/requirements/<uuid:pk>/transition/",
        RequirementViewSet.as_view({"post": "transition"}),
        name="project-requirement-transition",
    ),
    path(
        "projects/<uuid:project_id>/requirements/<uuid:pk>/history/",
        RequirementViewSet.as_view({"get": "history"}),
        name="project-requirement-history",
    ),
]
