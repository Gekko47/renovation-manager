from django.urls import path

from apps.purchasing.views import DeliveryViewSet, PurchaseOrderViewSet

urlpatterns = [
    path(
        "projects/<uuid:project_id>/purchase-orders/",
        PurchaseOrderViewSet.as_view({"get": "list", "post": "create"}),
        name="project-purchase-orders",
    ),
    path(
        "projects/<uuid:project_id>/purchase-orders/approved-items/",
        PurchaseOrderViewSet.as_view({"get": "approved_items"}),
        name="project-purchase-orders-approved-items",
    ),
    path(
        "projects/<uuid:project_id>/purchase-orders/<uuid:pk>/",
        PurchaseOrderViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="project-purchase-order-detail",
    ),
    path(
        "projects/<uuid:project_id>/purchase-orders/<uuid:pk>/lines/",
        PurchaseOrderViewSet.as_view({"post": "add_line"}),
        name="project-purchase-order-lines",
    ),
    path(
        "projects/<uuid:project_id>/purchase-orders/<uuid:pk>/lines/<uuid:line_id>/",
        PurchaseOrderViewSet.as_view({"patch": "update_line", "delete": "remove_line"}),
        name="project-purchase-order-line-detail",
    ),
    path(
        "projects/<uuid:project_id>/purchase-orders/<uuid:pk>/place/",
        PurchaseOrderViewSet.as_view({"post": "place"}),
        name="project-purchase-order-place",
    ),
    path(
        "projects/<uuid:project_id>/purchase-orders/<uuid:pk>/cancel/",
        PurchaseOrderViewSet.as_view({"post": "cancel"}),
        name="project-purchase-order-cancel",
    ),
    path(
        "projects/<uuid:project_id>/deliveries/",
        DeliveryViewSet.as_view({"get": "list", "post": "create"}),
        name="project-deliveries",
    ),
    path(
        "projects/<uuid:project_id>/deliveries/<uuid:pk>/receive/",
        DeliveryViewSet.as_view({"post": "receive"}),
        name="project-delivery-receive",
    ),
    path(
        "projects/<uuid:project_id>/deliveries/<uuid:pk>/cancel/",
        DeliveryViewSet.as_view({"post": "cancel"}),
        name="project-delivery-cancel",
    ),
]
