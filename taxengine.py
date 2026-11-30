"""Deterministic annual income tax estimates in Sri Lankan rupees."""

import json
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

RULES_DIR = Path(__file__).resolve().parent / "rules"
FIELDS = {
    "employment": "Employment income",
    "interest": "Bank interest",
    "freelance": "Foreign-currency freelance income",
    "apit": "APIT withheld",
    "ait": "AIT withheld",
    "freelance_withheld": "Freelance tax withheld",
}
SOURCES = (
    ("employment", "apit", "Employment"),
    ("interest", "ait", "Bank interest"),
    ("freelance", "freelance_withheld", "Foreign-currency freelance"),
)


def years():
    return sorted(
        (path.stem.replace("_", "/") for path in RULES_DIR.glob("*.json")
         if re.fullmatch(r"[0-9]{4}_[0-9]{2}", path.stem)),
        reverse=True,
    )


def load_rules(year):
    if year not in years():
        raise ValueError("Choose a supported year of assessment.")
    with (RULES_DIR / f"{year.replace('/', '_')}.json").open(encoding="utf-8") as file:
        return json.load(file)


def amount(value, label):
    try:
        number = Decimal(str(value))
        if (
            number.is_finite() and 0 <= number <= Decimal("999999999999.99")
            and number == number.quantize(Decimal("0.01"))
        ):
            return number.quantize(Decimal("0.01"))
    except InvalidOperation:
        pass
    raise ValueError(f"{label} must be a nonnegative amount with up to two decimal places.")


def rupees(number):
    return int(number.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def calculate(incomes, year="2025/26"):
    rules = load_rules(year)
    values = {key: amount(incomes.get(key, 0), label) for key, label in FIELDS.items()}
    ordinary_income = values["employment"] + values["interest"]
    relief = min(ordinary_income, Decimal(rules["personal_relief"]))
    taxable_ordinary = ordinary_income - relief
    remaining = taxable_ordinary
    slabs = []
    for slab in rules["ordinary_slabs"]:
        width = slab["width"]
        rate = Decimal(slab["rate"])
        taxable = remaining if width is None else min(remaining, Decimal(width))
        slabs.append({"width": width, "taxable": float(taxable), "rate": float(rate * 100),
                      "tax": rupees(taxable * rate)})
        remaining -= taxable

    ordinary_tax = sum(row["tax"] for row in slabs)
    freelance_income = values["freelance"]
    freelance_rate = Decimal(rules["freelance_rate"])
    freelance_tax = rupees(freelance_income * freelance_rate)
    liability = ordinary_tax + freelance_tax
    withheld = rupees(sum(values[key] for _, key, _ in SOURCES))
    difference = liability - withheld
    status = "Balance payable" if difference > 0 else "Refund due" if difference < 0 else "Settled"
    total_income = ordinary_income + freelance_income
    effective_rate = (Decimal(liability) * 100 / total_income).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    ) if total_income else Decimal(0)
    return {
        "year": year,
        "inputs": {key: float(value) for key, value in values.items()},
        "total_income": float(total_income),
        "ordinary_income": float(ordinary_income),
        "personal_relief": rules["personal_relief"],
        "relief_applied": float(relief),
        "taxable_ordinary": float(taxable_ordinary),
        "slabs": slabs,
        "ordinary_tax": ordinary_tax,
        "freelance_rate": float(freelance_rate * 100),
        "freelance_tax": freelance_tax,
        "liability": liability,
        "withheld": withheld,
        "difference": difference,
        "reconciliation_amount": abs(difference),
        "status": status,
        "effective_rate": float(effective_rate),
        "take_home": rupees(total_income - liability),
    }


def compare(scenarios, year="2025/26"):
    if not 1 <= len(scenarios) <= 3:
        raise ValueError("Enter between one and three scenarios.")
    return [calculate(scenario, year) for scenario in scenarios]
