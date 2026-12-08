"""Response envelope helpers. Success only — errors go through exceptions."""

from rest_framework.response import Response


def success(data, *, meta: dict | None = None, status: int = 200) -> Response:
    body = {"data": data}
    if meta is not None:
        body["meta"] = meta
    return Response(body, status=status)
