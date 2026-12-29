"""Matching system tests: scoring rules, similar requests, merge suggestions and alerts."""
from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from app.matching.scoring import MatchInput, distance_km, score_pair

JOB_TOKEN = "j" * 40


def _create_pool(client: TestClient, headers: dict, payload: dict) -> dict:
    res = client.post("/pools", headers=headers, json=payload)
    assert res.status_code == 200, res.text
    return res.json()


def test_identical_requests_score_100():
    request = MatchInput(text="Mechanical keyboard", category="Electronics", city="Karachi",
                         lat=24.92, lng=67.09, deadline=date(2099, 1, 1))
    assert score_pair(request, request) == (
        100, {"text": 100, "category": 100, "location": 100, "deadline": 100})


def test_unrelated_requests_score_low():
    a = MatchInput(text="Mechanical keyboard", category="Electronics", city="Karachi",
                   lat=24.92, lng=67.09, deadline=date(2099, 1, 1))
    b = MatchInput(text="Office paper", category="Office", city="Lahore",
                   lat=31.52, lng=74.35, deadline=date(2099, 1, 1))
    score, _ = score_pair(a, b)
    assert score < 35


def test_missing_fields_do_not_lower_the_score():
    score, breakdown = score_pair(MatchInput(text="Mechanical keyboard"),
                                  MatchInput(text="mechanical keyboards"))
    assert breakdown == {"text": score}  # only the text rule was checked
    assert score >= 70


def test_distance_karachi_to_lahore_is_about_1000_km():
    assert 900 < distance_km(24.92, 67.09, 31.52, 74.35) < 1100


def test_similar_requests_are_scored_and_can_exclude_own_pool(client, auth_headers, pool_payload):
    headers, _ = auth_headers("Ali", "ali@example.com")
    pool = _create_pool(client, headers, pool_payload)
    params = {"text": "wireless mechanical keyboards", "category": "Electronics", "city": "Karachi",
              "lat": 24.9215, "lng": 67.0932, "deadline": "2099-12-31"}
    items = client.get("/matching/similar", headers=headers, params=params).json()["items"]
    assert items and items[0]["poolId"] == pool["id"]
    assert items[0]["score"] >= 70
    assert items[0]["mine"] is True
    assert set(items[0]["approxLocation"]) == {"lat", "lng"}  # approximate, never exact

    excluded = client.get("/matching/similar", headers=headers,
                          params={"text": "wireless mechanical keyboards",
                                  "exclude_pool_id": pool["id"]}).json()["items"]
    assert excluded == []


def test_similar_requests_need_login(client):
    assert client.get("/matching/similar", params={"text": "keyboard"}).status_code == 401


def test_merge_suggestions_are_for_the_owner_only(client, auth_headers, pool_payload):
    owner, _ = auth_headers("Hamza", "hamza@example.com")
    other, _ = auth_headers("Sara", "sara@example.com")
    first = _create_pool(client, owner, pool_payload)
    second = _create_pool(client, other, pool_payload)

    res = client.get(f"/matching/duplicates/{first['id']}", headers=owner)
    assert res.status_code == 200
    assert [item["poolId"] for item in res.json()["items"]] == [second["id"]]
    assert client.get(f"/matching/duplicates/{first['id']}", headers=other).status_code == 403


def test_saved_search_is_notified_once_about_a_new_matching_pool(
        client, auth_headers, pool_payload, monkeypatch):
    monkeypatch.setenv("MATCHING_JOB_TOKEN", JOB_TOKEN)
    seeker, _ = auth_headers("Sara", "sara@example.com")
    organizer, _ = auth_headers("Hamza", "hamza@example.com")
    search = client.post("/saved-searches", headers=seeker, json={
        "name": "Keyboards", "keywords": "mechanical keyboards", "category": "Electronics",
        "city": "Karachi", "minScore": 50})
    assert search.status_code == 200, search.text
    pool = _create_pool(client, organizer, pool_payload)

    first = client.post("/matching/run-alerts", headers={"X-Job-Token": JOB_TOKEN})
    assert first.status_code == 200 and first.json()["notifications"] == 1
    second = client.post("/matching/run-alerts", headers={"X-Job-Token": JOB_TOKEN})
    assert second.json()["notifications"] == 0

    inbox = client.get("/matching/notifications", headers=seeker).json()
    assert inbox["unread"] == 1 and inbox["items"][0]["poolId"] == pool["id"]
    assert client.get("/matching/notifications", headers=organizer).json()["items"] == []

    client.post("/matching/notifications/read", headers=seeker)
    assert client.get("/matching/notifications", headers=seeker).json()["unread"] == 0


def test_run_alerts_needs_the_job_token(client, monkeypatch):
    monkeypatch.delenv("MATCHING_JOB_TOKEN", raising=False)
    assert client.post("/matching/run-alerts", headers={"X-Job-Token": JOB_TOKEN}).status_code == 503
    monkeypatch.setenv("MATCHING_JOB_TOKEN", JOB_TOKEN)
    assert client.post("/matching/run-alerts", headers={"X-Job-Token": "wrong"}).status_code == 403


def test_saved_search_needs_something_to_match(client, auth_headers):
    headers, _ = auth_headers("Sara", "sara2@example.com")
    assert client.post("/saved-searches", headers=headers, json={"name": "Empty"}).status_code == 422
    assert client.post("/saved-searches", headers=headers,
                       json={"name": "Lat only", "lat": 24.9}).status_code == 422
    created = client.post("/saved-searches", headers=headers,
                          json={"name": "Paper", "keywords": "a4 paper"}).json()
    assert client.delete(f"/saved-searches/{created['id']}", headers=headers).status_code == 200
    assert client.get("/saved-searches", headers=headers).json()["items"] == []
