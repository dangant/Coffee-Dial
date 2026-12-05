def _create_brew(client):
    resp = client.post("/api/v1/brews/", json={
        "brew_date": "2025-01-15",
        "roaster": "Onyx",
        "bean_name": "Test",
        "bean_amount_grams": 18.0,
        "water_amount_ml": 300.0,
        "brew_method": "Pour Over",
    })
    return resp.json()["id"]


def test_create_rating(client):
    brew_id = _create_brew(client)
    resp = client.post(f"/api/v1/brews/{brew_id}/rating/", json={
        "overall_score": 8.5,
        "bitterness": 2.0,
        "acidity": 3.0,
        "sweetness": 4.0,
    })
    assert resp.status_code == 201
    assert resp.json()["overall_score"] == 8.5


def test_taste_score_optional(client):
    # Omitting taste stores null; execution (overall) still required.
    brew_id = _create_brew(client)
    resp = client.post(f"/api/v1/brews/{brew_id}/rating/", json={"overall_score": 7.0})
    assert resp.status_code == 201
    assert resp.json()["taste_score"] is None


def test_taste_score_roundtrip(client):
    brew_id = _create_brew(client)
    resp = client.post(f"/api/v1/brews/{brew_id}/rating/", json={
        "overall_score": 7.0, "taste_score": 9.0,
    })
    assert resp.status_code == 201
    assert resp.json()["taste_score"] == 9.0


def test_duplicate_rating(client):
    brew_id = _create_brew(client)
    client.post(f"/api/v1/brews/{brew_id}/rating/", json={"overall_score": 7.0})
    resp = client.post(f"/api/v1/brews/{brew_id}/rating/", json={"overall_score": 8.0})
    assert resp.status_code == 409


def test_update_rating(client):
    brew_id = _create_brew(client)
    client.post(f"/api/v1/brews/{brew_id}/rating/", json={"overall_score": 7.0})
    resp = client.put(f"/api/v1/brews/{brew_id}/rating/", json={"overall_score": 9.0})
    assert resp.status_code == 200
    assert resp.json()["overall_score"] == 9.0


def test_delete_rating(client):
    brew_id = _create_brew(client)
    client.post(f"/api/v1/brews/{brew_id}/rating/", json={"overall_score": 7.0})
    resp = client.delete(f"/api/v1/brews/{brew_id}/rating/")
    assert resp.status_code == 204


def test_brew_cascade_deletes_rating(client):
    brew_id = _create_brew(client)
    client.post(f"/api/v1/brews/{brew_id}/rating/", json={"overall_score": 7.0})
    client.delete(f"/api/v1/brews/{brew_id}")
    resp = client.get(f"/api/v1/brews/{brew_id}/rating/")
    assert resp.status_code == 404


# --- S-E tier on a tasting, which also places the coffee on the tier board ---

def _brew_of(client, bean_name):
    resp = client.post("/api/v1/brews/", json={
        "brew_date": "2025-01-15", "roaster": "Onyx", "bean_name": bean_name,
        "bean_amount_grams": 18.0, "water_amount_ml": 300.0, "brew_method": "Pour Over",
    })
    return resp.json()["id"]


def _rate_form(client, brew_id, tier, comments=""):
    return client.post(f"/brews/{brew_id}/rating", data={
        "overall_score": "6.5", "taste_score": "6.5", "tier": tier, "comments": comments,
    }, follow_redirects=False)


def _board(client):
    board = client.get("/api/v1/tiers/board").json()
    return {row["tier"]: [e["bean_name"] for e in row["entries"]] for row in board["tiers"]}


def test_the_rating_form_offers_s_to_e(client):
    brew_id = _brew_of(client, "Aponte Village")
    html = client.get(f"/brews/{brew_id}").text
    for t in "SABCDE":
        assert f'name="tier" value="{t}"' in html
    assert 'name="tier" value="F"' not in html  # F stays a board-only placement


def test_a_tasting_tier_is_saved_and_shown(client):
    brew_id = _brew_of(client, "Aponte Village")
    assert _rate_form(client, brew_id, "A").status_code == 303
    assert client.get(f"/api/v1/brews/{brew_id}/rating/").json()["tier"] == "A"
    assert "Tier A" in client.get(f"/brews/{brew_id}").text
    assert 'tier-badge tier-A' in client.get("/brews").text
    assert 'name="tier" value="A" checked' in client.get(f"/brews/{brew_id}").text


def test_a_tasting_tier_places_the_coffee_on_the_board(client):
    brew_id = _brew_of(client, "Aponte Village")
    _rate_form(client, brew_id, "B")
    assert _board(client)["B"] == ["Aponte Village"]

    # A later tasting moves it.
    second = _brew_of(client, "Aponte Village")
    _rate_form(client, second, "S")
    board = _board(client)
    assert board["S"] == ["Aponte Village"] and board["B"] == []


def test_resaving_a_rating_does_not_undo_a_drag_on_the_board(client, db):
    from app.services import tier_service
    brew_id = _brew_of(client, "Aponte Village")
    _rate_form(client, brew_id, "B")
    tier_service.place(db, "aponte village", "D")  # dragged on the board since

    _rate_form(client, brew_id, "B", comments="fixed a typo")  # tier unchanged
    assert _board(client)["D"] == ["Aponte Village"]

    _rate_form(client, brew_id, "")  # clearing the tasting's tier
    assert client.get(f"/api/v1/brews/{brew_id}/rating/").json()["tier"] is None
    assert _board(client)["D"] == ["Aponte Village"]  # the board keeps its placement


def test_a_tasting_lands_after_coffees_already_in_that_tier(client, db):
    from app.services import tier_service
    tier_service.add_manual(db, {"bean_name": "Kenya Nyeri", "tier": "A"})
    brew_id = _brew_of(client, "Aponte Village")
    _rate_form(client, brew_id, "A")
    assert _board(client)["A"] == ["Kenya Nyeri", "Aponte Village"]


def test_the_api_takes_a_tier_and_rejects_f(client):
    brew_id = _brew_of(client, "Aponte Village")
    resp = client.post(f"/api/v1/brews/{brew_id}/rating/",
                       json={"overall_score": 7.0, "tier": "F"})
    assert resp.status_code == 422
    resp = client.post(f"/api/v1/brews/{brew_id}/rating/",
                       json={"overall_score": 7.0, "tier": "C"})
    assert resp.status_code == 201 and resp.json()["tier"] == "C"
    assert _board(client)["C"] == ["Aponte Village"]

    resp = client.put(f"/api/v1/brews/{brew_id}/rating/", json={"tier": "E"})
    assert resp.json()["tier"] == "E"
    assert _board(client)["E"] == ["Aponte Village"]


def test_a_garbled_form_tier_is_dropped_not_an_error(client):
    brew_id = _brew_of(client, "Aponte Village")
    assert _rate_form(client, brew_id, "Z").status_code == 303
    assert client.get(f"/api/v1/brews/{brew_id}/rating/").json()["tier"] is None


def test_a_tasting_tier_survives_a_backup_round_trip(client):
    import json
    brew_id = _brew_of(client, "Aponte Village")
    _rate_form(client, brew_id, "A")
    dump = client.get("/api/v1/data/export").json()
    resp = client.post("/api/v1/data/import",
                       files={"file": ("b.json", json.dumps(dump), "application/json")})
    assert resp.status_code == 200
    assert client.get(f"/api/v1/brews/{brew_id}/rating/").json()["tier"] == "A"
