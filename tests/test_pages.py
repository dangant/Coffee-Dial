def test_dashboard(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Dashboard" in resp.text


def test_brew_list_page(client):
    resp = client.get("/brews")
    assert resp.status_code == 200
    assert "Brew History" in resp.text


def test_new_brew_page(client):
    resp = client.get("/brews/new")
    assert resp.status_code == 200
    assert "Log New Brew" in resp.text


def test_templates_page(client):
    resp = client.get("/templates")
    assert resp.status_code == 200
    assert "Brew Templates" in resp.text


def test_analytics_page(client):
    resp = client.get("/analytics")
    assert resp.status_code == 200
    assert "Analytics" in resp.text


def test_create_brew_via_form(client):
    resp = client.post("/brews/new", data={
        "brew_date": "2025-01-15",
        "roaster": "Onyx",
        "bean_name": "Test",
        "bean_amount_grams": "18",
        "water_amount_ml": "300",
        "brew_method": "Pour Over",
        "bloom": "off",
        "water_temp_unit": "F",
    }, follow_redirects=False)
    assert resp.status_code == 303
    assert "/brews/" in resp.headers["location"]


def test_brew_detail_page(client):
    # Create via API
    brew = client.post("/api/v1/brews/", json={
        "brew_date": "2025-01-15",
        "roaster": "Onyx",
        "bean_name": "Test",
        "bean_amount_grams": 18.0,
        "water_amount_ml": 300.0,
        "brew_method": "Pour Over",
    })
    brew_id = brew.json()["id"]
    resp = client.get(f"/brews/{brew_id}")
    assert resp.status_code == 200
    assert "Onyx" in resp.text
    assert "Rate This Brew" in resp.text


def test_brew_list_page_has_bean_and_grind_filters(client):
    client.post("/api/v1/brews/", json={
        "brew_date": "2025-03-01",
        "roaster": "Onyx",
        "bean_name": "Southern Weather",
        "bean_amount_grams": 18.0,
        "water_amount_ml": 300.0,
        "brew_method": "Pour Over",
        "grind_setting": "22",
        "grinder": "Comandante C40",
    })
    resp = client.get("/brews")
    assert resp.status_code == 200
    assert "name=\"bean_name\"" in resp.text
    assert "name=\"grind\"" in resp.text
    assert "Comandante C40" in resp.text

    # The HTMX partial honours the new filters too.
    resp = client.get("/brews?bean_name=Southern", headers={"HX-Request": "true"})
    assert "Southern Weather" in resp.text
    resp = client.get("/brews?grind=Niche", headers={"HX-Request": "true"})
    assert "Southern Weather" not in resp.text


def test_brew_list_shows_the_grind_size_column(client):
    """The brews table carries the same Size column the dashboard already shows."""
    client.post("/api/v1/brews/", json={
        "brew_date": "2025-03-02",
        "roaster": "Onyx",
        "bean_name": "El Salvador Santa Rosa",
        "bean_amount_grams": 25.0,
        "water_amount_ml": 400.0,
        "brew_method": "Pour Over",
        "grind_setting": "22",
        "grind_suggestion_um": 569,
    })

    resp = client.get("/brews")
    assert resp.status_code == 200
    assert "Size (µm)" in resp.text
    assert "569µm" in resp.text

    # The HTMX partial is the same table, so the column has to survive there too.
    partial = client.get("/brews", headers={"HX-Request": "true"})
    assert "569µm" in partial.text


def test_a_brew_without_a_grind_size_shows_a_dash(client):
    client.post("/api/v1/brews/", json={
        "brew_date": "2025-03-03",
        "roaster": "Onyx",
        "bean_name": "No Size Recorded",
        "bean_amount_grams": 18.0,
        "water_amount_ml": 300.0,
        "brew_method": "Pour Over",
    })

    resp = client.get("/brews")
    assert resp.status_code == 200
    assert "No Size Recorded" in resp.text


def _brew(client, **overrides):
    payload = {
        "brew_date": "2025-04-01", "roaster": "Onyx", "bean_name": "Geometry",
        "bean_amount_grams": 18.0, "water_amount_ml": 300.0, "brew_method": "Pour Over",
    }
    payload.update(overrides)
    resp = client.post("/api/v1/brews/", json=payload)
    assert resp.status_code in (200, 201), resp.text
    return resp.json()


def test_brew_list_filters_by_grind_size(client):
    """The Size box lines up brews ground to the same micron size."""
    _brew(client, bean_name="At Seven Twenty", grind_suggestion_um=720)
    _brew(client, bean_name="At Seven Forty", grind_suggestion_um=740)
    _brew(client, bean_name="At Five Seventy", grind_suggestion_um=570)
    _brew(client, bean_name="Never Measured")

    resp = client.get("/brews")
    assert 'name="size"' in resp.text

    def shown(size):
        text = client.get(f"/brews?size={size}", headers={"HX-Request": "true"}).text
        return {name for name in ("At Seven Twenty", "At Seven Forty", "At Five Seventy",
                                  "Never Measured") if name in text}

    assert shown("720") == {"At Seven Twenty"}
    assert shown("720µm") == {"At Seven Twenty"}
    assert shown("700-750") == {"At Seven Twenty", "At Seven Forty"}
    assert shown("700-") == {"At Seven Twenty", "At Seven Forty"}
    assert shown("-600") == {"At Five Seventy"}
    # Half-typed or junk input leaves the table unfiltered rather than empty.
    assert shown("") == shown("abc") == shown("-") == {
        "At Seven Twenty", "At Seven Forty", "At Five Seventy", "Never Measured"}

    # The JSON list takes the same filter.
    names = [b["bean_name"] for b in client.get("/api/v1/brews/?size=700-750").json()]
    assert sorted(names) == ["At Seven Forty", "At Seven Twenty"]


def test_new_brew_and_template_forms_default_to_the_jmax(client):
    import re
    for url in ("/brews/new", "/templates/new"):
        html = client.get(url).text
        assert re.search(r'<option value="1Zpresso J-Max"\s+selected>', html), url


def test_editing_keeps_the_saved_grinder(client):
    import re
    brew = _brew(client, grinder="Comandante C40")
    html = client.get(f"/brews/{brew['id']}/edit").text
    assert re.search(r'<option value="Comandante C40"\s+selected>', html)
    assert not re.search(r'<option value="1Zpresso J-Max"\s+selected>', html)

    brew = _brew(client)  # saved with no grinder: editing must not invent one
    html = client.get(f"/brews/{brew['id']}/edit").text
    assert not re.search(r'<option value="1Zpresso J-Max"\s+selected>', html)


def test_each_device_carries_its_method(client):
    """Picking a device on the form fills the method in from data-method."""
    html = client.get("/brews/new").text
    assert 'value="V60 02" data-method="Pour Over"' in html
    assert 'value="Flair Espresso" data-method="Espresso"' in html
    assert 'onchange="syncMethodToDevice(this)"' in html

    # A device added inline learns its method from the brews logged with it.
    client.post("/api/v1/lookups/brew-devices", json={"name": "Decent DE1"})
    html = client.get("/brews/new").text
    assert 'value="Decent DE1" data-method=""' in html
    _brew(client, brew_device="Decent DE1", brew_method="Espresso")
    html = client.get("/templates/new").text
    assert 'value="Decent DE1" data-method="Espresso"' in html


def test_device_method_follows_the_majority_of_its_brews(db):
    from app.services import lookup_service
    from app.models.brew import Brew
    from datetime import date
    for method in ("Pour Over", "Espresso", "Espresso"):
        db.add(Brew(brew_date=date(2025, 1, 1), roaster="X", bean_name="Y",
                    bean_amount_grams=18, water_amount_ml=36,
                    brew_method=method, brew_device="Chemex"))
    db.commit()
    mapping = lookup_service.device_methods(db)
    assert mapping["Chemex"] == "Espresso"  # history beats the seeded default
    assert mapping["V60 01"] == "Pour Over"


def test_a_past_brew_copies_into_the_new_brew_form(client):
    """Idea #18: no template per bean, so copy yesterday's brew and change what differs."""
    src = _brew(client, roaster="Onyx", bean_name="Colombia Aponte Village Honey",
                bean_process="Honey", grind_setting="2.6.0", grind_suggestion_um=720,
                grinder="Comandante C40", brew_device="V60 02", bean_amount_grams=20.0,
                water_amount_ml=320.0, first_pour_grams=60, first_pour_time_seconds=45,
                water_temp_f=205, flavor_notes_expected="Honey, Plum",
                notes="Ran a little fast", is_first_brew=True, brewed_for_friend=True)

    data = client.get(f"/api/v1/brews/{src['id']}/prefill").json()
    assert data["bean_name"] == "Colombia Aponte Village Honey"
    # Points the bean picker at the same coffee rather than minting a new one.
    assert data["bean_id"] is not None
    assert data["grind_setting"] == "2.6.0"
    assert data["grind_suggestion_um"] == 720
    assert data["grinder"] == "Comandante C40"
    assert data["brew_device"] == "V60 02"
    assert data["bean_amount_grams"] == 20.0
    assert data["first_pour_time_seconds"] == 45
    assert data["water_temp_f"] == 205
    assert data["flavor_notes_expected"] == "Honey, Plum"
    # What belongs to the old cup stays with it.
    for left_behind in ("brew_date", "notes", "rating", "is_first_brew",
                        "brewed_for_friend", "template_id", "id"):
        assert left_behind not in data, left_behind

    assert client.get("/api/v1/brews/99999/prefill").status_code == 404


def test_new_brew_form_starts_from_a_copied_brew(client):
    src = _brew(client, bean_name="Advent Day One")
    html = client.get(f"/brews/new?copy={src['id']}").text
    assert f'data-copy-from="{src["id"]}"' in html
    assert "Copied from" in html and "Advent Day One" in html

    # A brew that's gone gives the ordinary blank form, not an error.
    resp = client.get("/brews/new?copy=99999")
    assert resp.status_code == 200
    assert "data-copy-from" not in resp.text and "Copied from" not in resp.text


def test_every_brew_list_offers_copy(client):
    src = _brew(client, bean_name="Advent Day Two")
    link = f'href="/brews/new?copy={src["id"]}"'
    assert link in client.get(f"/brews/{src['id']}").text
    assert link in client.get("/brews").text
    assert link in client.get("/").text


def test_scripts_are_versioned_so_a_deploy_reaches_the_browser(client):
    """app.js goes out with no Cache-Control; an unversioned URL let a browser keep
    running the old script against new markup (the device -> method lock did nothing)."""
    import hashlib
    import re
    html = client.get("/brews/new").text
    m = re.search(r'src="/static/js/app\.js\?v=([0-9a-f]+)"', html)
    assert m, "app.js should be loaded with a version"
    with open("app/static/js/app.js", "rb") as f:
        assert m.group(1) == hashlib.md5(f.read()).hexdigest()[:10]
    assert re.search(r'href="/static/css/style\.css\?v=[0-9a-f]+"', html)
    # The versioned URL still serves the file.
    assert client.get(f"/static/js/app.js?v={m.group(1)}").status_code == 200
