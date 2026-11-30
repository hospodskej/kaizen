"""Body profile, energy estimate and suggested daily targets.

Resting energy (BMR): Katch-McArdle from lean mass when a smart-scale reading is available,
otherwise Mifflin-St Jeor from weight, height and age. Maintenance = BMR x activity, then
adjusted for the aim. Protein scales with lean mass when known (else with a reference weight:
current weight capped at BMI 25), so it stays sensible at any body size.
"""

from datetime import date, timedelta

from sqlmodel import Session, select

from app.core import clock
from app.core.errors import DomainError
from app.modules.health.models import Activity, Aim, BodyProfile, PhaseKind, Sex
from app.modules.health.schemas import (
    EnergyEstimate,
    PhaseStatus,
    ProfileIn,
    PsmfPlanIn,
    TargetsIn,
)
from app.modules.health.services import body, nutrition, phases

ACTIVITY_FACTOR = {
    Activity.sedentary: 1.2,
    Activity.desk_training: 1.45,
    Activity.active: 1.55,
    Activity.very_active: 1.725,
}
ACTIVITY_LABEL = {
    Activity.sedentary: "Desk-based, no training",
    Activity.desk_training: "Desk job + training 3–5×/week",
    Activity.active: "On my feet + training",
    Activity.very_active: "Physical job or heavy training",
}
AIM_LABEL = {
    Aim.cut_aggressive: "Aggressive cut (≈ −1,000 kcal/day, max 30%)",
    Aim.cut: "Cut (≈ −500 kcal/day)",
    Aim.maintain: "Maintain",
    Aim.bulk: "Lean bulk (≈ +250 kcal/day)",
    Aim.psmf: "PSMF (protein-sparing modified fast)",
}
PHASE_LABEL = {PhaseKind.psmf: "PSMF", PhaseKind.diet_break: "Diet break"}
# PSMF: protein for lean mass, fat and carbs at minimal, fixed amounts (vegetables, fish oil).
PSMF_PROTEIN_PER_KG_LEAN = 2.3
PSMF_PROTEIN_PER_KG_REF = 2.2
PSMF_FAT_G = 25
PSMF_CARBS_G = 40
# Protein per kg of reference weight: higher in a deficit to keep muscle.
PROTEIN_PER_KG = {Aim.cut_aggressive: 2.2, Aim.cut: 2.0, Aim.maintain: 1.8, Aim.bulk: 1.8}
# ...or per kg of lean (fat-free) mass when body composition is known.
PROTEIN_PER_KG_LEAN = {Aim.cut_aggressive: 2.3, Aim.cut: 2.2, Aim.maintain: 2.0, Aim.bulk: 2.0}
FAT_PER_KG = 0.7
MIN_FAT_SHARE = 0.20
KCAL_PER_KG_FAT = 7700
KCAL_FLOOR = {Sex.male: 1500, Sex.female: 1200}
DRIFT_KCAL = 100  # suggest updating targets when the estimate moved this much


def get_profile(session: Session, user_id: int) -> BodyProfile | None:
    return session.exec(select(BodyProfile).where(BodyProfile.user_id == user_id)).first()


def save_profile(session: Session, user_id: int, data: ProfileIn) -> BodyProfile:
    row = get_profile(session, user_id) or BodyProfile(user_id=user_id, **data.model_dump())
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def reference_weight(weight_kg: float, height_cm: float) -> float:
    """Weight used for macros: actual weight, capped at BMI 25 for the height."""
    return min(weight_kg, 25 * (height_cm / 100) ** 2)


def bmr(sex: Sex, weight_kg: float, height_cm: float, age: int) -> float:
    """Mifflin-St Jeor resting energy expenditure (kcal/day)."""
    return 10 * weight_kg + 6.25 * height_cm - 5 * age + (5 if sex == Sex.male else -161)


def bmr_katch(lean_kg: float) -> float:
    """Katch-McArdle resting energy expenditure from fat-free mass (kcal/day)."""
    return 370 + 21.6 * lean_kg


def compute(
    sex: Sex,
    age: int,
    height_cm: float,
    weight_kg: float,
    activity: Activity,
    aim: Aim,
    weight_source: str = "",
    lean_kg: float | None = None,
) -> EnergyEstimate:
    mifflin = bmr(sex, weight_kg, height_cm, age)
    base = bmr_katch(lean_kg) if lean_kg else mifflin
    tdee = base * ACTIVITY_FACTOR[activity]
    ref = reference_weight(weight_kg, height_cm)
    if aim == Aim.psmf:
        protein = (
            round(
                (PSMF_PROTEIN_PER_KG_LEAN * lean_kg if lean_kg else PSMF_PROTEIN_PER_KG_REF * ref)
                / 5
            )
            * 5
        )
        target = round((protein * 4 + PSMF_CARBS_G * 4 + PSMF_FAT_G * 9) / 10) * 10
        return EnergyEstimate(
            weight_kg=round(weight_kg, 1),
            weight_source=weight_source,
            age=age,
            bmr=round(base),
            tdee=round(tdee),
            target_kcal=target,
            protein_g=protein,
            carbs_g=PSMF_CARBS_G,
            fat_g=PSMF_FAT_G,
            reference_weight_kg=round(ref, 1),
            weekly_change_kg=round((target - tdee) * 7 / KCAL_PER_KG_FAT, 2),
            formula="Katch-McArdle" if lean_kg else "Mifflin-St Jeor",
            aim=aim,
            lean_kg=round(lean_kg, 1) if lean_kg else None,
            bmr_mifflin=round(mifflin),
        )
    if aim == Aim.cut_aggressive:
        target = max(tdee - 1000, tdee * 0.70)
    elif aim == Aim.cut:
        target = tdee - 500
    elif aim == Aim.bulk:
        target = tdee + 250
    else:
        target = tdee
    target = max(target, KCAL_FLOOR[sex])
    target = round(target / 10) * 10

    if lean_kg:
        protein = round(PROTEIN_PER_KG_LEAN[aim] * lean_kg / 5) * 5
    else:
        protein = round(PROTEIN_PER_KG[aim] * ref / 5) * 5
    fat = round(max(FAT_PER_KG * ref, MIN_FAT_SHARE * target / 9) / 5) * 5
    carbs = max(50, round((target - protein * 4 - fat * 9) / 4 / 5) * 5)
    weekly = (target - tdee) * 7 / KCAL_PER_KG_FAT
    return EnergyEstimate(
        weight_kg=round(weight_kg, 1),
        weight_source=weight_source,
        age=age,
        bmr=round(base),
        tdee=round(tdee),
        target_kcal=target,
        protein_g=protein,
        carbs_g=carbs,
        fat_g=fat,
        reference_weight_kg=round(ref, 1),
        weekly_change_kg=round(weekly, 2),
        formula="Katch-McArdle" if lean_kg else "Mifflin-St Jeor",
        aim=aim,
        lean_kg=round(lean_kg, 1) if lean_kg else None,
        bmr_mifflin=round(mifflin),
    )


def current_weight(session: Session, user_id: int) -> tuple[float, str] | None:
    t = body.trend(session, user_id, days=7)
    if t.avg7 is not None:
        return t.avg7, "7-day average"
    if t.latest is not None:
        return t.latest, "latest weigh-in"
    return None


def effective_aim(session: Session, user_id: int, day: date | None = None) -> Aim | None:
    """The aim that applies on `day`: a running diet phase wins over the profile's aim."""
    phase = phases.current_phase(session, user_id, day)
    if phase is not None:
        return Aim.psmf if phase.kind == PhaseKind.psmf else Aim.maintain
    profile = get_profile(session, user_id)
    return profile.aim if profile else None


def estimate(
    session: Session, user_id: int, aim: Aim | None = None, day: date | None = None
) -> EnergyEstimate | None:
    """Suggested targets from the profile and current weight (None if either is missing).

    Uses the aim that applies on `day` (default today) unless `aim` is given.
    """
    profile = get_profile(session, user_id)
    weight = current_weight(session, user_id)
    if profile is None or weight is None:
        return None
    age = clock.today().year - profile.birth_year
    comp = body.composition(session, user_id)
    return compute(
        profile.sex,
        age,
        profile.height_cm,
        weight[0],
        profile.activity,
        aim or effective_aim(session, user_id, day) or profile.aim,
        weight[1],
        lean_kg=comp.lean_kg if comp else None,
    )


def apply_suggested_targets(session: Session, user_id: int) -> EnergyEstimate:
    """Set today's targets to the current suggestion."""
    est = estimate(session, user_id)
    if est is None:
        raise DomainError("Fill in your profile and log your weight first.")
    nutrition.set_targets(
        session,
        user_id,
        TargetsIn(
            kcal=est.target_kcal, protein_g=est.protein_g, carbs_g=est.carbs_g, fat_g=est.fat_g
        ),
    )
    return est


def target_drift(session: Session, user_id: int) -> float | None:
    """Suggested kcal minus current target kcal, when it is worth updating; else None."""
    est = estimate(session, user_id)
    current = nutrition.get_targets(session, user_id)
    if est is None or current is None:
        return None
    diff = est.target_kcal - current.kcal
    return diff if abs(diff) >= DRIFT_KCAL else None


# --------------------------------------------------------------------------- PSMF phases


def _write_targets(session: Session, user_id: int, est: EnergyEstimate, day: date) -> None:
    nutrition.set_targets(
        session,
        user_id,
        TargetsIn(
            kcal=est.target_kcal,
            protein_g=est.protein_g,
            carbs_g=est.carbs_g,
            fat_g=est.fat_g,
            effective_from=day,
        ),
    )


def _require(session: Session, user_id: int) -> BodyProfile:
    profile = get_profile(session, user_id)
    if profile is None or current_weight(session, user_id) is None:
        raise DomainError("Fill in your profile and log your weight first.")
    return profile


def plan_psmf(session: Session, user_id: int, data: PsmfPlanIn) -> PhaseStatus:
    """Plan a PSMF block + diet break and write the dated targets for every phase change."""
    profile = _require(session, user_id)
    psmf, brk = phases.plan_psmf(session, user_id, data)
    nutrition.delete_targets_from(session, user_id, psmf.start_date)
    _write_targets(session, user_id, estimate(session, user_id, Aim.psmf), psmf.start_date)
    _write_targets(session, user_id, estimate(session, user_id, Aim.maintain), brk.start_date)
    _write_targets(
        session, user_id, estimate(session, user_id, profile.aim), brk.end_date + timedelta(days=1)
    )
    status = phase_status(session, user_id)
    assert status is not None
    return status


def stop_psmf(session: Session, user_id: int) -> str:
    """Stop a running PSMF (diet break starts today) or cancel a planned one."""
    profile = _require(session, user_id)
    today = clock.today()
    brk = phases.stop_psmf(session, user_id)
    nutrition.delete_targets_from(session, user_id, today)
    if brk is None:
        _write_targets(session, user_id, estimate(session, user_id, profile.aim), today)
        return "PSMF cancelled. Back to your regular targets."
    _write_targets(session, user_id, estimate(session, user_id, Aim.maintain), today)
    _write_targets(
        session, user_id, estimate(session, user_id, profile.aim), brk.end_date + timedelta(days=1)
    )
    return f"PSMF ended. Diet break at maintenance until {brk.end_date.strftime('%a %d %b')}."


def phase_status(session: Session, user_id: int) -> PhaseStatus | None:
    """The running or next planned phase, with what follows it."""
    today = clock.today()
    upcoming = phases.upcoming_or_active(session, user_id)
    if not upcoming:
        return None
    p = upcoming[0]
    after = upcoming[1] if len(upcoming) > 1 else None
    profile = get_profile(session, user_id)
    if after is not None:
        next_label = PHASE_LABEL[after.kind]
    else:
        next_label = AIM_LABEL[profile.aim].split(" (")[0] if profile else "Regular targets"
    return PhaseStatus(
        kind=p.kind,
        start_date=p.start_date,
        end_date=p.end_date,
        day=(today - p.start_date).days + 1 if p.start_date <= today else None,
        total_days=p.days,
        next_label=next_label,
        next_date=p.end_date + timedelta(days=1),
    )
