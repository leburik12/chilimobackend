"""Proves the branded email renders with logo, brand colors, and payload."""

from apps.notifications.channels.email import EmailChannel


def test_booking_confirmed_renders_full_branding():
    ch = EmailChannel()
    subject, text, html = ch._render(
        "booking_confirmed",
        {
            "guest_name": "Sam",
            "property_name": "Chilimo Grand",
            "checkin": "2027-01-15",
            "checkout": "2027-01-17",
            "adults": 2,
            "children": 0,
            "total": "2,000.00",
            "currency": "ETB",
            "order_ref": "CH-2027-123456",
        },
    )

    # Subject has the variable substituted
    assert "CH-2027-123456" in subject
    assert "Chilimo" in subject

    # HTML contains brand logo, colors, footer
    assert "logo.png" in html
    assert "#1a3d2b" in html  # primary
    assert "support@chilimo.com" in html
    assert "Unsubscribe" in html
    assert "© " in html

    # HTML contains the payload
    assert "Sam" in html
    assert "Chilimo Grand" in html
    assert "2,000.00" in html
    assert "ETB" in html

    # Plaintext fallback has the payload but no HTML
    assert "Sam" in text
    assert "CH-2027-123456" in text
    assert "<" not in text
