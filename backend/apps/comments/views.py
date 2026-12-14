"""Comments views: thin wrappers over services/selectors (plan 3.3, ADR 0021 M1/M8)."""

from typing import Any, cast

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.comments import selectors, services
from apps.comments.models import Comment
from apps.comments.serializers import CommentSerializer
from apps.products import selectors as product_selectors
from apps.products.models import ProductOption
from apps.projects.scoping import ProjectScopedViewSet
from apps.requirements import selectors as req_selectors
from apps.requirements.models import Requirement


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


class CommentViewSet(ProjectScopedViewSet):
    serializer_class = CommentSerializer
    # capability_map declares the coarse gate (comments.write_shared for
    # create); comments.services.create_comment re-enforces the
    # per-visibility split inside the transaction: internal comments
    # require internal.view, shared comments require comments.write_shared.
    # The capability system is intentionally not restructured per-visibility.
    capability_map = {
        "list": "project.view",
        "create": "comments.write_shared",
    }
    http_method_names = ["get", "post", "head", "options"]
    ordering_fields = ["created_at"]
    ordering = ["created_at"]

    def _requirement_param(self) -> Any:
        return self.request.query_params.get("requirement")

    def _option_param(self) -> Any:
        return self.request.query_params.get("option")

    def _check_target_visible(self, requirement_id: Any = None, option_id: Any = None) -> None:
        """Hidden-from-role target -> 404 (M1); foreign/nonexistent -> 404."""
        if requirement_id:
            if not (
                req_selectors.visible_to(self.member, Requirement)
                .filter(id=requirement_id)
                .exists()
            ):
                raise NotFound("Requirement not found.")
        if option_id:
            if not (
                product_selectors.visible_to(self.member, ProductOption)
                .filter(id=option_id)
                .exists()
            ):
                raise NotFound("Option not found.")

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Comment.objects.none()
        return selectors.visible_to(
            self.member,
            requirement_id=self._requirement_param(),
            option_id=self._option_param(),
        )

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        if self._requirement_param() and self._option_param():
            raise ValidationError({"requirement": ["Specify only one of requirement or option."]})
        self._check_target_visible(
            requirement_id=self._requirement_param(), option_id=self._option_param()
        )
        return super().list(request, *args, **kwargs)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        requirement = serializer.validated_data.get("requirement")
        option = serializer.validated_data.get("option")
        # External members posting on a hidden target get 404 (M1).
        self._check_target_visible(
            requirement_id=requirement.id if requirement else None,
            option_id=option.id if option else None,
        )
        obj = services.create_comment(
            _user(request),
            self.project,
            self.member,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)
