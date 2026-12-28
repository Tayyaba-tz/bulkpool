"""Calls to the map providers. Both return plain dicts or None.

Geoapify is the main provider when GEOAPIFY_API_KEY is set. Nominatim
(OpenStreetMap) is the free fallback. Any failure raises ProviderError, so the
caller can try the next provider. Errors never include the API key.
"""
from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request

NOMINATIM_GAP_SECONDS = 1.1  # Nominatim's usage policy: at most one request per second
_last_nominatim_call = 0.0


class ProviderError(Exception):
    pass


def provider_order() -> list[str]:
    order = []
    if os.getenv("GEOAPIFY_API_KEY", "").strip():
        order.append("geoapify")
    if os.getenv("MAP_USE_NOMINATIM", "1") != "0":
        order.append("nominatim")
    return order


def _get_json(url: str, provider: str):
    headers = {"User-Agent": os.getenv("MAP_USER_AGENT", "BulkPool/0.2")}
    if provider == "nominatim":
        global _last_nominatim_call
        wait = NOMINATIM_GAP_SECONDS - (time.monotonic() - _last_nominatim_call)
        if wait > 0:
            time.sleep(wait)
        _last_nominatim_call = time.monotonic()
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise ProviderError(f"{provider} request failed") from exc


def geocode(provider: str, text: str) -> dict | None:
    """Address text to coordinates."""
    if provider == "geoapify":
        key = os.getenv("GEOAPIFY_API_KEY", "").strip()
        url = ("https://api.geoapify.com/v1/geocode/search?"
               + urllib.parse.urlencode({"text": text, "limit": 1, "format": "json", "apiKey": key}))
        data = _get_json(url, provider)
        results = data.get("results") or []
        if not results:
            return None
        first = results[0]
        return {"lat": float(first["lat"]), "lng": float(first["lon"]), "label": first.get("formatted", text)}
    if provider == "nominatim":
        url = ("https://nominatim.openstreetmap.org/search?"
               + urllib.parse.urlencode({"format": "jsonv2", "limit": 1, "q": text}))
        data = _get_json(url, provider)
        if not data:
            return None
        first = data[0]
        return {"lat": float(first["lat"]), "lng": float(first["lon"]), "label": first.get("display_name", text)}
    raise ProviderError(f"unknown provider {provider}")


def reverse(provider: str, lat: float, lng: float) -> dict | None:
    """Coordinates to an address label."""
    if provider == "geoapify":
        key = os.getenv("GEOAPIFY_API_KEY", "").strip()
        url = ("https://api.geoapify.com/v1/geocode/reverse?"
               + urllib.parse.urlencode({"lat": lat, "lon": lng, "format": "json", "apiKey": key}))
        data = _get_json(url, provider)
        results = data.get("results") or []
        if not results:
            return None
        return {"lat": lat, "lng": lng, "label": results[0].get("formatted", "")}
    if provider == "nominatim":
        url = ("https://nominatim.openstreetmap.org/reverse?"
               + urllib.parse.urlencode({"format": "jsonv2", "lat": lat, "lon": lng}))
        data = _get_json(url, provider)
        if not data or "error" in data:
            return None
        return {"lat": lat, "lng": lng, "label": data.get("display_name", "")}
    raise ProviderError(f"unknown provider {provider}")
