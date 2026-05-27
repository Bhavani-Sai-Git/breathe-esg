"""
flags.py — Suspicious row detection engine

Design: rules are pure functions that take an ActivityRecord (not yet saved)
plus metadata from parsing/normalization, and return a list of Flag dicts.

Why pure functions instead of a class hierarchy?
Rules are simple conditionals. A Strategy pattern would be overengineering.
We want each rule readable in isolation so reviewers can audit them.

Severity:
- ERROR: blocks approval. Analyst must resolve or explicitly reject.
- WARNING: informational. Analyst can approve despite it.

Rule naming convention: SOURCE_ISSUE (e.g., SAP_UNKNOWN_UNIT).
This makes it easy to filter flags by source in queries.
"""

from datetime import date
from decimal import Decimal
from typing import List


def _flag(code: str, message: str, severity: str = 'WARNING') -> dict:
    return {'code': code, 'message': message, 'severity': severity}


# --- General rules (all sources) ---

def check_zero_or_negative(activity_value, **kwargs) -> list:
    """Zero or negative quantities are almost always data errors."""
    if activity_value is not None and activity_value <= Decimal('0'):
        return [_flag(
            'GENERAL_ZERO_OR_NEGATIVE',
            f"Activity value is {activity_value} — zero or negative quantities are suspect",
            'ERROR'
        )]
    return []


def check_missing_period(period_start, period_end, **kwargs) -> list:
    flags = []
    if not period_start:
        flags.append(_flag(
            'GENERAL_MISSING_PERIOD_START',
            "No period start date found in source row",
            'WARNING'
        ))
    if not period_end:
        flags.append(_flag(
            'GENERAL_MISSING_PERIOD_END',
            "No period end date found in source row",
            'WARNING'
        ))
    return flags


def check_future_date(period_end, **kwargs) -> list:
    if period_end and period_end > date.today():
        return [_flag(
            'GENERAL_FUTURE_DATE',
            f"Period end {period_end} is in the future — verify billing period",
            'WARNING'
        )]
    return []


def check_missing_normalized_value(normalized_value, normalized_unit, **kwargs) -> list:
    """If we couldn't normalize, the record can't be used for emissions calculation."""
    if normalized_value is None or not normalized_unit:
        return [_flag(
            'GENERAL_NORMALIZATION_FAILED',
            "Could not normalize activity to a standard unit — emission calculation not possible",
            'ERROR'
        )]
    return []


# --- SAP-specific rules ---

def check_sap_unknown_unit(_uom_raw=None, _uom_known=True, **kwargs) -> list:
    if _uom_raw and not _uom_known:
        return [_flag(
            'SAP_UNKNOWN_UNIT',
            f"SAP UoM '{_uom_raw}' not in mapping table — unit stored as-is, verify manually",
            'ERROR'
        )]
    return []


def check_sap_movement_type(_movement_type=None, **kwargs) -> list:
    from ingestion.lookups.uom import CONSUMPTION_MOVEMENT_TYPES
    flags = []
    if not _movement_type:
        flags.append(_flag(
            'SAP_MISSING_MOVEMENT_TYPE',
            "No movement type found — cannot verify this is a consumption document",
            'WARNING'
        ))
    return flags


def check_sap_large_quantity(activity_value=None, activity_unit=None, **kwargs) -> list:
    """
    Spike detection for SAP fuel quantities.
    >50,000 liters in a single document is unusual for most facilities.
    Threshold is a heuristic — in production, use per-plant rolling average.
    """
    if activity_value and activity_unit == 'liters' and activity_value > Decimal('50000'):
        return [_flag(
            'SAP_HIGH_QUANTITY',
            f"{activity_value} liters in a single document is unusually high — verify",
            'WARNING'
        )]
    return []


# --- Utility-specific rules ---

def check_utility_unit_ambiguous(_unit_raw=None, _unit_normalized=None, **kwargs) -> list:
    """'Units' is ambiguous — standard in India but not internationally."""
    if _unit_raw and _unit_raw.lower().strip() in ('units', 'unit'):
        return [_flag(
            'UTILITY_UNIT_AMBIGUOUS',
            f"Unit field says '{_unit_raw}' — interpreted as kWh (standard Indian usage). Verify if this is correct.",
            'WARNING'
        )]
    return []


def check_utility_high_consumption(activity_value=None, activity_unit=None, **kwargs) -> list:
    """
    >1,000,000 kWh in a single billing period is very large.
    Reasonable for a large industrial facility, but worth flagging.
    """
    kwh = None
    if activity_unit == 'kWh' and activity_value:
        kwh = activity_value
    if kwh and kwh > Decimal('1000000'):
        return [_flag(
            'UTILITY_HIGH_CONSUMPTION',
            f"{kwh:,} kWh in a single billing period — verify meter reading",
            'WARNING'
        )]
    return []


def check_utility_period_length(period_start=None, period_end=None, **kwargs) -> list:
    """Billing periods >45 days or <20 days are unusual."""
    if period_start and period_end:
        days = (period_end - period_start).days
        if days > 45:
            return [_flag(
                'UTILITY_LONG_PERIOD',
                f"Billing period is {days} days — unusually long (may span multiple bills)",
                'WARNING'
            )]
        if 0 < days < 20:
            return [_flag(
                'UTILITY_SHORT_PERIOD',
                f"Billing period is only {days} days — partial bill or meter replacement?",
                'WARNING'
            )]
        if days <= 0:
            return [_flag(
                'UTILITY_INVALID_PERIOD',
                f"Period end is not after period start",
                'ERROR'
            )]
    return []


# --- Travel-specific rules ---

def check_travel_missing_distance(_has_distance=True, category=None, **kwargs) -> list:
    if category in ('BUSINESS_TRAVEL_AIR', 'BUSINESS_TRAVEL_GROUND') and not _has_distance:
        return [_flag(
            'TRAVEL_MISSING_DISTANCE',
            "No distance data available — emission cannot be computed without distance",
            'ERROR'
        )]
    return []


def check_travel_hotel_missing_nights(_has_nights=True, category=None, **kwargs) -> list:
    if category == 'BUSINESS_TRAVEL_HOTEL' and not _has_nights:
        return [_flag(
            'TRAVEL_HOTEL_NO_NIGHTS',
            "Hotel expense but number of nights not found — emission estimate not possible",
            'ERROR'
        )]
    return []


def check_travel_foreign_currency(_currency=None, **kwargs) -> list:
    if _currency and _currency.upper().strip() not in ('INR',):
        return [_flag(
            'TRAVEL_FOREIGN_CURRENCY',
            f"Expense in {_currency} — FX conversion not applied, amount stored as-is",
            'WARNING'
        )]
    return []


def check_travel_unclassified_type(_category_raw=None, **kwargs) -> list:
    if _category_raw == 'OTHER':
        return [_flag(
            'TRAVEL_UNCLASSIFIED_TYPE',
            "Expense type could not be classified — treated as ground transport. Verify category.",
            'WARNING'
        )]
    return []


# --- Rule registry ---
# Rules are grouped by source. run_flags() selects the right set.

GENERAL_RULES = [
    check_zero_or_negative,
    check_missing_period,
    check_future_date,
    check_missing_normalized_value,
]

SAP_RULES = GENERAL_RULES + [
    check_sap_unknown_unit,
    check_sap_movement_type,
    check_sap_large_quantity,
]

UTILITY_RULES = GENERAL_RULES + [
    check_utility_unit_ambiguous,
    check_utility_high_consumption,
    check_utility_period_length,
]

TRAVEL_RULES = GENERAL_RULES + [
    check_travel_missing_distance,
    check_travel_hotel_missing_nights,
    check_travel_foreign_currency,
    check_travel_unclassified_type,
]

RULE_MAP = {
    'SAP': SAP_RULES,
    'UTILITY': UTILITY_RULES,
    'TRAVEL': TRAVEL_RULES,
}


def run_flags(source_type: str, record_data: dict, meta: dict) -> List[dict]:
    """
    Run all applicable flag rules for the given source type.

    record_data: the normalized ActivityRecord fields
    meta: additional metadata from parser/normalizer (keys starting with _)

    Returns list of flag dicts [{code, message, severity}].
    """
    rules = RULE_MAP.get(source_type, GENERAL_RULES)
    context = {**record_data, **meta}

    flags = []
    for rule_fn in rules:
        try:
            result = rule_fn(**context)
            flags.extend(result)
        except Exception as e:
            # Rule failure should never crash ingestion
            flags.append(_flag(
                'INTERNAL_RULE_ERROR',
                f"Flag rule {rule_fn.__name__} raised: {e}",
                'WARNING'
            ))

    return flags
