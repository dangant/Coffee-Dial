import hashlib
import os
from datetime import date
from typing import Annotated
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.brew import BrewCreate
from app.schemas.rating import RatingCreate
from app.schemas.template import TemplateCreate, TemplateUpdate
from app.services import (
    analytics_service,
    bean_service,
    brew_service,
    lookup_service,
    rating_service,
    recommendation_service,
    template_service,
)

router = APIRouter(tags=["pages"])
templates = Jinja2Templates(directory="app/templates")
# Taste attributes render as Low / Neutral / High buckets in both the rating
# form and the brew detail page.
templates.env.globals["RATING_ATTRIBUTES"] = rating_service.ATTRIBUTES
templates.env.globals["RATING_LEVELS"] = rating_service.LEVELS
templates.env.globals["RATING_TIERS"] = rating_service.TIERS
templates.env.filters["level_of"] = rating_service.level_of
templates.env.filters["level_label"] = rating_service.level_label

_STATIC_DIR = "app/static"
_asset_versions: dict[str, tuple[float, str]] = {}


def asset_url(path: str) -> str:
    """/static/<path> with a content hash on it, so a deploy reaches the browser.

    The static files go out with no Cache-Control, so a browser may keep reusing
    yesterday's app.js under the same URL — new markup calling a function the old
    script doesn't have, and failing silently. The hash changes the URL whenever
    the file does. Keyed on mtime so an edit during development is picked up too.
    """
    full = os.path.join(_STATIC_DIR, path)
    try:
        mtime = os.path.getmtime(full)
    except OSError:
        return f"/static/{path}"
    cached = _asset_versions.get(path)
    if not cached or cached[0] != mtime:
        with open(full, "rb") as f:
            cached = (mtime, hashlib.md5(f.read()).hexdigest()[:10])
        _asset_versions[path] = cached
    return f"/static/{path}?v={cached[1]}"


templates.env.globals["asset_url"] = asset_url


def _parse_time_seconds(value: str, field: str = "time") -> int | None:
    """Parse a time entry as plain seconds ('254') or m:ss ('4:14', '1:5', ':45').

    Forgiving about how it is typed — surrounding spaces, a missing minutes or
    seconds half, and a trailing 's'/'sec' are all accepted. Anything genuinely
    unparseable raises a 400 with a readable message rather than a 500.
    """
    if value is None:
        return None
    raw = value.strip().lower().removesuffix("seconds").removesuffix("secs")
    raw = raw.removesuffix("sec").removesuffix("s").strip()
    if not raw:
        return None
    try:
        if ":" in raw:
            minutes, _, seconds = raw.partition(":")
            return int(minutes or 0) * 60 + int(seconds or 0)
        return int(float(raw))
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Could not read {field} value {value!r}. Use seconds (90) or m:ss (1:30).",
        )


def _parse_int(value: str, field: str) -> int | None:
    """Parse a whole-number entry, rounding decimals ('100.5' -> 100)."""
    if value is None or not value.strip():
        return None
    try:
        return int(float(value.strip()))
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Could not read {field} value {value!r}. Enter a number.",
        )


def _parse_url(value: str) -> str | None:
    """Accept an http(s) product link, adding the scheme if it was left off.

    Anything that isn't http/https is rejected so a stored link can never be a
    `javascript:` payload when it is rendered as an anchor.
    """
    raw = (value or "").strip()
    if not raw:
        return None
    scheme = urlparse(raw).scheme.lower()
    if not scheme:
        # Bare host typed without a scheme ("onyxcoffeelab.com/products/…").
        raw = "https://" + raw
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or "." not in parsed.netloc:
        raise HTTPException(
            status_code=400,
            detail=f"Could not read product link {value!r}. Enter a full http(s) URL.",
        )
    return raw[:500]


def _get_lookups(db: Session) -> dict:
    return {
        "flavor_notes": lookup_service.list_flavor_notes(db),
        "brew_devices": lookup_service.list_brew_devices(db),
        "brew_methods": lookup_service.list_brew_methods(db),
        "grinders": lookup_service.list_grinders(db),
        "default_grinder": lookup_service.DEFAULT_GRINDER,
        # Picking a device fills in its method (see syncMethodToDevice in app.js).
        "device_methods": lookup_service.device_methods(db),
        # Feeds the bean picker on the brew and template forms.
        "beans": bean_service.list_beans(db),
    }


def _resolve_bean(db: Session, bean_id: str, roaster: str, bean_name: str) -> tuple[str, str]:
    """The picked bean's canonical spelling wins over whatever is in the text inputs.

    Posting names alone still works — that is what the API and the Onyx import do —
    so this only narrows things when the form actually sent an id.
    """
    if bean_id:
        bean = bean_service.get_bean(db, int(bean_id))
        if bean:
            return bean.roaster or roaster, bean.name
    return roaster, bean_name


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    summary = analytics_service.get_summary(db)
    recent_brews = brew_service.list_brews(db, limit=5)
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "summary": summary,
        "recent_brews": recent_brews,
    })


@router.get("/brews", response_class=HTMLResponse)
def brew_list(
    request: Request,
    roaster: str | None = None,
    brew_method: str | None = None,
    bean_name: str | None = None,
    grind: str | None = None,
    size: str | None = None,
    db: Session = Depends(get_db),
):
    brews = brew_service.list_brews(
        db, roaster=roaster, brew_method=brew_method,
        bean_name=bean_name, grind=grind, size=size,
    )
    # At most one first-brew marker per coffee — see brew_service for why.
    first_brew_ids = brew_service.effective_first_brew_ids(db)
    if request.headers.get("HX-Request"):
        return templates.TemplateResponse("partials/brew_table.html", {
            "request": request, "brews": brews, "first_brew_ids": first_brew_ids,
        })
    return templates.TemplateResponse("brew_list.html", {
        "request": request, "brews": brews, "first_brew_ids": first_brew_ids,
        "roaster": roaster or "", "brew_method": brew_method or "",
        "bean_name": bean_name or "", "grind": grind or "", "size": size or "",
    })


@router.get("/brews/new", response_class=HTMLResponse)
def new_brew_form(request: Request, copy: int | None = None, db: Session = Depends(get_db)):
    lookups = _get_lookups(db)
    ctx = {
        "request": request, "brew": None, "last_brew": None,
        # ?copy=<id> starts from a past brew; the form fills itself via loadBrewCopy.
        # An id that no longer exists just gives the blank form.
        "copy_from": brew_service.get_brew(db, copy) if copy else None,
        "today": date.today().isoformat(),
        # Only offer templates whose bean is on the shelf with grams remaining
        "templates_list": template_service.list_templates_on_shelf(db),
        "template_brew_counts": template_service.brew_counts(db),
        **lookups,
    }
    return templates.TemplateResponse("brew_form.html", ctx)


@router.post("/brews/new")
def create_brew_form(
    request: Request,
    brew_date: str = Form(...),
    bean_id: str = Form(""),
    roaster: str = Form(...),
    bean_name: str = Form(...),
    bean_origin: str = Form(""),
    bean_process: str = Form(""),
    roast_date: str = Form(""),
    roast_level: str = Form(""),
    flavor_notes_expected: list[str] = Form([]),
    bean_amount_grams: float = Form(...),
    grind_setting: str = Form(""),
    grind_suggestion_um: str = Form(""),
    grinder: str = Form(""),
    bloom_time_seconds: str = Form(""),
    bloom_water_ml: str = Form(""),
    bloom_pour_time_seconds: str = Form(""),
    first_pour_grams: str = Form(""),
    first_pour_time_seconds: str = Form(""),
    second_pour_grams: str = Form(""),
    second_pour_time_seconds: str = Form(""),
    final_pour_grams: str = Form(""),
    final_pour_time_seconds: str = Form(""),
    pour_method: str = Form(""),
    water_amount_ml: float = Form(...),
    water_temp: str = Form(""),
    water_temp_unit: str = Form("F"),
    brew_method: str = Form(...),
    brew_device: str = Form(""),
    brew_time_seconds: str = Form(""),
    water_filter_type: str = Form(""),
    altitude_ft: str = Form(""),
    notes: str = Form(""),
    brewed_for_friend: str = Form(""),
    is_first_brew: str = Form(""),
    template_id: str = Form(""),
    db: Session = Depends(get_db),
):
    # Convert temp based on chosen unit
    temp_f = None
    temp_c = None
    if water_temp:
        temp_val = float(water_temp)
        if water_temp_unit == "C":
            temp_c = temp_val
        else:
            temp_f = temp_val

    notes_str = ", ".join(flavor_notes_expected) if flavor_notes_expected else None
    roaster, bean_name = _resolve_bean(db, bean_id, roaster, bean_name)

    data = BrewCreate(
        brew_date=date.fromisoformat(brew_date),
        roaster=roaster,
        bean_name=bean_name,
        bean_origin=bean_origin or None,
        bean_process=bean_process or None,
        roast_date=date.fromisoformat(roast_date) if roast_date else None,
        roast_level=roast_level or None,
        flavor_notes_expected=notes_str,
        bean_amount_grams=bean_amount_grams,
        grind_setting=grind_setting or None,
        grind_suggestion_um=_parse_int(grind_suggestion_um, "grind size (µm)"),
        grinder=grinder or None,
        # Bloom is derived: it happened iff any bloom field was recorded
        bloom=bool(bloom_water_ml or bloom_time_seconds or bloom_pour_time_seconds),
        bloom_time_seconds=_parse_time_seconds(bloom_time_seconds, "bloom duration"),
        bloom_water_ml=float(bloom_water_ml) if bloom_water_ml else None,
        bloom_pour_time_seconds=_parse_time_seconds(bloom_pour_time_seconds, "bloom pour time"),
        first_pour_grams=_parse_int(first_pour_grams, "first pour water"),
        first_pour_time_seconds=_parse_time_seconds(first_pour_time_seconds, "first pour time"),
        second_pour_grams=_parse_int(second_pour_grams, "second pour water"),
        second_pour_time_seconds=_parse_time_seconds(second_pour_time_seconds, "second pour time"),
        final_pour_grams=_parse_int(final_pour_grams, "final pour water"),
        final_pour_time_seconds=_parse_time_seconds(final_pour_time_seconds, "final pour time"),
        pour_method=pour_method or None,
        water_amount_ml=water_amount_ml,
        water_temp_f=temp_f,
        water_temp_c=temp_c,
        brew_method=brew_method,
        brew_device=brew_device or None,
        brew_time_seconds=_parse_time_seconds(brew_time_seconds, "brew time"),
        water_filter_type=water_filter_type or None,
        altitude_ft=_parse_int(altitude_ft, "altitude"),
        notes=notes or None,
        brewed_for_friend=bool(brewed_for_friend),
        is_first_brew=bool(is_first_brew),
        template_id=int(template_id) if template_id else None,
    )
    brew = brew_service.create_brew(db, data)
    return RedirectResponse(f"/brews/{brew.id}", status_code=303)


@router.get("/brews/{brew_id}", response_class=HTMLResponse)
def brew_detail(request: Request, brew_id: int, db: Session = Depends(get_db)):
    brew = brew_service.get_brew(db, brew_id)
    if not brew:
        return templates.TemplateResponse("404.html", {"request": request}, status_code=404)
    recs = []
    if brew.rating:
        recs = recommendation_service.get_recommendations(db, brew, brew.rating)
    return templates.TemplateResponse("brew_detail.html", {
        "request": request, "brew": brew, "recommendations": recs,
        "first_brew_ids": brew_service.effective_first_brew_ids(db),
        "dial_template": template_service.template_for_brew(db, brew),
    })


@router.get("/brews/{brew_id}/edit", response_class=HTMLResponse)
def edit_brew_form(request: Request, brew_id: int, db: Session = Depends(get_db)):
    brew = brew_service.get_brew(db, brew_id)
    if not brew:
        return templates.TemplateResponse("404.html", {"request": request}, status_code=404)
    lookups = _get_lookups(db)
    return templates.TemplateResponse("brew_form.html", {
        "request": request, "brew": brew, "templates_list": None, "last_brew": None, **lookups,
    })


@router.post("/brews/{brew_id}/edit")
def update_brew_form(
    request: Request,
    brew_id: int,
    brew_date: str = Form(...),
    bean_id: str = Form(""),
    roaster: str = Form(...),
    bean_name: str = Form(...),
    bean_origin: str = Form(""),
    bean_process: str = Form(""),
    roast_date: str = Form(""),
    roast_level: str = Form(""),
    flavor_notes_expected: list[str] = Form([]),
    bean_amount_grams: float = Form(...),
    grind_setting: str = Form(""),
    grind_suggestion_um: str = Form(""),
    grinder: str = Form(""),
    bloom_time_seconds: str = Form(""),
    bloom_water_ml: str = Form(""),
    bloom_pour_time_seconds: str = Form(""),
    first_pour_grams: str = Form(""),
    first_pour_time_seconds: str = Form(""),
    second_pour_grams: str = Form(""),
    second_pour_time_seconds: str = Form(""),
    final_pour_grams: str = Form(""),
    final_pour_time_seconds: str = Form(""),
    pour_method: str = Form(""),
    water_amount_ml: float = Form(...),
    water_temp: str = Form(""),
    water_temp_unit: str = Form("F"),
    brew_method: str = Form(...),
    brew_device: str = Form(""),
    brew_time_seconds: str = Form(""),
    water_filter_type: str = Form(""),
    altitude_ft: str = Form(""),
    notes: str = Form(""),
    brewed_for_friend: str = Form(""),
    is_first_brew: str = Form(""),
    template_id: str = Form(""),
    db: Session = Depends(get_db),
):
    temp_f = None
    temp_c = None
    if water_temp:
        temp_val = float(water_temp)
        if water_temp_unit == "C":
            temp_c = temp_val
        else:
            temp_f = temp_val

    notes_str = ", ".join(flavor_notes_expected) if flavor_notes_expected else None
    roaster, bean_name = _resolve_bean(db, bean_id, roaster, bean_name)

    data = BrewCreate(
        brew_date=date.fromisoformat(brew_date),
        roaster=roaster,
        bean_name=bean_name,
        bean_origin=bean_origin or None,
        bean_process=bean_process or None,
        roast_date=date.fromisoformat(roast_date) if roast_date else None,
        roast_level=roast_level or None,
        flavor_notes_expected=notes_str,
        bean_amount_grams=bean_amount_grams,
        grind_setting=grind_setting or None,
        grind_suggestion_um=_parse_int(grind_suggestion_um, "grind size (µm)"),
        grinder=grinder or None,
        # Bloom is derived: it happened iff any bloom field was recorded
        bloom=bool(bloom_water_ml or bloom_time_seconds or bloom_pour_time_seconds),
        bloom_time_seconds=_parse_time_seconds(bloom_time_seconds, "bloom duration"),
        bloom_water_ml=float(bloom_water_ml) if bloom_water_ml else None,
        bloom_pour_time_seconds=_parse_time_seconds(bloom_pour_time_seconds, "bloom pour time"),
        first_pour_grams=_parse_int(first_pour_grams, "first pour water"),
        first_pour_time_seconds=_parse_time_seconds(first_pour_time_seconds, "first pour time"),
        second_pour_grams=_parse_int(second_pour_grams, "second pour water"),
        second_pour_time_seconds=_parse_time_seconds(second_pour_time_seconds, "second pour time"),
        final_pour_grams=_parse_int(final_pour_grams, "final pour water"),
        final_pour_time_seconds=_parse_time_seconds(final_pour_time_seconds, "final pour time"),
        pour_method=pour_method or None,
        water_amount_ml=water_amount_ml,
        water_temp_f=temp_f,
        water_temp_c=temp_c,
        brew_method=brew_method,
        brew_device=brew_device or None,
        brew_time_seconds=_parse_time_seconds(brew_time_seconds, "brew time"),
        water_filter_type=water_filter_type or None,
        altitude_ft=_parse_int(altitude_ft, "altitude"),
        notes=notes or None,
        brewed_for_friend=bool(brewed_for_friend),
        is_first_brew=bool(is_first_brew),
        template_id=int(template_id) if template_id else None,
    )
    brew_service.update_brew(db, brew_id, data)
    return RedirectResponse(f"/brews/{brew_id}", status_code=303)


@router.post("/brews/{brew_id}/rating")
def submit_rating(
    request: Request,
    brew_id: int,
    overall_score: float = Form(...),
    taste_score: float = Form(5.0),
    bitterness: str = Form(""),
    acidity: str = Form(""),
    sweetness: str = Form(""),
    body: str = Form(""),
    aroma: str = Form(""),
    aftertaste: str = Form(""),
    flavor_notes_confirmed: list[str] = Form([]),
    flavor_notes_experienced: str = Form(""),
    comments: str = Form(""),
    tier: str = Form(""),
    db: Session = Depends(get_db),
):
    # Calculate flavor accuracy from confirmed checkboxes
    brew = brew_service.get_brew(db, brew_id)
    flavor_accuracy = None
    confirmed_str = ", ".join(flavor_notes_confirmed) if flavor_notes_confirmed else None
    if brew and brew.flavor_notes_expected:
        expected = [n.strip() for n in brew.flavor_notes_expected.split(",") if n.strip()]
        if expected:
            confirmed_count = len(flavor_notes_confirmed)
            flavor_accuracy = round(confirmed_count / len(expected) * 100, 1)

    data = RatingCreate(
        overall_score=overall_score,
        taste_score=taste_score,
        bitterness=float(bitterness) if bitterness else None,
        acidity=float(acidity) if acidity else None,
        sweetness=float(sweetness) if sweetness else None,
        body=float(body) if body else None,
        aroma=float(aroma) if aroma else None,
        aftertaste=float(aftertaste) if aftertaste else None,
        flavor_notes_experienced=confirmed_str or flavor_notes_experienced or None,
        flavor_notes_accuracy=flavor_accuracy,
        comments=comments or None,
        tier=tier if tier in rating_service.TIERS else None,
    )
    existing = rating_service.get_rating(db, brew_id)
    if existing:
        rating_service.update_rating(db, brew_id, data)
    else:
        rating_service.create_rating(db, brew_id, data)
    return RedirectResponse(f"/brews/{brew_id}", status_code=303)


@router.get("/brews/{brew_id}/delete")
def delete_brew_page(brew_id: int, db: Session = Depends(get_db)):
    brew_service.delete_brew(db, brew_id)
    return RedirectResponse("/brews", status_code=303)


# Template pages
@router.get("/templates", response_class=HTMLResponse)
def template_list(request: Request, db: Session = Depends(get_db)):
    tpl_list = template_service.list_templates(db)
    return templates.TemplateResponse("template_list.html", {
        "request": request, "templates_list": tpl_list,
    })


@router.get("/templates/import", response_class=HTMLResponse)
def onyx_import_page(request: Request):
    return templates.TemplateResponse("onyx_import.html", {"request": request})


@router.get("/templates/new", response_class=HTMLResponse)
def new_template_form(request: Request, db: Session = Depends(get_db)):
    lookups = _get_lookups(db)
    return templates.TemplateResponse("template_form.html", {
        "request": request, "template": None, **lookups,
    })


@router.post("/templates/new")
def create_template_form(
    request: Request,
    name: str = Form(...),
    bean_id: str = Form(""),
    roaster: str = Form(""),
    bean_name: str = Form(""),
    bean_origin: str = Form(""),
    bean_process: str = Form(""),
    bean_variety: str = Form(""),
    drying_method: str = Form(""),
    harvest_season: str = Form(""),
    production_roaster: str = Form(""),
    preferred_extraction: str = Form(""),
    caffeine_mg: str = Form(""),
    coffee_summary: str = Form(""),
    roast_date: str = Form(""),
    roast_level: str = Form(""),
    flavor_notes_expected: list[str] = Form([]),
    product_url: str = Form(""),
    bean_amount_grams: str = Form(""),
    grind_setting: str = Form(""),
    grinder: str = Form(""),
    bloom_time_seconds: str = Form(""),
    bloom_water_ml: str = Form(""),
    bloom_pour_time_seconds: str = Form(""),
    first_pour_grams: str = Form(""),
    first_pour_time_seconds: str = Form(""),
    second_pour_grams: str = Form(""),
    second_pour_time_seconds: str = Form(""),
    final_pour_grams: str = Form(""),
    final_pour_time_seconds: str = Form(""),
    pour_method: str = Form(""),
    grind_suggestion_um: str = Form(""),
    water_amount_ml: str = Form(""),
    water_temp: str = Form(""),
    water_temp_unit: str = Form("F"),
    brew_method: str = Form(""),
    brew_device: str = Form(""),
    brew_time_seconds: str = Form(""),
    water_filter_type: str = Form(""),
    altitude_ft: str = Form(""),
    notes: str = Form(""),
    db: Session = Depends(get_db),
):
    temp_f = None
    temp_c = None
    if water_temp:
        temp_val = float(water_temp)
        if water_temp_unit == "C":
            temp_c = temp_val
        else:
            temp_f = temp_val

    notes_str = ", ".join(flavor_notes_expected) if flavor_notes_expected else None
    roaster, bean_name = _resolve_bean(db, bean_id, roaster, bean_name)

    data = TemplateCreate(
        name=name,
        roaster=roaster or None,
        bean_name=bean_name or None,
        bean_origin=bean_origin or None,
        bean_process=bean_process or None,
        bean_variety=bean_variety or None,
        drying_method=drying_method or None,
        harvest_season=harvest_season or None,
        production_roaster=production_roaster or None,
        preferred_extraction=preferred_extraction or None,
        caffeine_mg=caffeine_mg or None,
        coffee_summary=coffee_summary or None,
        roast_date=date.fromisoformat(roast_date) if roast_date else None,
        roast_level=roast_level or None,
        flavor_notes_expected=notes_str,
        product_url=_parse_url(product_url),
        bean_amount_grams=float(bean_amount_grams) if bean_amount_grams else None,
        grind_setting=grind_setting or None,
        grinder=grinder or None,
        # Bloom is derived: set iff any bloom field was recorded
        bloom=bool(bloom_water_ml or bloom_time_seconds or bloom_pour_time_seconds) or None,
        bloom_time_seconds=_parse_time_seconds(bloom_time_seconds, "bloom duration"),
        bloom_water_ml=float(bloom_water_ml) if bloom_water_ml else None,
        bloom_pour_time_seconds=_parse_time_seconds(bloom_pour_time_seconds, "bloom pour time"),
        first_pour_grams=_parse_int(first_pour_grams, "first pour water"),
        first_pour_time_seconds=_parse_time_seconds(first_pour_time_seconds, "first pour time"),
        second_pour_grams=_parse_int(second_pour_grams, "second pour water"),
        second_pour_time_seconds=_parse_time_seconds(second_pour_time_seconds, "second pour time"),
        final_pour_grams=_parse_int(final_pour_grams, "final pour water"),
        final_pour_time_seconds=_parse_time_seconds(final_pour_time_seconds, "final pour time"),
        pour_method=pour_method or None,
        grind_suggestion_um=_parse_int(grind_suggestion_um, "grind suggestion (µm)"),
        water_amount_ml=float(water_amount_ml) if water_amount_ml else None,
        water_temp_f=temp_f,
        water_temp_c=temp_c,
        brew_method=brew_method or None,
        brew_device=brew_device or None,
        brew_time_seconds=_parse_time_seconds(brew_time_seconds, "brew time"),
        water_filter_type=water_filter_type or None,
        altitude_ft=_parse_int(altitude_ft, "altitude"),
        notes=notes or None,
    )
    template_service.create_template(db, data)
    return RedirectResponse("/templates", status_code=303)


@router.get("/templates/{template_id}/edit", response_class=HTMLResponse)
def edit_template_form(request: Request, template_id: int, db: Session = Depends(get_db)):
    tpl = template_service.get_template(db, template_id)
    if not tpl:
        return templates.TemplateResponse("404.html", {"request": request}, status_code=404)
    lookups = _get_lookups(db)
    return templates.TemplateResponse("template_form.html", {
        "request": request, "template": tpl, **lookups,
    })


@router.post("/templates/{template_id}/edit")
def update_template_form(
    request: Request,
    template_id: int,
    name: str = Form(...),
    bean_id: str = Form(""),
    roaster: str = Form(""),
    bean_name: str = Form(""),
    bean_origin: str = Form(""),
    bean_process: str = Form(""),
    bean_variety: str = Form(""),
    drying_method: str = Form(""),
    harvest_season: str = Form(""),
    production_roaster: str = Form(""),
    preferred_extraction: str = Form(""),
    caffeine_mg: str = Form(""),
    coffee_summary: str = Form(""),
    roast_date: str = Form(""),
    roast_level: str = Form(""),
    flavor_notes_expected: list[str] = Form([]),
    product_url: str = Form(""),
    bean_amount_grams: str = Form(""),
    grind_setting: str = Form(""),
    grinder: str = Form(""),
    bloom_time_seconds: str = Form(""),
    bloom_water_ml: str = Form(""),
    bloom_pour_time_seconds: str = Form(""),
    first_pour_grams: str = Form(""),
    first_pour_time_seconds: str = Form(""),
    second_pour_grams: str = Form(""),
    second_pour_time_seconds: str = Form(""),
    final_pour_grams: str = Form(""),
    final_pour_time_seconds: str = Form(""),
    pour_method: str = Form(""),
    grind_suggestion_um: str = Form(""),
    water_amount_ml: str = Form(""),
    water_temp: str = Form(""),
    water_temp_unit: str = Form("F"),
    brew_method: str = Form(""),
    brew_device: str = Form(""),
    brew_time_seconds: str = Form(""),
    water_filter_type: str = Form(""),
    altitude_ft: str = Form(""),
    notes: str = Form(""),
    db: Session = Depends(get_db),
):
    temp_f = None
    temp_c = None
    if water_temp:
        temp_val = float(water_temp)
        if water_temp_unit == "C":
            temp_c = temp_val
        else:
            temp_f = temp_val

    notes_str = ", ".join(flavor_notes_expected) if flavor_notes_expected else None
    roaster, bean_name = _resolve_bean(db, bean_id, roaster, bean_name)

    data = TemplateUpdate(
        name=name,
        roaster=roaster or None,
        bean_name=bean_name or None,
        bean_origin=bean_origin or None,
        bean_process=bean_process or None,
        bean_variety=bean_variety or None,
        drying_method=drying_method or None,
        harvest_season=harvest_season or None,
        production_roaster=production_roaster or None,
        preferred_extraction=preferred_extraction or None,
        caffeine_mg=caffeine_mg or None,
        coffee_summary=coffee_summary or None,
        roast_date=date.fromisoformat(roast_date) if roast_date else None,
        roast_level=roast_level or None,
        flavor_notes_expected=notes_str,
        product_url=_parse_url(product_url),
        bean_amount_grams=float(bean_amount_grams) if bean_amount_grams else None,
        grind_setting=grind_setting or None,
        grinder=grinder or None,
        # Bloom is derived: set iff any bloom field was recorded
        bloom=bool(bloom_water_ml or bloom_time_seconds or bloom_pour_time_seconds) or None,
        bloom_time_seconds=_parse_time_seconds(bloom_time_seconds, "bloom duration"),
        bloom_water_ml=float(bloom_water_ml) if bloom_water_ml else None,
        bloom_pour_time_seconds=_parse_time_seconds(bloom_pour_time_seconds, "bloom pour time"),
        first_pour_grams=_parse_int(first_pour_grams, "first pour water"),
        first_pour_time_seconds=_parse_time_seconds(first_pour_time_seconds, "first pour time"),
        second_pour_grams=_parse_int(second_pour_grams, "second pour water"),
        second_pour_time_seconds=_parse_time_seconds(second_pour_time_seconds, "second pour time"),
        final_pour_grams=_parse_int(final_pour_grams, "final pour water"),
        final_pour_time_seconds=_parse_time_seconds(final_pour_time_seconds, "final pour time"),
        pour_method=pour_method or None,
        grind_suggestion_um=_parse_int(grind_suggestion_um, "grind suggestion (µm)"),
        water_amount_ml=float(water_amount_ml) if water_amount_ml else None,
        water_temp_f=temp_f,
        water_temp_c=temp_c,
        brew_method=brew_method or None,
        brew_device=brew_device or None,
        brew_time_seconds=_parse_time_seconds(brew_time_seconds, "brew time"),
        water_filter_type=water_filter_type or None,
        altitude_ft=_parse_int(altitude_ft, "altitude"),
        notes=notes or None,
    )
    template_service.update_template(db, template_id, data)
    return RedirectResponse("/templates", status_code=303)


@router.get("/templates/{template_id}/delete")
def delete_template_page(template_id: int, db: Session = Depends(get_db)):
    template_service.delete_template(db, template_id)
    return RedirectResponse("/templates", status_code=303)


@router.post("/brews/{brew_id}/dial-template")
def dial_template(brew_id: int, db: Session = Depends(get_db)):
    template_service.update_template_from_brew(db, brew_id)
    return RedirectResponse(f"/brews/{brew_id}", status_code=303)


@router.post("/brews/{brew_id}/save-template")
def save_brew_as_template(
    brew_id: int,
    name: str = Form(...),
    db: Session = Depends(get_db),
):
    template_service.create_template_from_brew(db, brew_id, name)
    return RedirectResponse(f"/brews/{brew_id}", status_code=303)


# Analytics page
@router.get("/analytics", response_class=HTMLResponse)
def analytics_page(request: Request, db: Session = Depends(get_db)):
    summary = analytics_service.get_summary(db)
    return templates.TemplateResponse("analytics.html", {
        "request": request, "summary": summary,
    })


# Grind Lab page
@router.get("/grind-lab", response_class=HTMLResponse)
def grind_lab_page(request: Request):
    return templates.TemplateResponse("grind_lab.html", {"request": request})


# On the Shelf page
@router.get("/tiers", response_class=HTMLResponse)
def tiers_page(request: Request):
    return templates.TemplateResponse("tiers.html", {"request": request})


@router.get("/shelf", response_class=HTMLResponse)
def shelf_page(request: Request):
    return templates.TemplateResponse("shelf.html", {"request": request})


@router.get("/ideas", response_class=HTMLResponse)
def ideas_page(request: Request):
    return templates.TemplateResponse("ideas.html", {"request": request})


# Data Management page
@router.get("/data", response_class=HTMLResponse)
def data_page(request: Request):
    return templates.TemplateResponse("data.html", {"request": request})
