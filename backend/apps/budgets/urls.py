from django.urls import path

from apps.budgets.views import BudgetAllocationViewSet, BudgetViewSet

urlpatterns = [
    path(
        "projects/<uuid:project_id>/budget/",
        BudgetViewSet.as_view({"get": "summary"}),
        name="project-budget",
    ),
    path(
        "projects/<uuid:project_id>/budget/allocations/",
        BudgetAllocationViewSet.as_view({"get": "list", "post": "create"}),
        name="project-budget-allocations",
    ),
    path(
        "projects/<uuid:project_id>/budget/allocations/<uuid:pk>/",
        BudgetAllocationViewSet.as_view({"patch": "partial_update"}),
        name="project-budget-allocation-detail",
    ),
]
