"""SMS channel. Console in dev; local aggregator in prod."""

from __future__ import annotations

from pathlib import Path

from django.conf import settings

_TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates" / "sms"


class SMSChannel:
    name = "sms"

    def send(self, *, template: str, recipient: str, payload: dict) -> str:
        text = self._render(template, payload)
        if settings.DEBUG:
            print(f"[SMS to {recipient}] {text}")
            return f"console-sms:{recipient}"
        # In production, call the local aggregator.
        # The actual HTTP call is provider-specific; for now log and return.
        import logging

        logging.getLogger(__name__).info("SMS to %s: %s", recipient, text[:60])
        return f"sms:{recipient}"

    def _render(self, template: str, payload: dict) -> str:
        tpl = _TEMPLATE_DIR / f"{template}.txt"
        text = tpl.read_text() if tpl.exists() else template
        for key, value in payload.items():
            text = text.replace(f"{{{{ {key} }}}}", str(value))
        return text.strip()
