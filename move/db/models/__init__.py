"""All Move models. Importing this package registers every table on Base.metadata."""

from move.db.models.accounts import Account, AthleteProfile
from move.db.models.inspiration import InspirationRoute, PlanInspiration
from move.db.models.plan_alternatives import PlanDayAlternative
from move.db.models.plan_archive import PlanArchivedRoute
from move.db.models.plan_legs import PlanDayLeg
from move.db.models.plan_route_versions import PlanRouteVersion
from move.db.models.plan_surfaces import PlanDaySurface
from move.db.models.plans import Plan, PlanDay, PlanDayWorkout, PlanMember, PlanWaypoint
from move.db.models.sports import ActivityType, SportType
from move.db.models.sync import AppSetting, ImportFailure, SyncRun
from move.db.models.users import User
from move.db.models.workout_details import (
    RawFile,
    WorkoutHrv,
    WorkoutLap,
    WorkoutMetrics,
    WorkoutSample,
)
from move.db.models.workout_dfa import WorkoutDfa
from move.db.models.workout_thresholds import WorkoutSuuntoThresholds
from move.db.models.workouts import Workout

__all__ = [
    "Account",
    "ActivityType",
    "AppSetting",
    "AthleteProfile",
    "ImportFailure",
    "InspirationRoute",
    "Plan",
    "PlanArchivedRoute",
    "PlanDay",
    "PlanDayAlternative",
    "PlanDayLeg",
    "PlanDaySurface",
    "PlanDayWorkout",
    "PlanInspiration",
    "PlanMember",
    "PlanRouteVersion",
    "PlanWaypoint",
    "RawFile",
    "SportType",
    "SyncRun",
    "User",
    "Workout",
    "WorkoutDfa",
    "WorkoutHrv",
    "WorkoutLap",
    "WorkoutMetrics",
    "WorkoutSample",
    "WorkoutSuuntoThresholds",
]
