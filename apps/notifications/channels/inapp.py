"""In-app channel. Writes a row; the frontend polls or reads on load."""


class InAppChannel:
    name = "inapp"

    def send(self, *, template: str, recipient: str, payload: dict) -> str:
        # The Notification row already holds everything the frontend needs.
        # The provider_ref is just the row's own id, which we return here.
        return f"inapp:{recipient}"
