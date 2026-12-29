"""Part 5 tests: map area search, nearby search, demand areas, cached geocoding,
daily limit, provider fallback, favourite areas and privacy of exact locations."""
from __future__ import annotations

from app.map import providers, service
from app.map.providers import ProviderError

ADMIN = "a" * 40


def _pool(client, headers, payload, **changes):
    res = client.post("/pools", headers=headers, json={**payload, **changes})
    assert res.status_code == 200, res.text
    return res.json()


def test_visible_area_shows_only_pools_inside_and_rounds_locations(client, auth_headers, pool_payload):
    owner, _ = auth_headers("Hamza", "hamza@example.com")
    karachi = _pool(client, owner, pool_payload, lat=24.92156, lng=67.09321, city="Karachi")
    _pool(client, owner, pool_payload, name="Lahore pool", lat=31.5204, lng=74.3587, city="Lahore")

    items = client.get("/map/pools/view", params={
        "west": 66.9, "south": 24.8, "east": 67.2, "north": 25.0}).json()["items"]
    assert [item["poolId"] for item in items] == [karachi["id"]]
    assert items[0]["approxLocation"] == {"lat": 24.92, "lng": 67.09}  # rounded, never exact


def test_visible_area_rejects_a_huge_viewport(client):
    res = client.get("/map/pools/view", params={"west": 0, "south": 0, "east": 50, "north": 10})
    assert res.status_code == 422


def test_nearby_pools_are_sorted_by_distance(client, auth_headers, pool_payload):
    owner, _ = auth_headers("Hamza", "hamza@example.com")
    near = _pool(client, owner, pool_payload, lat=24.9215, lng=67.0932)
    _pool(client, owner, pool_payload, name="Far pool", lat=24.8, lng=67.5)
    items = client.get("/map/pools/nearby", params={"lat": 24.9, "lng": 67.1, "radiusKm": 10}).json()["items"]
    assert [item["poolId"] for item in items] == [near["id"]]
    assert "distanceKm" in items[0]


def test_demand_areas_group_nearby_pools(client, auth_headers, pool_payload):
    owner, _ = auth_headers("Hamza", "hamza@example.com")
    _pool(client, owner, pool_payload, lat=24.9211, lng=67.0931)
    _pool(client, owner, pool_payload, name="Second", lat=24.9222, lng=67.0938)
    areas = client.get("/map/demand").json()["items"]
    assert len(areas) == 1 and areas[0]["pools"] == 2


def test_geocode_falls_back_to_the_second_provider_and_caches(client, auth_headers, monkeypatch):
    headers, _ = auth_headers("Sara", "sara@example.com")
    monkeypatch.setenv("MAP_ADMIN_TOKEN", ADMIN)
    monkeypatch.setattr(providers, "provider_order", lambda: ["geoapify", "nominatim"])

    def fake_geocode(name, text):
        if name == "geoapify":
            raise ProviderError("down")
        return {"lat": 31.52, "lng": 74.35, "label": "Gulberg, Lahore"}

    monkeypatch.setattr(providers, "geocode", fake_geocode)
    first = client.get("/map/geocode", headers=headers, params={"q": "Gulberg Lahore"}).json()
    assert first["result"]["lat"] == 31.52 and first["cached"] is False

    usage = client.get("/map/usage/today", headers={"X-Admin-Token": ADMIN}).json()
    assert usage["byProvider"] == {"geoapify": 1, "nominatim": 1}

    second = client.get("/map/geocode", headers=headers, params={"q": "gulberg  lahore"}).json()
    assert second["cached"] is True
    assert client.get("/map/usage/today", headers={"X-Admin-Token": ADMIN}).json()["total"] == 2


def test_daily_limit_stops_more_provider_calls(client, auth_headers, monkeypatch):
    headers, _ = auth_headers("Sara", "sara@example.com")
    monkeypatch.setenv("MAP_DAILY_LIMIT", "1")
    monkeypatch.setattr(providers, "provider_order", lambda: ["nominatim"])
    monkeypatch.setattr(providers, "geocode", lambda name, text: {"lat": 1.0, "lng": 2.0, "label": text})
    assert client.get("/map/geocode", headers=headers, params={"q": "Lahore one"}).status_code == 200
    assert client.get("/map/geocode", headers=headers, params={"q": "Lahore two"}).status_code == 429


def test_map_service_down_returns_503(client, auth_headers, monkeypatch):
    headers, _ = auth_headers("Sara", "sara@example.com")
    monkeypatch.setattr(providers, "provider_order", lambda: ["nominatim"])

    def broken(name, text):
        raise ProviderError("down")

    monkeypatch.setattr(providers, "geocode", broken)
    assert client.get("/map/geocode", headers=headers, params={"q": "Nowhere town"}).status_code == 503


def test_exact_location_only_for_owner_and_members(client, auth_headers, pool_payload):
    owner, _ = auth_headers("Hamza", "hamza@example.com")
    stranger, _ = auth_headers("Ali", "ali@example.com")
    pool = _pool(client, owner, pool_payload, lat=24.92156, lng=67.09321)
    assert client.get(f"/map/pools/{pool['id']}/exact", headers=stranger).status_code == 403
    exact = client.get(f"/map/pools/{pool['id']}/exact", headers=owner).json()
    assert exact["lat"] == 24.92156 and exact["lng"] == 67.09321


def test_favourite_area_reports_new_pools_once(client, auth_headers, pool_payload):
    user, _ = auth_headers("Sara", "sara@example.com")
    owner, _ = auth_headers("Hamza", "hamza@example.com")
    area = client.post("/me/areas", headers=user, json={
        "name": "Karachi", "west": 66.9, "south": 24.8, "east": 67.2, "north": 25.0}).json()
    _pool(client, owner, pool_payload, lat=24.92, lng=67.09)
    assert len(client.get(f"/me/areas/{area['id']}/new-pools", headers=user).json()["items"]) == 1
    assert client.get(f"/me/areas/{area['id']}/new-pools", headers=user).json()["items"] == []


def test_area_validation_and_limits(client, auth_headers):
    user, _ = auth_headers("Sara", "sara@example.com")
    assert client.post("/me/areas", headers=user, json={
        "name": "Backwards", "west": 67.2, "south": 24.8, "east": 66.9, "north": 25.0}).status_code == 422
    assert client.post("/me/areas", headers=user, json={
        "name": "Huge", "west": 0, "south": 0, "east": 50, "north": 10}).status_code == 422


def test_usage_report_needs_admin_token(client, monkeypatch):
    monkeypatch.setenv("MAP_ADMIN_TOKEN", ADMIN)
    assert client.get("/map/usage/today", headers={"X-Admin-Token": "wrong"}).status_code == 403
