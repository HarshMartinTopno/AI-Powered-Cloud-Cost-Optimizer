"""Step 3: profile + bill -> cost analysis and recommendations.

Python does the arithmetic, because LLMs get sums wrong.
The LLM writes the recommendations, and Python checks them.
"""

import json
from collections import defaultdict
from typing import Any

from .errors import InvalidLLMResponse
from .llm_client import LLMClient
from .schemas import RECOMMENDATIONS_SCHEMA, check_schema

# A service is "high cost" if it takes at least this share of the bill.
HIGH_COST_SHARE = 0.25
# A recommendation is "high impact" if it saves at least this share of the bill.
HIGH_IMPACT_SHARE = 0.10

REQUIRED_CLOUDS = {"AWS", "Azure", "GCP"}
FREE_TYPES = {"open_source", "free_tier"}
PROVIDER_ALIASES = {
    "aws": "AWS",
    "amazon web services": "AWS",
    "azure": "Azure",
    "microsoft azure": "Azure",
    "gcp": "GCP",
    "google cloud": "GCP",
    "google cloud platform": "GCP",
}

SYSTEM_PROMPT = """You are a cloud cost expert. You give specific, practical advice.
Reply with one JSON object only. No markdown, no extra text.

Shape:
{"recommendations": [{
  "title": "Move the API server to a smaller instance",
  "service": "EC2",
  "potential_savings": 450,
  "recommendation_type": "right_sizing",
  "description": "one or two sentences: what to change and why it saves money",
  "implementation_effort": "medium",
  "risk_level": "low",
  "steps": ["first step", "second step", "third step"],
  "cloud_providers": ["AWS", "Azure", "GCP"]
}]}

Rules:
- 6 to 10 recommendations, each one different.
- service: copy a name exactly from the list of service costs.
- potential_savings: INR per month, above 0, never more than the cost of that service.
- recommendation_type is one of: open_source, free_tier, alternative_provider,
  right_sizing, reserved_instances, cost_effective_storage, optimization.
- At least one must be open_source or free_tier.
- implementation_effort and risk_level are low, medium or high.
- cloud_providers: where the advice can be used. AWS, Azure and GCP must each
  appear at least once in the whole list. Name the matching service of the other
  clouds in the description or steps. "Open Source" is also allowed.
- Do not suggest something the project already does."""


def analyze_costs(profile: dict[str, Any], billing: list[dict[str, Any]]) -> dict[str, Any]:
    """Pure arithmetic. No LLM here."""
    budget = profile["budget_inr_per_month"]
    totals: dict[str, float] = defaultdict(float)
    for record in billing:
        totals[record["service"]] += record["cost_inr"]
    # Most expensive service first.
    service_costs = {
        service: round(cost, 2)
        for service, cost in sorted(totals.items(), key=lambda item: -item[1])
    }
    total = round(sum(record["cost_inr"] for record in billing), 2)
    return {
        "total_monthly_cost": total,
        "budget": budget,
        "budget_variance": round(total - budget, 2),
        "service_costs": service_costs,
        "high_cost_services": {
            service: cost
            for service, cost in service_costs.items()
            if cost >= total * HIGH_COST_SHARE
        },
        "is_over_budget": total > budget,
    }


def build_report(
    profile: dict[str, Any], billing: list[dict[str, Any]], llm: LLMClient
) -> dict[str, Any]:
    analysis = analyze_costs(profile, billing)
    recommendations = _get_recommendations(profile, billing, analysis, llm)
    return {
        "project_name": profile["name"],
        "analysis": analysis,
        "recommendations": recommendations,
        "summary": _summarize(recommendations, analysis),
    }


def _get_recommendations(
    profile: dict[str, Any],
    billing: list[dict[str, Any]],
    analysis: dict[str, Any],
    llm: LLMClient,
) -> list[dict[str, Any]]:
    service_costs = analysis["service_costs"]
    usage = [
        {key: record[key] for key in ("provider", "service", "usage_type",
                                      "usage_quantity", "unit", "cost_inr", "desc")}
        for record in billing
    ]
    user_prompt = (
        f"Project profile:\n{json.dumps(profile, ensure_ascii=False)}\n\n"
        f"Monthly budget: {analysis['budget']} INR. "
        f"Current cost: {analysis['total_monthly_cost']} INR.\n"
        f"Service costs in INR:\n{json.dumps(service_costs, ensure_ascii=False)}\n\n"
        f"Bill:\n{json.dumps(usage, ensure_ascii=False)}"
    )

    def validate(data: Any) -> None:
        check_schema(data, RECOMMENDATIONS_SCHEMA)
        _check_recommendations(data["recommendations"], service_costs)

    items = llm.generate_json(SYSTEM_PROMPT, user_prompt, validate)["recommendations"]
    # The current cost comes from the bill, not from the LLM.
    return [
        {
            "title": item["title"],
            "service": item["service"],
            "current_cost": service_costs[item["service"]],
            **{key: value for key, value in item.items() if key not in ("title", "service")},
            "cloud_providers": [_normalize(name) for name in item["cloud_providers"]],
        }
        for item in items
    ]


def _check_recommendations(items: list[dict[str, Any]], service_costs: dict[str, float]) -> None:
    for item in items:
        service, savings = item["service"], item["potential_savings"]
        if service not in service_costs:
            raise InvalidLLMResponse(
                f"unknown service '{service}'; use one of: {', '.join(service_costs)}"
            )
        if savings > service_costs[service]:
            raise InvalidLLMResponse(
                f"'{item['title']}' saves {savings}, but {service} "
                f"costs only {service_costs[service]}"
            )
    clouds = {_normalize(name) for item in items for name in item["cloud_providers"]}
    if not REQUIRED_CLOUDS <= clouds:
        missing = ", ".join(sorted(REQUIRED_CLOUDS - clouds))
        raise InvalidLLMResponse(f"no recommendation covers: {missing}")
    if not any(item["recommendation_type"] in FREE_TYPES for item in items):
        raise InvalidLLMResponse("at least one recommendation must be open_source or free_tier")


def _normalize(provider: str) -> str:
    return PROVIDER_ALIASES.get(provider.strip().lower(), provider.strip())


def _summarize(items: list[dict[str, Any]], analysis: dict[str, Any]) -> dict[str, Any]:
    """Count only the best saving per service.

    Two tips for one service often overlap: a server you moved away from can't
    also be made smaller. Adding both would promise savings that don't exist.
    """
    total_cost = analysis["total_monthly_cost"]
    best_per_service: dict[str, float] = {}
    for item in items:
        service = item["service"]
        best_per_service[service] = max(
            best_per_service.get(service, 0), item["potential_savings"]
        )
    savings = round(sum(best_per_service.values()), 2)
    return {
        "total_potential_savings": savings,
        "savings_percentage": round(savings / total_cost * 100, 2),
        "recommendations_count": len(items),
        "high_impact_recommendations": sum(
            item["potential_savings"] >= total_cost * HIGH_IMPACT_SHARE for item in items
        ),
    }
