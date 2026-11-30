from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


def to_camel(value: str) -> str:
    first, *rest = value.split("_")
    return first + "".join(part.capitalize() for part in rest)


class AppModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
        str_strip_whitespace=True,
    )


Currency = Literal["EUR", "USD", "UAH"]


class TripInput(AppModel):
    destination: str = Field(min_length=2, max_length=100)
    budget: float = Field(gt=0, le=10_000_000)
    currency: Currency
    days: int = Field(ge=1, le=14)


class TripVariationInput(TripInput):
    previous_activity_names: list[str] = Field(max_length=100)
    economy_mode: bool


class Activity(AppModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=500)
    time_estimate: str = Field(min_length=1, max_length=80)
    estimated_cost: float = Field(ge=0, le=10_000_000)


class TripDay(AppModel):
    day_number: int = Field(ge=1, le=14)
    title: str = Field(min_length=1, max_length=120)
    morning: list[Activity] = Field(min_length=1, max_length=4)
    afternoon: list[Activity] = Field(min_length=1, max_length=4)
    evening: list[Activity] = Field(min_length=1, max_length=4)
    accommodation_estimate: float = Field(ge=0, le=10_000_000)
    meals_estimate: float = Field(ge=0, le=10_000_000)
    transport_estimate: float = Field(ge=0, le=10_000_000)
    other_estimate: float = Field(ge=0, le=10_000_000)
    food_tip: str = Field(min_length=1, max_length=400)
    transport_tip: str = Field(min_length=1, max_length=400)


class TripDraft(AppModel):
    destination: str = Field(min_length=2, max_length=100)
    summary: str = Field(min_length=1, max_length=800)
    days: list[TripDay] = Field(max_length=14)


class BudgetCategory(AppModel):
    key: Literal["accommodation", "meals", "transport", "activities", "other"]
    label: str
    amount: float = Field(ge=0)
    share_percent: float = Field(ge=0, le=100)


class BudgetSummary(AppModel):
    currency: Currency
    total_budget: float = Field(ge=0)
    estimated_total: float = Field(ge=0)
    remaining: float
    per_day: float = Field(ge=0)
    within_budget: bool
    breakdown: list[BudgetCategory] = Field(min_length=5, max_length=5)


class TripPlan(AppModel):
    destination: str
    summary: str
    days: list[TripDay] = Field(min_length=1, max_length=14)
    budget: BudgetSummary
    disclaimer: str


class HealthStatus(AppModel):
    status: Literal["ok"]


def normalize_activity_name(name: str) -> str:
    normalized = re.sub(r"\s+", " ", name.strip().casefold())
    return normalized
