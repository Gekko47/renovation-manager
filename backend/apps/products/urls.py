from django.urls import path

from apps.products.views import (
    OfferPriceViewSet,
    OfferViewSet,
    PhotoViewSet,
    ProductOptionViewSet,
    RequirementComparisonViewSet,
    RoomItemViewSet,
)

urlpatterns = [
    path(
        "projects/<uuid:project_id>/options/",
        ProductOptionViewSet.as_view({"get": "list", "post": "create"}),
        name="project-options",
    ),
    path(
        "projects/<uuid:project_id>/options/<uuid:pk>/",
        ProductOptionViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="project-option-detail",
    ),
    path(
        "projects/<uuid:project_id>/options/<uuid:pk>/complete/",
        ProductOptionViewSet.as_view({"post": "complete"}),
        name="project-option-complete",
    ),
    path(
        "projects/<uuid:project_id>/options/<uuid:pk>/status/",
        ProductOptionViewSet.as_view({"post": "status"}),
        name="project-option-status",
    ),
    path(
        "projects/<uuid:project_id>/options/<uuid:pk>/archive/",
        ProductOptionViewSet.as_view({"post": "archive"}),
        name="project-option-archive",
    ),
    path(
        "projects/<uuid:project_id>/options/<uuid:pk>/restore/",
        ProductOptionViewSet.as_view({"post": "restore"}),
        name="project-option-restore",
    ),
    path(
        "projects/<uuid:project_id>/options/<uuid:pk>/preferred-offer/",
        ProductOptionViewSet.as_view({"post": "preferred_offer"}),
        name="project-option-preferred-offer",
    ),
    path(
        "projects/<uuid:project_id>/options/<uuid:option_id>/offers/",
        OfferViewSet.as_view({"get": "list", "post": "create"}),
        name="project-option-offers",
    ),
    path(
        "projects/<uuid:project_id>/options/<uuid:option_id>/offers/<uuid:pk>/",
        OfferViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="project-option-offer-detail",
    ),
    path(
        "projects/<uuid:project_id>/options/<uuid:option_id>/offers/<uuid:pk>/archive/",
        OfferViewSet.as_view({"post": "archive"}),
        name="project-option-offer-archive",
    ),
    path(
        "projects/<uuid:project_id>/options/<uuid:option_id>/offers/<uuid:pk>/restore/",
        OfferViewSet.as_view({"post": "restore"}),
        name="project-option-offer-restore",
    ),
    path(
        "projects/<uuid:project_id>/options/<uuid:option_id>/offers/<uuid:offer_id>/prices/",
        OfferPriceViewSet.as_view({"get": "list", "post": "create"}),
        name="project-option-offer-prices",
    ),
    path(
        "projects/<uuid:project_id>/requirements/<uuid:pk>/comparison/",
        RequirementComparisonViewSet.as_view({"get": "retrieve"}),
        name="project-requirement-comparison",
    ),
    path(
        "projects/<uuid:project_id>/room-items/",
        RoomItemViewSet.as_view({"get": "list"}),
        name="project-room-items",
    ),
    path(
        "projects/<uuid:project_id>/photos/",
        PhotoViewSet.as_view({"get": "list"}),
        name="project-photos",
    ),
    path(
        "projects/<uuid:project_id>/photos/summary/",
        PhotoViewSet.as_view({"get": "summary"}),
        name="project-photo-summary",
    ),
]
