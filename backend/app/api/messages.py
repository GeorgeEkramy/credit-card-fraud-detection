"""Turns validation failures into sentences a person can act on, never repeating what was typed."""

from .credit_schemas import PRODUCTS

LABELS = {
    "Amount": "Amount",
    "Time": "Time (seconds)",
    "amount": "Amount",
    "at": "Time",
    "card_id": "Card token",
    "category": "Kind of purchase",
    "churn_penalty": "Loss from upsetting a good customer",
    "country": "Country",
    "currency": "Currency",
    "current_password": "Current password",  # nosec B105
    "dispute_fee": "Dispute fee per chargeback",
    "gross_margin": "Gross margin",
    "merchant": "Merchant",
    "new_password": "New password",  # nosec B105
    "note": "Note",
    "operations_overhead": "Staff cost per chargeback",
    "password": "Password",  # nosec B105
    "recovery_code": "Recovery code",
    "reference": "Reference",
    "review_cost": "Cost of one manual review",
    "role": "Role",
    "transactions": "Transactions",
    "url": "Web address",
    "username": "Username",
    "verdict": "Verdict",
}

# pydantic's error type -> (sentence, the name of the limit in its context)
SENTENCES: dict[str, tuple[str, str | None]] = {
    "missing": ("{field} is required.", None),
    "string_too_short": ("{field} is too short. It needs at least {limit} characters.", "min_length"),
    "string_too_long": ("{field} is too long. The most is {limit} characters.", "max_length"),
    "string_pattern_mismatch": ("{field} contains characters that are not allowed.", None),
    "greater_than_equal": ("{field} must be at least {limit}.", "ge"),
    "greater_than": ("{field} must be more than {limit}.", "gt"),
    "less_than_equal": ("{field} must be at most {limit}.", "le"),
    "less_than": ("{field} must be less than {limit}.", "lt"),
    "too_short": ("{field} needs at least {limit} entries.", "min_length"),
    "too_long": ("{field} has too many entries. The most is {limit}.", "max_length"),
    "float_type": ("{field} must be a number.", None),
    "float_parsing": ("{field} must be a number.", None),
    "finite_number": ("{field} must be a number.", None),
    "int_parsing": ("{field} must be a whole number.", None),
    "datetime_parsing": ("{field} is not a valid date and time.", None),
    "datetime_from_date_parsing": ("{field} is not a valid date and time.", None),
    "timezone_aware": ("{field} is not a valid date and time.", None),
    "literal_error": ("{field} is not one of the allowed choices.", None),
    "enum": ("{field} is not one of the allowed choices.", None),
    "extra_forbidden": ("{field} is not expected here.", None),
    "json_invalid": ("The request could not be read. Reload the page and try again.", None),
    # raised by this application's own validators
    "card_number": ("{field} looks like a card number. Use a token or a hash instead.", None),
    "future_time": ("{field} cannot be in the future.", None),
    "unknown_currency": ("{field} is not a currency code we know.", None),
    "unknown_country": ("{field} is not a country code we know.", None),
}


# the inputs of the repayment-risk models, named as their forms name them
LABELS |= {f.name: f.label for features in PRODUCTS.values() for f in features if f.name not in LABELS}


def explain(error: dict) -> dict:
    """One entry of pydantic's ``errors()`` as a field, a sentence and the values that fill it."""
    path = [str(part) for part in error["loc"][1:]]
    name = next((part for part in reversed(path) if not part.isdigit()), "request")
    sentence, limit = SENTENCES.get(error["type"], ("{field} is not valid.", None))
    values: dict[str, object] = {"field": LABELS.get(name, name)}
    if limit:
        value = error["ctx"][limit]
        values["limit"] = int(value) if float(value).is_integer() else value
    return {
        "field": ".".join(path),
        "message": sentence,
        "values": values,
        "detail": sentence.format(**values),
    }
