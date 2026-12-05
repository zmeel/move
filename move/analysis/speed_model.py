"""Oxygen uptake estimated from speed and grade, for workouts without heart rate (SPEC 8.0.1).

All VO2 values are in ml/kg/min. 3.5 ml/kg/min is one MET, the oxygen uptake at rest.
"""

from dataclasses import dataclass
from math import atan, cos, sin

RESTING_VO2 = 3.5  # ml/kg/min = 1 MET (Jette, Sidney & Blumchen, 1990)
SECONDS_PER_MINUTE = 60.0
WALKING_HORIZONTAL_COST = 0.1  # ml/kg/min per m/min, ACSM walking equation
WALKING_VERTICAL_COST = 1.8  # ml/kg/min per m/min of climbing, ACSM walking equation
CYCLING_VO2_PER_WATT_PER_KG = 10.8  # ACSM leg cycling equation
CYCLING_UNLOADED_VO2 = 7.0  # 3.5 rest + 3.5 for unloaded pedalling, ACSM leg cycling equation
GRAVITY_MS2 = 9.81
SEA_LEVEL_AIR_DENSITY = 1.225  # kg/m3, ISA standard atmosphere at 15 degrees C
SEA_LEVEL_PRESSURE_PA = 101_325.0
DRY_AIR_GAS_CONSTANT = 287.05  # J/(kg K)
KELVIN_OFFSET = 273.15
BAROMETRIC_FACTOR = 2.25577e-5  # per m, ISA troposphere
BAROMETRIC_EXPONENT = 5.25588


@dataclass(frozen=True)
class CyclingModel:
    """Settings of the cycling power model; the defaults describe an upright touring bike."""

    bike_kg: float = 15.0
    rolling_resistance: float = 0.006  # Crr
    drag_area_m2: float = 0.5  # CdA, upright position
    drivetrain_efficiency: float = 0.97  # eta


def walking_vo2(speed_ms: float, grade: float) -> float:
    """ACSM walking equation: VO2 = 0.1 x S + 1.8 x S x G + 3.5, S in m/min, G as a fraction.

    Downhill grades count as 0: the equation is not validated for walking downhill.
    Source: ACSM's Guidelines for Exercise Testing and Prescription, 11th ed. (2021), ch. 6.
    """
    speed_m_per_min = speed_ms * SECONDS_PER_MINUTE
    climb = max(grade, 0.0)
    vertical = WALKING_VERTICAL_COST * speed_m_per_min * climb
    return WALKING_HORIZONTAL_COST * speed_m_per_min + vertical + RESTING_VO2


def flat_walking_speed_ms(speed_ms: float, grade: float) -> float:
    """Speed on the flat with the same ACSM VO2: S_flat = S x (1 + 18 x G), downhill G = 0.

    Follows from 0.1 x S_flat = 0.1 x S + 1.8 x S x G (ACSM walking equation).
    """
    return speed_ms * (1 + WALKING_VERTICAL_COST / WALKING_HORIZONTAL_COST * max(grade, 0.0))


def air_density(temperature_c: float | None, elevation_m: float | None) -> float:
    """rho = p / (R x T), p from the ISA barometric formula; 1.225 kg/m3 without temperature."""
    if temperature_c is None:
        return SEA_LEVEL_AIR_DENSITY
    height_m = elevation_m or 0.0
    pressure_pa = SEA_LEVEL_PRESSURE_PA * (1 - BAROMETRIC_FACTOR * height_m) ** BAROMETRIC_EXPONENT
    return pressure_pa / (DRY_AIR_GAS_CONSTANT * (temperature_c + KELVIN_OFFSET))


def cycling_power_w(
    speed_ms: float, grade: float, total_mass_kg: float, density: float, model: CyclingModel
) -> float:
    """P = v x (m x g x (Crr x cos(theta) + sin(theta)) + 0.5 x rho x CdA x v^2) / eta, at least 0.

    No wind: the result is an indication. Source: Martin et al. (1998), J Appl Biomech 14:276-291.
    """
    theta = atan(grade)
    gravity_and_rolling = (
        total_mass_kg * GRAVITY_MS2 * (model.rolling_resistance * cos(theta) + sin(theta))
    )
    drag = 0.5 * density * model.drag_area_m2 * speed_ms**2
    return max(0.0, speed_ms * (gravity_and_rolling + drag) / model.drivetrain_efficiency)


def cycling_vo2(power_w: float, body_mass_kg: float) -> float:
    """ACSM leg cycling equation: VO2 = 10.8 x P / body mass + 7 (ACSM's Guidelines, ch. 6)."""
    return CYCLING_VO2_PER_WATT_PER_KG * power_w / body_mass_kg + CYCLING_UNLOADED_VO2


def met_from_vo2(vo2: float) -> float:
    """MET = VO2 / 3.5 (Jette, Sidney & Blumchen, 1990, Clin Cardiol 13:555-565)."""
    return vo2 / RESTING_VO2


def vo2_reserve_fraction(vo2: float, vo2max: float) -> float:
    """%VO2R = (VO2 - 3.5) / (VO2max - 3.5), limited to 0..1.

    ACSM: %VO2R is close to %HRR (Swain & Leutholtz, 1997, Med Sci Sports Exerc 29:410-414),
    so it can stand in for HRr in the TRIMP formula.
    """
    return max(0.0, min(1.0, (vo2 - RESTING_VO2) / (vo2max - RESTING_VO2)))
