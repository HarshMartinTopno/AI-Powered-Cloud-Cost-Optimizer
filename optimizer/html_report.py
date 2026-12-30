"""Turns the report into one self-contained HTML page."""

from html import escape
from typing import Any

STYLE = """
body { font: 16px/1.5 system-ui, sans-serif; max-width: 960px; margin: 2rem auto;
       padding: 0 1rem; color: #1c2430; background: #fff; }
h1 { margin-bottom: 0; } h2 { margin-top: 2.5rem; }
.note { color: #5a6675; }
.tiles { display: flex; flex-wrap: wrap; gap: 1rem; margin-top: 1.5rem; }
.tile { flex: 1 1 180px; border: 1px solid #d5dbe3; border-radius: 6px; padding: 1rem; }
.tile b { display: block; font-size: 1.4rem; }
.over { color: #b3261e; } .under { color: #1b6e3c; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; padding: .5rem; border-bottom: 1px solid #d5dbe3; }
.num { text-align: right; white-space: nowrap; }
.track { width: 40%; } .bar { background: #2f6fb3; height: 14px; border-radius: 2px; }
.rec { border-top: 1px solid #d5dbe3; padding: 1rem 0; break-inside: avoid; }
.rec h3 { margin: 0; }
"""


def money(amount: float) -> str:
    return f"INR {amount:,.0f}"


def label(value: str) -> str:
    return value.replace("_", " ")


def render_html(report: dict[str, Any]) -> str:
    """Every text from the LLM goes through escape(), so it can't inject HTML."""
    analysis, summary = report["analysis"], report["summary"]
    over = analysis["is_over_budget"]
    variance = money(abs(analysis["budget_variance"]))
    highest = max(analysis["service_costs"].values())

    services = "".join(
        f"<tr><td>{escape(name)}</td><td class='num'>{money(cost)}</td>"
        f"<td class='track'><div class='bar' style='width:{cost / highest * 100:.1f}%'>"
        "</div></td></tr>"
        for name, cost in analysis["service_costs"].items()
    )
    recommendations = "".join(
        _recommendation(number, item)
        for number, item in enumerate(report["recommendations"], start=1)
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cost report: {escape(report["project_name"])}</title>
<style>{STYLE}</style>
</head>
<body>
<h1>{escape(report["project_name"])}</h1>
<p class="note">Cloud cost report. The bill is synthetic and savings are LLM estimates.</p>
<div class="tiles">
<div class="tile">Monthly cost<b>{money(analysis["total_monthly_cost"])}</b></div>
<div class="tile">Budget<b>{money(analysis["budget"])}</b></div>
<div class="tile">{"Over" if over else "Under"} budget by
<b class="{"over" if over else "under"}">{variance}</b></div>
<div class="tile">Possible savings<b>{money(summary["total_potential_savings"])}
({summary["savings_percentage"]:.0f}%)</b></div>
</div>
<h2>Cost by service</h2>
<table><tr><th>Service</th><th class="num">Cost</th><th></th></tr>{services}</table>
<h2>Recommendations</h2>
<p class="note">Possible savings count only the best tip per service, because tips for
one service can overlap.</p>
{recommendations}
</body>
</html>
"""


def _recommendation(number: int, item: dict[str, Any]) -> str:
    steps = "".join(f"<li>{escape(step)}</li>" for step in item["steps"])
    return f"""<div class="rec">
<h3>{number}. {escape(item["title"])}</h3>
<p class="note">{escape(item["service"])} | {escape(label(item["recommendation_type"]))} |
saves up to {money(item["potential_savings"])} of {money(item["current_cost"])} |
effort: {escape(item["implementation_effort"])} | risk: {escape(item["risk_level"])} |
{escape(", ".join(item["cloud_providers"]))}</p>
<p>{escape(item["description"])}</p>
<ol>{steps}</ol>
</div>"""
