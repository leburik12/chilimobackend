"""
Dev seed — creates a partner, a destination, three live properties with
rooms/rates/inventory, and a home CMS page.

Usage:
    python manage.py shell < seeds/dev_partners.py

The `run()` call at module level is intentional: Django's shell does not
set `__name__ == "__main__"`, so the classic guard would silently skip
the entire seed.
"""

from datetime import timedelta

from django.contrib.gis.geos import Point
from django.utils import timezone

from apps.accounts.models import Partner
from apps.cms.models import Page, Slot
from apps.geo.models import Destination, Landmark
from apps.media.models import MediaAsset
from apps.stays.models import (
    CancellationPolicy,
    InventoryNight,
    Property,
    PropertyContent,
    PropertyPolicy,
    PropertyPhoto,
    RateNight,
    RatePlan,
    RoomType,
)
from apps.taxonomy.models import TaxonomyTerm


def run() -> None:
    print("Seeding dev data...")

    # ---- Taxonomy terms (closed sets) ----
    hotel_type, _ = TaxonomyTerm.objects.get_or_create(
        family="property_type",
        code="hotel",
        defaults={"label_en": "Hotel"},
    )
    hotel_style, _ = TaxonomyTerm.objects.get_or_create(
        family="property_family",
        code="hotel_style",
        defaults={"label_en": "Hotel-style"},
    )
    photo_cat, _ = TaxonomyTerm.objects.get_or_create(
        family="photo_category",
        code="exterior",
        defaults={"label_en": "Exterior"},
    )

    # ---- Partner ----
    partner, _ = Partner.objects.get_or_create(
        legal_name="Chilimo Dev Partners PLC",
        defaults={"kind": "business", "country": "ET", "status": "active"},
    )

    # ---- Destination: region then city ----
    region, _ = Destination.objects.get_or_create(
        slug="addis-region",
        defaults={
            "name": "Addis Ababa Region",
            "type": "region",
            "country": "ET",
            "location": Point(38.7578, 9.0192, srid=4326),
        },
    )
    city, _ = Destination.objects.get_or_create(
        slug="addis-ababa",
        defaults={
            "name": "Addis Ababa",
            "type": "city",
            "region": region,
            "country": "ET",
            "location": Point(38.7578, 9.0192, srid=4326),
        },
    )

    # ---- Landmark ----
    Landmark.objects.get_or_create(
        destination=city,
        name="Bole International Airport",
        defaults={
            "type": "airport",
            "location": Point(38.7993, 8.9779, srid=4326),
        },
    )

    # ---- Properties ----
    properties = [
        ("dev-hotel-1", "Chilimo Grand Hotel", 4, Point(38.7578, 9.0192, srid=4326)),
        ("dev-lodge-1", "Simien Eco Lodge", 5, Point(38.7650, 9.0250, srid=4326)),
        (
            "dev-guesthouse-1",
            "Piassa Guest House",
            2,
            Point(38.7480, 9.0340, srid=4326),
        ),
    ]

    checkin = timezone.now().date() + timedelta(days=30)
    for slug, name, stars, location in properties:
        prop = _get_or_create_property(
            partner=partner,
            city=city,
            ptype=hotel_type,
            pfamily=hotel_style,
            slug=slug,
            name=name,
            stars=stars,
            location=location,
        )
        _seed_rooms_and_rates(prop, checkin, photo_cat)

    # ---- CMS home page ----
    _seed_cms_home()

    print(f"Seeded {len(properties)} properties, 1 destination, 1 CMS page.")


def _get_or_create_property(
    *, partner, city, ptype, pfamily, slug, name, stars, location
):
    prop, _ = Property.objects.get_or_create(
        slug=slug,
        defaults={
            "partner": partner,
            "type": ptype,
            "family": pfamily,
            "name": name,
            "country": "ET",
            "destination": city,
            "city": "Addis Ababa",
            "location": location,
            "location_accuracy_m": 100,
            "contract_currency": "ETB",
            "status": "live",
            "star_rating": stars,
            "star_source": "self" if stars else "none",
            "quality_score": 75,
        },
    )
    PropertyContent.objects.get_or_create(
        property=prop,
        locale="en",
        defaults={
            "summary": f"Welcome to {name}, your base in Addis.",
            "description": "A comfortable property with modern amenities.",
            "neighbourhood": "Central Addis, close to restaurants and transit.",
        },
    )
    PropertyPolicy.objects.get_or_create(
        property=prop,
        defaults={"children_allowed": True, "pets_policy": "on_request"},
    )
    return prop


def _seed_rooms_and_rates(prop, checkin, photo_cat):
    if prop.room_types.exists():
        return  # already seeded

    media, _ = MediaAsset.objects.get_or_create(
        sha256=f"seed-{prop.slug}",
        defaults={
            "storage_key": f"seed/{prop.slug}.jpg",
            "storage_bucket": "chilimo-media",
            "content_type": "image/jpeg",
            "bytes": 200_000,
            "kind": "photo",
            "status": "clean",
        },
    )
    PropertyPhoto.objects.get_or_create(
        property=prop,
        media=media,
        defaults={"category": photo_cat, "is_cover": True},
    )

    rt = RoomType.objects.create(
        property=prop,
        internal_code="STD",
        name="Standard",
        max_adults=2,
        max_occupancy=3,
        units=10,
        size_sqm=28,
    )
    cp = CancellationPolicy.objects.create(
        partner=prop.partner,
        name="Flexible",
        is_refundable=True,
        tiers=[],
    )
    plan = RatePlan.objects.create(
        room_type=rt,
        name="Flexible rate",
        cancellation_policy=cp,
        payment_model="merchant",
        currency=prop.contract_currency,
    )

    for i in range(60):  # 60 nights of inventory
        d = checkin + timedelta(days=i)
        InventoryNight.objects.get_or_create(
            room_type=rt,
            night_date=d,
            defaults={"units_total": 10, "units_sold": 0, "units_held": 0},
        )
        RateNight.objects.get_or_create(
            rate_plan=plan,
            night_date=d,
            defaults={
                "price_1_minor": 90_000,
                "price_2_minor": 100_000,
                "currency": prop.contract_currency,
            },
        )


def _seed_cms_home():
    page, _ = Page.objects.get_or_create(
        slug="home",
        defaults={"title": "Chilimo", "status": "published"},
    )
    slots = {
        "hero_title": ("text", "Ethiopia, curated.", None),
        "hero_subtitle": ("text", "Travel the historic north.", None),
        "feature_1_title": ("text", "Verified stays", None),
        "feature_1_body": ("text", "Every property inspected.", None),
    }
    for key, (kind, value, media) in slots.items():
        Slot.objects.get_or_create(
            page=page,
            slot_key=key,
            locale="en",
            variant="default",
            defaults={
                "kind": kind,
                "value_text": value,
                "media": media,
                "is_draft": False,
                "published_at": timezone.now(),
            },
        )


# Django's shell does not set __name__ == "__main__", so call run() directly.
run()
