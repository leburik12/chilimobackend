"""CMS selectors — read the published slots for one page."""

from __future__ import annotations

from apps.cms.models import Page, Slot


def get_published_page(
    *, slug: str, locale: str = "en", variant: str = "default"
) -> dict | None:
    """
    Return {"page": slug, "locale": ..., "slots": {...}} for a published page.

    If no slots exist for the requested locale, falls back to the page's
    default locale. Slots are filtered to is_draft=False.
    """
    try:
        page = Page.objects.get(slug=slug, status="published", deleted_at__isnull=True)
    except Page.DoesNotExist:
        return None

    slots_qs = Slot.objects.filter(
        page=page, locale=locale, variant=variant, is_draft=False
    ).select_related("media")
    if not slots_qs.exists() and locale != page.locale_default:
        slots_qs = Slot.objects.filter(
            page=page, locale=page.locale_default, variant=variant, is_draft=False
        ).select_related("media")

    slots: dict[str, dict] = {}
    for slot in slots_qs:
        slots[slot.slot_key] = _slot_payload(slot)

    return {
        "page": page.slug,
        "locale": locale,
        "variant": variant,
        "slots": slots,
    }


def _slot_payload(slot: Slot) -> dict:
    payload = {"kind": slot.kind}
    if slot.value_text:
        payload["value_text"] = slot.value_text
    if slot.value_json is not None:
        payload["value_json"] = slot.value_json
    if slot.media:
        payload["media"] = {
            "storage_key": slot.media.storage_key,
            "storage_bucket": slot.media.storage_bucket,
            "content_type": slot.media.content_type,
        }
    return payload
