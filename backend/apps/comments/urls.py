from django.urls import path

from apps.comments.views import CommentViewSet

urlpatterns = [
    path(
        "projects/<uuid:project_id>/comments/",
        CommentViewSet.as_view({"get": "list", "post": "create"}),
        name="project-comments",
    ),
]
