"""Step 2: project profile -> made-up but realistic cloud bill for one month."""

import json
from datetime import date
from typing import Any

from .errors import InvalidLLMResponse
from .llm_client import LLMClient
from .schemas import BILLING_SCHEMA, CATEGORIES, check_schema

# The bill may land under or over budget, but not absurdly far from it.
MIN_BUDGET_SHARE = 0.5
MAX_BUDGET_SHARE = 1.5

PROVIDERS = ("AWS", "Azure", "GCP")

SYSTEM_PROMPT = """You create realistic synthetic cloud bills for testing.
Reply with one JSON object only. No markdown, no extra text.

Shape:
{"records": [{
  "month": "2025-01",
  "provider": "AWS",
  "service": "EC2",
  "category": "compute",
  "resource_id": "i-shop-web-01",
  "region": "ap-south-1",
  "usage_type": "Linux/UNIX (on-demand)",
  "usage_quantity": 720,
  "unit": "hours",
  "cost_inr": 900,
  "desc": "Web server"
}]}

Rules:
- 12 to 20 records, all for the same month.
- category is one of: compute, database, storage, networking, monitoring.
  Use every category at least once.
- Use real service names, regions and units of the provider.
- Services must fit the tech stack in the profile.
- Use the same service name every time you mean the same service.
- usage_quantity and cost_inr are plain numbers above 0."""


def generate_billing(
    profile: dict[str, Any], llm: LLMClient, provider: str | None = None
) -> list[dict[str, Any]]:
    """Return the billing records. provider=None lets the LLM pick from the profile."""
    budget = profile["budget_inr_per_month"]
    low, high = budget * MIN_BUDGET_SHARE, budget * MAX_BUDGET_SHARE
    month = date.today().strftime("%Y-%m")
    if provider:
        provider_rule = f'Every record must have provider "{provider}".'
    else:
        provider_rule = "Use the hosting provider from the profile. If none, choose one."

    user_prompt = (
        f"Project profile:\n{json.dumps(profile, ensure_ascii=False)}\n\n"
        f"Month: {month}\n{provider_rule}\n"
        f"The sum of all cost_inr must be between {low:.0f} and {high:.0f}."
    )

    def validate(data: Any) -> None:
        check_schema(data, BILLING_SCHEMA)
        records = data["records"]
        if any(record["month"] != month for record in records):
            raise InvalidLLMResponse(f"every record must have month {month}")
        missing = set(CATEGORIES) - {record["category"] for record in records}
        if missing:
            raise InvalidLLMResponse(f"no records for category: {', '.join(sorted(missing))}")
        if provider and any(record["provider"] != provider for record in records):
            raise InvalidLLMResponse(f'every record must have provider "{provider}"')
        total = sum(record["cost_inr"] for record in records)
        if not low <= total <= high:
            raise InvalidLLMResponse(
                f"the costs add up to {total:.0f}, but the sum must be "
                f"between {low:.0f} and {high:.0f}"
            )

    return llm.generate_json(SYSTEM_PROMPT, user_prompt, validate)["records"]
