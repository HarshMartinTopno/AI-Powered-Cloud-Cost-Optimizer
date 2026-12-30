"""JSON Schemas for every LLM answer, and the function that applies them."""

from typing import Any

from jsonschema import Draft202012Validator

from .errors import InvalidLLMResponse

CATEGORIES = ["compute", "database", "storage", "networking", "monitoring"]
RECOMMENDATION_TYPES = [
    "open_source",
    "free_tier",
    "alternative_provider",
    "right_sizing",
    "reserved_instances",
    "cost_effective_storage",
    "optimization",
]
LEVELS = ["low", "medium", "high"]

TEXT = {"type": "string", "pattern": r"\S"}
POSITIVE = {"type": "number", "exclusiveMinimum": 0}


def _strict_object(properties: dict) -> dict:
    """An object where every field is required and no other field is allowed."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


PROFILE_SCHEMA = _strict_object(
    {
        "name": TEXT,
        # null means "the user gave no budget in INR".
        "budget_inr_per_month": {"type": ["number", "null"]},
        "description": TEXT,
        "tech_stack": {
            "type": "object",
            "minProperties": 1,
            "additionalProperties": TEXT,
        },
        "non_functional_requirements": {"type": "array", "items": TEXT},
    }
)

BILLING_SCHEMA = _strict_object(
    {
        "records": {
            "type": "array",
            "minItems": 12,
            "maxItems": 20,
            "items": _strict_object(
                {
                    "month": {"type": "string", "pattern": r"^\d{4}-(0[1-9]|1[0-2])$"},
                    "provider": TEXT,
                    "service": TEXT,
                    "category": {"enum": CATEGORIES},
                    "resource_id": TEXT,
                    "region": TEXT,
                    "usage_type": TEXT,
                    "usage_quantity": POSITIVE,
                    "unit": TEXT,
                    "cost_inr": POSITIVE,
                    "desc": TEXT,
                }
            ),
        }
    }
)

RECOMMENDATIONS_SCHEMA = _strict_object(
    {
        "recommendations": {
            "type": "array",
            "minItems": 6,
            "maxItems": 10,
            "items": _strict_object(
                {
                    "title": TEXT,
                    "service": TEXT,
                    "potential_savings": POSITIVE,
                    "recommendation_type": {"enum": RECOMMENDATION_TYPES},
                    "description": TEXT,
                    "implementation_effort": {"enum": LEVELS},
                    "risk_level": {"enum": LEVELS},
                    "steps": {"type": "array", "minItems": 2, "items": TEXT},
                    "cloud_providers": {"type": "array", "minItems": 1, "items": TEXT},
                }
            ),
        }
    }
)


def check_schema(data: Any, schema: dict) -> None:
    """Raise InvalidLLMResponse that lists the first few schema problems."""
    problems = [
        f"{error.json_path}: {error.message[:150]}"
        for error in Draft202012Validator(schema).iter_errors(data)
    ]
    if problems:
        raise InvalidLLMResponse("; ".join(problems[:4]))
