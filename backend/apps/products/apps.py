from django.apps import AppConfig


class ProductsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.products"
    label = "products"

    def ready(self) -> None:
        from apps.media.targets import register_target

        # Phase 6 (ADR 0019 M7): register product_option and offer targets.
        register_target(
            "product_option",
            "products",
            "ProductOption",
            visible_hook=_product_option_visible,
            room_hook=lambda option: option.requirement and option.requirement.room_id,
        )
        register_target(
            "offer",
            "products",
            "Offer",
            visible_hook=_offer_visible,
            room_hook=lambda offer: offer.option.requirement and offer.option.requirement.room_id,
        )


def _requirement_external_visible(requirement: object) -> bool:
    from apps.requirements import workflow as req_workflow

    if requirement is None or getattr(requirement, "archived_at", None) is not None:
        return False
    status = str(getattr(requirement, "status", ""))
    if status in req_workflow.EXTERNAL_VISIBLE:
        return True
    return (
        status == "on_hold"
        and str(getattr(requirement, "status_before_pause", "") or "")
        in req_workflow.EXTERNAL_VISIBLE
    )


def _option_external_visible(option: object) -> bool:
    return bool(
        getattr(option, "status", None) == "approved"
        and not getattr(option, "is_draft", True)
        and getattr(option, "archived_at", None) is None
        and _requirement_external_visible(getattr(option, "requirement", None))
    )


def _product_option_visible(member: object, obj: object) -> bool:
    if not bool(getattr(member, "is_external", False)):
        return getattr(obj, "archived_at", None) is None
    return _option_external_visible(obj)


def _offer_visible(member: object, obj: object) -> bool:
    if getattr(obj, "archived_at", None) is not None:
        return False
    if not bool(getattr(member, "is_external", False)):
        return True
    option = getattr(obj, "option", None)
    if option is None:
        return False
    return bool(
        getattr(option, "preferred_offer_id", None) == getattr(obj, "id", None)
        and _option_external_visible(option)
    )
