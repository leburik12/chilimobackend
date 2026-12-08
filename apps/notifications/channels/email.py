"""
Email channel. Renders the branded HTML template and sends via Django's
email backend.

Each notification has three template files:
    <name>.subject.txt    — subject line
    <name>.body.txt       — plain-text fallback
    <name>.body.html      — body content, wrapped in `_layout.html` at render time

Layout: `_layout.html` provides the header (logo), body slot, and footer.
It's loaded once per render and the body content is substituted into
`{{ body_content }}`.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.mail import EmailMultiAlternatives


_TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates" / "email"

BRAND = {
    "name": "Chilimo",
    "tagline": "Ethiopia, curated.",
    "primary": "#1a3d2b",
    "secondary": "#c9a961",
    "text": "#1f2937",
    "muted": "#6b7280",
    "surface": "#f9fafb",
    "logo_url": "https://cdn.chilimo.com/brand/logo.png",
    "support_email": "support@chilimo.com",
    "address": "Bole, Addis Ababa, Ethiopia",
    "website": "https://chilimo.com",
    "year": str(datetime.now().year),
}


class EmailChannel:
    name = "email"

    def send(self, *, template: str, recipient: str, payload: dict) -> str:
        subject, text, html = self._render(template, payload)
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient],
        )
        if html:
            msg.attach_alternative(html, "text/html")
        msg.send()
        return f"sent-to:{recipient}"

    def _render(self, template: str, payload: dict) -> tuple[str, str, str]:
        subject_tpl = _TEMPLATE_DIR / f"{template}.subject.txt"
        text_tpl = _TEMPLATE_DIR / f"{template}.body.txt"
        body_html_tpl = _TEMPLATE_DIR / f"{template}.body.html"
        layout_tpl = _TEMPLATE_DIR / "_layout.html"

        if not subject_tpl.exists():
            raise FileNotFoundError(f"Missing subject template: {subject_tpl}")
        if not layout_tpl.exists():
            raise FileNotFoundError(f"Missing layout template: {layout_tpl}")

        merge = {**BRAND, **{k: str(v) for k, v in payload.items()}}

        subject = _substitute(subject_tpl.read_text().strip(), merge)
        text = _substitute(
            text_tpl.read_text() if text_tpl.exists() else "", merge,
        )
        body_html = _substitute(
            body_html_tpl.read_text() if body_html_tpl.exists() else "",
            merge,
        )
        # Wrap body in the shared layout
        full_html = _substitute(
            layout_tpl.read_text(), {**merge, "body_content": body_html, "subject": subject},
        )

        return subject, text, full_html


def _substitute(template: str, values: dict) -> str:
    """
    Replace `{{ key }}` or `{{key}}` with `values[key]`.
    Leaves unknown keys as-is so missing values are visible rather than silent.
    """
    def repl(match: re.Match) -> str:
        key = match.group(1).strip()
        return str(values.get(key, match.group(0)))

    return re.sub(r"\{\{\s*([\w.]+)\s*\}\}", repl, template)
