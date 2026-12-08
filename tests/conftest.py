"""Shared pytest fixtures."""
import uuid
from datetime import date

import pytest

from apps.accounts.models import Partner
from apps.geo.models import Destination
from apps.stays.models import (
    CancellationPolicy,
    InventoryNight,
    Property,
    RoomType,
)
from apps.taxonomy.models import TaxonomyTerm


@pytest.fixture
def make_room_type_with_inventory(db):
    """
    Build a minimal, valid graph: Partner -> Region -> City -> Property
    -> RoomType -> InventoryNight. Returns (room_type, night).
    """

    def _make(*, units_total: int, night: date):
        # 1. Partner
        partner = Partner.objects.create(
            kind="business",
            legal_name=f"Test Partner {uuid.uuid4().hex[:6]}",
            country="ET",
        )

        # 2. Parent region (required by the CHECK on Destination)
        region = Destination.objects.create(
            slug=f"region-{uuid.uuid4().hex[:6]}",
            name="Test Region",
            type="region",
            country="ET",
            location="SRID=4326;POINT(38.7578 9.0192)",
        )

        # 3. City destination, child of the region
        city = Destination.objects.create(
            slug=f"city-{uuid.uuid4().hex[:6]}",
            name="Test City",
            type="city",
            region=region,
            country="ET",
            location="SRID=4326;POINT(38.7578 9.0192)",
        )

        # 4. Taxonomy terms (property type + family)
        ptype = TaxonomyTerm.objects.create(
            family="property_type", code="hotel", label_en="Hotel",
        )
        pfamily = TaxonomyTerm.objects.create(
            family="property_family", code="hotel_style", label_en="Hotel-style",
        )

        # 5. Property
        prop = Property.objects.create(
            partner=partner,
            type=ptype,
            family=pfamily,
            slug=f"prop-{uuid.uuid4().hex[:6]}",
            name="Test Property",
            country="ET",
            destination=city,
            location="SRID=4326;POINT(38.7578 9.0192)",
            contract_currency="ETB",
            status="live",
        )

        # 6. RoomType
        rt = RoomType.objects.create(
            property=prop,
            internal_code="STD",
            name="Standard",
            max_adults=2,
            max_occupancy=2,
            units=units_total,
        )

        # 7. CancellationPolicy (needed if this fixture is reused for rate plans)
        CancellationPolicy.objects.create(
            partner=partner,
            name="Flexible",
            is_refundable=True,
            tiers=[],
        )

        # 8. InventoryNight
        InventoryNight.objects.create(
            room_type=rt,
            night_date=night,
            units_total=units_total,
            units_sold=0,
            units_held=0,
            closed=False,
        )
        return rt, night

    return _make
