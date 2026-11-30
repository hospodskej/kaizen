"""Nutrition pages: day view, foods, meal entries, targets."""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.core import clock
from app.core.errors import DomainError, NotFound
from app.db import get_session
from app.modules.health.models import Activity, Aim, MealType, Sex
from app.modules.health.schemas import (
    FoodIn,
    MealEntryIn,
    MealEntryUpdate,
    ProfileIn,
    PsmfPlanIn,
    TargetsIn,
)
from app.modules.health.services import nutrition as svc
from app.modules.health.services import profile as profile_svc
from app.security.deps import current_user_id, safe_next
from app.web.forms import (
    default_time_for,
    form_values,
    local_datetime,
    local_input_value,
    parse,
    parse_date,
)
from app.web.responses import redirect, render

router = APIRouter(prefix="/nutrition")

DB = Annotated[Session, Depends(get_session)]
UID = Annotated[int, Depends(current_user_id)]


def _ctx(**kw: object) -> dict[str, object]:
    return {"active_nav": "fuel", **kw}


# --------------------------------------------------------------------------- day view


@router.get("")
def day_view(request: Request, db: DB, uid: UID, day: str | None = None) -> Response:
    d = parse_date(day, clock.today()) or clock.today()
    summary = svc.day_summary(db, uid, d)
    avg = svc.average_daily(db, uid, d - timedelta(days=1), 7)
    return render(
        request,
        "health/nutrition/day.html",
        _ctx(
            page_title="Fuel",
            s=summary,
            day=d,
            prev_day=d - timedelta(days=1),
            next_day=d + timedelta(days=1),
            is_today=d == clock.today(),
            avg7=avg[0] if avg else None,
        ),
    )


# --------------------------------------------------------------------------- foods


@router.get("/foods")
def foods(request: Request, db: DB, uid: UID, q: str = "", archived: bool = False) -> Response:
    items = svc.search_foods(db, uid, q[:80], limit=200, include_archived=archived)
    return render(
        request,
        "health/nutrition/foods.html",
        _ctx(page_title="Foods", foods=items, q=q, archived=archived),
    )


@router.get("/foods/search")
def food_search(
    request: Request, db: DB, uid: UID, q: Annotated[str, Query(max_length=80)] = ""
) -> Response:
    """HTMX partial: food picker results for the meal logger."""
    items = svc.search_foods(db, uid, q, limit=12)
    return render(request, "health/nutrition/_food_results.html", {"foods": items, "q": q})


@router.get("/foods/{food_id}/portion")
def food_portion(
    request: Request, db: DB, uid: UID, food_id: int, day: str | None = None
) -> Response:
    """HTMX partial: portion form for the chosen food."""
    food = svc.get_food(db, uid, food_id)
    d = parse_date(day, clock.today()) or clock.today()
    at = default_time_for(d)
    return render(
        request,
        "health/nutrition/_portion.html",
        {
            "food": food,
            "grams": svc.suggested_grams(db, uid, food),
            "meal_type": svc.default_meal_type(at),
            "meal_types": list(MealType),
            "eaten_at": local_input_value(at),
            "is_today": d == clock.today(),
            "return_to": request.query_params.get("return_to", "/log"),
        },
    )


@router.get("/foods/new")
def food_new(request: Request) -> Response:
    return render(
        request,
        "health/nutrition/food_form.html",
        _ctx(page_title="New food", food=None, values={}, errors={}),
    )


@router.post("/foods")
async def food_create(request: Request, db: DB, uid: UID) -> Response:
    values = form_values(await request.form())
    data, errors = parse(FoodIn, values)
    if errors:
        return render(
            request,
            "health/nutrition/food_form.html",
            _ctx(page_title="New food", food=None, values=values, errors=errors),
            status_code=422,
        )
    food = svc.create_food(db, uid, data)  # type: ignore[arg-type]
    return redirect(request, "/nutrition/foods", flash=("ok", f"Added {food.name}."))


@router.get("/foods/{food_id}")
def food_edit(request: Request, db: DB, uid: UID, food_id: int) -> Response:
    food = svc.get_food(db, uid, food_id)
    return render(
        request,
        "health/nutrition/food_form.html",
        _ctx(page_title=food.name, food=food, values=food.model_dump(), errors={}),
    )


@router.post("/foods/{food_id}")
async def food_update(request: Request, db: DB, uid: UID, food_id: int) -> Response:
    food = svc.get_food(db, uid, food_id)
    values = form_values(await request.form())
    data, errors = parse(FoodIn, values)
    if not errors:
        try:
            svc.update_food(db, uid, food_id, data)  # type: ignore[arg-type]
            return redirect(request, "/nutrition/foods", flash=("ok", "Food updated."))
        except DomainError as exc:
            errors = {"__all__": exc.message}
    return render(
        request,
        "health/nutrition/food_form.html",
        _ctx(page_title=food.name, food=food, values=values, errors=errors),
        status_code=422,
    )


@router.post("/foods/{food_id}/copy")
def food_copy(request: Request, db: DB, uid: UID, food_id: int) -> Response:
    food = svc.copy_food(db, uid, food_id)
    return redirect(request, f"/nutrition/foods/{food.id}", flash=("ok", "Copy created."))


@router.post("/foods/{food_id}/archive")
def food_archive(request: Request, db: DB, uid: UID, food_id: int) -> Response:
    food = svc.get_food(db, uid, food_id)
    svc.set_food_archived(db, uid, food_id, not food.archived)
    msg = "restored" if food.archived else "archived"
    return redirect(request, "/nutrition/foods", flash=("ok", f"{food.name} {msg}."))


# --------------------------------------------------------------------------- entries


@router.post("/entries")
async def entry_create(request: Request, db: DB, uid: UID) -> Response:
    form = await request.form()
    values = form_values(form)
    return_to = safe_next(str(form.get("return_to") or "/log"))
    values["eaten_at"] = local_datetime(values.get("eaten_at"))
    data, errors = parse(MealEntryIn, values)
    if errors:
        field, msg = next(iter(errors.items()))
        return redirect(request, return_to, flash=("error", f"{field}: {msg}"))
    try:
        entry = svc.log_meal(db, uid, data)  # type: ignore[arg-type]
    except DomainError as exc:
        return redirect(request, return_to, flash=("error", exc.message))
    return redirect(
        request,
        return_to,
        flash=(
            "ok",
            f"Logged {entry.grams:g} g {entry.food.name} · {entry.kcal:.0f} kcal, "
            f"{entry.protein:.0f} g protein.",
        ),
    )


@router.get("/entries/{entry_id}")
def entry_edit(request: Request, db: DB, uid: UID, entry_id: int) -> Response:
    entry = svc.get_entry(db, uid, entry_id)
    return render(
        request,
        "health/nutrition/entry_form.html",
        _ctx(
            page_title="Edit entry",
            entry=entry,
            meal_types=list(MealType),
            eaten_at=local_input_value(entry.eaten_at),
            errors={},
        ),
    )


@router.post("/entries/{entry_id}")
async def entry_update(request: Request, db: DB, uid: UID, entry_id: int) -> Response:
    entry = svc.get_entry(db, uid, entry_id)
    values = form_values(await request.form())
    values["eaten_at"] = local_datetime(values.get("eaten_at"))
    data, errors = parse(MealEntryUpdate, values)
    if not errors:
        try:
            entry = svc.update_entry(db, uid, entry_id, data)  # type: ignore[arg-type]
            day = clock.to_local(entry.eaten_at).date().isoformat()
            return redirect(request, f"/nutrition?day={day}", flash=("ok", "Entry updated."))
        except DomainError as exc:
            errors = {"__all__": exc.message}
    return render(
        request,
        "health/nutrition/entry_form.html",
        _ctx(
            page_title="Edit entry",
            entry=entry,
            meal_types=list(MealType),
            eaten_at=local_input_value(entry.eaten_at),
            errors=errors,
        ),
        status_code=422,
    )


@router.post("/entries/{entry_id}/delete")
def entry_delete(request: Request, db: DB, uid: UID, entry_id: int) -> Response:
    try:
        entry = svc.get_entry(db, uid, entry_id)
    except NotFound:
        return redirect(request, "/nutrition")
    day = clock.to_local(entry.eaten_at).date().isoformat()
    svc.delete_entry(db, uid, entry_id)
    return redirect(request, f"/nutrition?day={day}", flash=("ok", "Entry deleted."))


# --------------------------------------------------------------------------- targets


@router.get("/targets")
def targets(request: Request, db: DB, uid: UID) -> Response:
    current = svc.get_targets(db, uid)
    return render(
        request,
        "health/nutrition/targets.html",
        _ctx(
            page_title="Targets",
            current=current,
            history=svc.target_history(db, uid),
            values=current.model_dump() if current else {},
            errors={},
            suggestion=profile_svc.estimate(db, uid),
        ),
    )


@router.post("/targets")
async def targets_save(request: Request, db: DB, uid: UID) -> Response:
    values = form_values(await request.form())
    data, errors = parse(TargetsIn, values)
    if errors:
        return render(
            request,
            "health/nutrition/targets.html",
            _ctx(
                page_title="Targets",
                current=svc.get_targets(db, uid),
                history=svc.target_history(db, uid),
                values=values,
                errors=errors,
            ),
            status_code=422,
        )
    svc.set_targets(db, uid, data)  # type: ignore[arg-type]
    return redirect(request, "/nutrition", flash=("ok", "Targets saved."))


# --------------------------------------------------------------------------- profile


def _profile_page(request: Request, db: Session, uid: int, values, errors, status=200):
    return render(
        request,
        "health/nutrition/profile.html",
        _ctx(
            page_title="Profile",
            values=values,
            errors=errors,
            est=profile_svc.estimate(db, uid),
            psmf=profile_svc.estimate(db, uid, Aim.psmf),
            phase=profile_svc.phase_status(db, uid),
            next_monday=clock.today() + timedelta(days=(7 - clock.today().weekday()) % 7 or 7),
            current=svc.get_targets(db, uid),
            weight=profile_svc.current_weight(db, uid),
            sexes=[(s.value, s.value.title()) for s in Sex],
            activities=[(a.value, profile_svc.ACTIVITY_LABEL[a]) for a in Activity],
            aims=[(a.value, profile_svc.AIM_LABEL[a]) for a in Aim if a != Aim.psmf],
        ),
        status_code=status,
    )


@router.get("/profile")
def profile(request: Request, db: DB, uid: UID) -> Response:
    p = profile_svc.get_profile(db, uid)
    values = p.model_dump() if p else {"activity": "desk_training", "aim": "maintain"}
    return _profile_page(request, db, uid, values, {})


@router.post("/profile")
async def profile_save(request: Request, db: DB, uid: UID) -> Response:
    values = form_values(await request.form())
    data, errors = parse(ProfileIn, values)
    if errors:
        return _profile_page(request, db, uid, values, errors, 422)
    profile_svc.save_profile(db, uid, data)  # type: ignore[arg-type]
    return redirect(request, "/nutrition/profile", flash=("ok", "Profile saved."))


@router.post("/profile/apply-targets")
def profile_apply_targets(request: Request, db: DB, uid: UID) -> Response:
    try:
        est = profile_svc.apply_suggested_targets(db, uid)
    except DomainError as exc:
        return redirect(request, "/nutrition/profile", flash=("error", exc.message))
    return redirect(
        request,
        "/nutrition",
        flash=("ok", f"Targets set: {est.target_kcal:,.0f} kcal · {est.protein_g:.0f} g protein."),
    )


@router.post("/profile/psmf")
async def psmf_plan(request: Request, db: DB, uid: UID) -> Response:
    data, errors = parse(PsmfPlanIn, form_values(await request.form()))
    if errors:
        return redirect(
            request, "/nutrition/profile#psmf", flash=("error", "; ".join(errors.values()))
        )
    try:
        st = profile_svc.plan_psmf(db, uid, data)  # type: ignore[arg-type]
    except DomainError as exc:
        return redirect(request, "/nutrition/profile#psmf", flash=("error", exc.message))
    return redirect(
        request,
        "/nutrition/profile#psmf",
        flash=(
            "ok",
            f"PSMF planned: {st.start_date.strftime('%a %d %b')} – "
            f"{st.end_date.strftime('%a %d %b')}, then a diet break. "
            "Targets switch automatically.",
        ),
    )


@router.post("/profile/psmf/stop")
def psmf_stop(request: Request, db: DB, uid: UID) -> Response:
    try:
        msg = profile_svc.stop_psmf(db, uid)
    except DomainError as exc:
        return redirect(request, "/nutrition/profile#psmf", flash=("error", exc.message))
    return redirect(request, "/nutrition/profile#psmf", flash=("ok", msg))
