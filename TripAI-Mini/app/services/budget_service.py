
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from app.schemas import BudgetCategory, BudgetSummary, TripDay, TripInput


CATEGORY_LABELS = (
    ("accommodation", "Проживання"),
    ("meals", "Харчування"),
    ("transport", "Транспорт"),
    ("activities", "Розваги та місця"),
    ("other", "Інші витрати"),
)


def _money(value: Decimal | float | int) -> float:
    return float(
        Decimal(str(value)).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
    )


def calculate_budget(trip: TripInput, days: list[TripDay]) -> BudgetSummary:
    totals = {
        "accommodation": Decimal("0"),
        "meals": Decimal("0"),
        "transport": Decimal("0"),
        "activities": Decimal("0"),
        "other": Decimal("0"),
    }

    for day in days:
        totals["accommodation"] += Decimal(str(day.accommodation_estimate))
        totals["meals"] += Decimal(str(day.meals_estimate))
        totals["transport"] += Decimal(str(day.transport_estimate))
        totals["other"] += Decimal(str(day.other_estimate))

        for period in (day.morning, day.afternoon, day.evening):
            for activity in period:
                totals["activities"] += Decimal(str(activity.estimated_cost))

    estimated_total = sum(totals.values(), start=Decimal("0"))
    total_budget = Decimal(str(trip.budget))

    breakdown = []

    if estimated_total > 0:
        percentages = [
            (totals[key] / estimated_total * Decimal("100"))
            for key, label in CATEGORY_LABELS
        ]

        rounded_percentages = [
            int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            for value in percentages
        ]

        difference = 100 - sum(rounded_percentages)

        if difference != 0:
            largest_index = max(
                range(len(percentages)),
                key=lambda index: percentages[index],
            )
            rounded_percentages[largest_index] += difference
    else:
        rounded_percentages = [0] * len(CATEGORY_LABELS)

    for index, (key, label) in enumerate(CATEGORY_LABELS):
        breakdown.append(
            BudgetCategory(
                key=key,
                label=label,
                amount=_money(totals[key]),
                share_percent=rounded_percentages[index],
            )
        )

    actual_days = len(days)

    return BudgetSummary(
        currency=trip.currency,
        total_budget=_money(total_budget),
        estimated_total=_money(estimated_total),
        remaining=_money(total_budget - estimated_total),
        per_day=_money(
            estimated_total / Decimal(actual_days)
        ) if actual_days else 0,
        within_budget=estimated_total <= total_budget,
        breakdown=breakdown,
    )
