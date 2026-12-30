"""Menu for the cloud cost optimizer. Start with: python cost_optimizer.py"""

import sys
from typing import Any

from optimizer.billing_generator import PROVIDERS
from optimizer.config import load_config, load_env, output_dir
from optimizer.errors import OptimizerError
from optimizer.html_report import label, money, render_html
from optimizer.llm_client import LLMClient
from optimizer.pipeline import run_pipeline
from optimizer.storage import REPORT, Storage

MIN_DESCRIPTION_LENGTH = 30

MENU = """
=== AI Cloud Cost Optimizer ===
1. Enter new project description
2. Run Complete Cost Analysis
3. View Recommendations
4. Export Report (HTML)
5. Exit"""


def enter_description(store: Storage) -> None:
    print("\nDescribe the project: what it does, users, tech stack, monthly budget in INR.")
    print("Type END on its own line when done.\n")
    lines = []
    while (line := input()).strip().upper() != "END":
        lines.append(line)
    text = "\n".join(lines).strip()
    if len(text) < MIN_DESCRIPTION_LENGTH:
        raise OptimizerError("Too short. Nothing saved. Write at least one full sentence.")
    print(f"Saved to {store.save_description(text)}")


def run_analysis(store: Storage) -> None:
    store.load_description()  # Fail before asking questions if there is nothing to analyze.
    llm = LLMClient(load_config())
    print("\nCloud for the synthetic bill:")
    print("0. Decide from the description")
    for number, name in enumerate(PROVIDERS, start=1):
        print(f"{number}. {name}")
    choice = input("Choose [0]: ").strip() or "0"
    if choice not in {str(number) for number in range(len(PROVIDERS) + 1)}:
        raise OptimizerError("Not a valid choice.")
    provider = PROVIDERS[int(choice) - 1] if choice != "0" else None

    report = run_pipeline(store, llm, provider)
    print(f"\nDone. Files are in {store.folder}")
    print_summary(report)


def view_recommendations(store: Storage) -> None:
    report = store.load_report()
    print_summary(report)
    for number, item in enumerate(report["recommendations"], start=1):
        print(f"\n{number}. {item['title']}")
        print(f"   Service: {item['service']} ({label(item['recommendation_type'])})")
        print(f"   Saves up to {money(item['potential_savings'])} "
              f"of {money(item['current_cost'])} per month")
        print(f"   Effort: {item['implementation_effort']} | Risk: {item['risk_level']} | "
              f"Works on: {', '.join(item['cloud_providers'])}")
        print(f"   {item['description']}")
        for step_number, step in enumerate(item["steps"], start=1):
            print(f"     {step_number}) {step}")


def export_report(store: Storage) -> None:
    path = store.save_html(render_html(store.load_report()))
    print(f"HTML report: {path}")
    print(f"JSON report: {store.folder / REPORT}")


def print_summary(report: dict[str, Any]) -> None:
    analysis, summary = report["analysis"], report["summary"]
    status = "OVER" if analysis["is_over_budget"] else "within"
    print(f"\n--- {report['project_name']} ---")
    print(f"Cost:    {money(analysis['total_monthly_cost'])} per month")
    print(f"Budget:  {money(analysis['budget'])} ({status} budget, "
          f"difference {money(abs(analysis['budget_variance']))})")
    print(f"Savings: up to {money(summary['total_potential_savings'])} "
          f"({summary['savings_percentage']:.0f}%) "
          f"from {summary['recommendations_count']} recommendations")
    print("Cost by service:")
    for service, cost in analysis["service_costs"].items():
        print(f"  {service:<35} {money(cost):>15}")


ACTIONS = {
    "1": enter_description,
    "2": run_analysis,
    "3": view_recommendations,
    "4": export_report,
}


def main() -> None:
    # Old Windows consoles crash on characters like the rupee sign without this.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    load_env()
    store = Storage(output_dir())
    try:
        while True:
            print(MENU)
            choice = input("Choose: ").strip()
            if choice == "5":
                break
            action = ACTIONS.get(choice)
            if action is None:
                print("Type a number from 1 to 5.")
                continue
            try:
                action(store)
            except OptimizerError as error:
                print(f"\nERROR: {error}")
    except (KeyboardInterrupt, EOFError):
        print()
    print("Bye.")


if __name__ == "__main__":
    main()
