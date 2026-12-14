from typing import Any

from apps.suppliers.models import Supplier, SupplierBranch


def make_supplier(project: Any, name: str = "Acme Supplies", **kwargs: Any) -> Supplier:
    kwargs.setdefault("supplier_type", "retailer")
    return Supplier.objects.create(project=project, name=name, **kwargs)


def make_branch(
    project: Any, supplier: Supplier, name: str = "Acme Central", **kwargs: Any
) -> SupplierBranch:
    return SupplierBranch.objects.create(project=project, supplier=supplier, name=name, **kwargs)
