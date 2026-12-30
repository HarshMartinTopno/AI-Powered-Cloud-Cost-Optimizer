import json

import pytest
from conftest import PROFILE, make_billing, make_recommendations

import cost_optimizer
from optimizer import config, llm_client
from optimizer.billing_generator import generate_billing
from optimizer.cost_analyzer import analyze_costs, build_report
from optimizer.errors import (
    ConfigError,
    InvalidLLMResponse,
    LLMRequestError,
    OptimizerError,
)
from optimizer.html_report import render_html
from optimizer.llm_client import parse_strict_json
from optimizer.profile_extractor import extract_profile
from optimizer.storage import Storage

BILLING = make_billing()["records"]


# --- LLM client ---

@pytest.mark.parametrize("text", ["```json\n{}\n```", 'Sure! {"a": 1}', '{"a": NaN}', "{'a': 1}"])
def test_only_pure_json_is_accepted(text):
    with pytest.raises(InvalidLLMResponse):
        parse_strict_json(text)


def test_retry_tells_the_model_what_was_wrong(fake_llm, llm):
    fake_llm.add("```json\n{}\n```")
    fake_llm.add(PROFILE)
    assert extract_profile("some app", llm) == PROFILE
    assert "REJECTED" in fake_llm.requests[1]["messages"][1]["content"]


def test_gives_up_after_max_attempts(fake_llm, llm):
    for _ in range(3):
        fake_llm.add("not json")
    with pytest.raises(InvalidLLMResponse, match="3 attempts"):
        extract_profile("some app", llm)


def test_cut_off_answer_is_retried(fake_llm, llm):
    fake_llm.add(PROFILE, finish_reason="length")
    fake_llm.add(PROFILE)
    assert extract_profile("some app", llm) == PROFILE


def test_works_with_models_that_refuse_json_mode(fake_llm, llm):
    fake_llm.add("", status=400)
    fake_llm.add(PROFILE)
    assert extract_profile("some app", llm) == PROFILE
    assert "response_format" in fake_llm.requests[0]
    assert "response_format" not in fake_llm.requests[1]


def test_waits_when_rate_limited(fake_llm, llm, monkeypatch):
    waits = []
    monkeypatch.setattr(llm_client.time, "sleep", waits.append)
    fake_llm.add("", status=429, headers={"Retry-After": "7"})
    fake_llm.add(PROFILE)
    extract_profile("some app", llm)
    assert waits == [7]


def test_wrong_key_fails_at_once(fake_llm, llm):
    fake_llm.add("", status=401)
    with pytest.raises(LLMRequestError, match="LLM_API_KEY"):
        extract_profile("some app", llm)
    assert len(fake_llm.requests) == 1


# --- Step 1: profile ---

def test_missing_budget_is_a_clear_error(fake_llm, llm):
    fake_llm.add({**PROFILE, "budget_inr_per_month": None})
    with pytest.raises(OptimizerError, match="No monthly budget"):
        extract_profile("some app", llm)
    assert len(fake_llm.requests) == 1


# --- Step 2: billing ---

def _too_few(records): del records[11:]
def _too_expensive(records): records[0]["cost_inr"] = 90000
def _wrong_month(records): records[0]["month"] = "2001-01"
def _text_cost(records): records[0]["cost_inr"] = "900"
def _wrong_provider(records): records[0]["provider"] = "GCP"
def _no_storage(records):
    for record in records:
        if record["category"] == "storage":
            record["category"] = "compute"


@pytest.mark.parametrize("damage", [_too_few, _too_expensive, _wrong_month, _text_cost,
                                    _wrong_provider, _no_storage])
def test_bad_billing_is_rejected(fake_llm, llm, damage):
    bad = make_billing()
    damage(bad["records"])
    fake_llm.add(bad)
    fake_llm.add(make_billing())
    assert generate_billing(PROFILE, llm, "AWS") == BILLING
    assert len(fake_llm.requests) == 2


# --- Step 3: analysis and recommendations ---

def test_analysis_numbers():
    analysis = analyze_costs(PROFILE, BILLING)
    assert analysis["total_monthly_cost"] == 52000
    assert analysis["budget_variance"] == 2000
    assert analysis["is_over_budget"] is True
    assert analysis["service_costs"]["EC2"] == 18000
    assert analysis["high_cost_services"] == {"EC2": 18000}


def test_total_savings_count_each_service_once(fake_llm, llm):
    fake_llm.add(make_recommendations())
    report = build_report(PROFILE, BILLING, llm)
    # EC2 has two tips (6000 and 5000). Only the bigger one counts.
    assert report["summary"] == {
        "total_potential_savings": 14500,
        "savings_percentage": 27.88,
        "recommendations_count": 6,
        "high_impact_recommendations": 1,
    }
    first = report["recommendations"][0]
    assert first["current_cost"] == 18000
    assert first["cloud_providers"] == ["AWS", "Azure"]


def _unknown_service(items): items[0]["service"] = "Lambda"
def _saves_too_much(items): items[0]["potential_savings"] = 18001
def _no_gcp(items): items[3]["cloud_providers"] = ["AWS"]
def _too_few_items(items): del items[5:]
def _nothing_free(items):
    for item in items:
        item["recommendation_type"] = "optimization"


@pytest.mark.parametrize("damage", [_unknown_service, _saves_too_much, _no_gcp,
                                    _too_few_items, _nothing_free])
def test_bad_recommendations_are_rejected(fake_llm, llm, damage):
    bad = make_recommendations()
    damage(bad["recommendations"])
    fake_llm.add(bad)
    fake_llm.add(make_recommendations())
    build_report(PROFILE, BILLING, llm)
    assert len(fake_llm.requests) == 2


def test_html_escapes_llm_text(fake_llm, llm):
    evil = make_recommendations()
    evil["recommendations"][0]["title"] = "<script>alert(1)</script>"
    fake_llm.add(evil)
    html = render_html(build_report(PROFILE, BILLING, llm))
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


# --- Whole program ---

def run_menu(monkeypatch, *answers):
    replies = iter(answers)
    monkeypatch.setattr("builtins.input", lambda *_: next(replies))
    cost_optimizer.main()


@pytest.fixture
def environment(fake_llm, tmp_path, monkeypatch):
    monkeypatch.setattr(cost_optimizer, "load_env", lambda: None)
    monkeypatch.setenv("LLM_BASE_URL", fake_llm.url)
    monkeypatch.setenv("LLM_MODEL", "fake")
    monkeypatch.setenv("LLM_API_KEY", "fake")
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))
    return tmp_path / "out"


DESCRIBE = ("1", "A food delivery app for 10,000 users.", "", "Budget: ₹50,000 a month.", "END")


def test_full_menu_flow(fake_llm, environment, monkeypatch, capsys):
    fake_llm.add_full_run()
    run_menu(monkeypatch, *DESCRIBE, "2", "1", "3", "4", "5")
    assert {path.name for path in environment.iterdir()} == {
        "project_description.txt", "project_profile.json", "mock_billing.json",
        "cost_optimization_report.json", "cost_optimization_report.html"}
    assert len(json.loads((environment / "mock_billing.json").read_text("utf-8"))) == 12
    printed = capsys.readouterr().out
    assert "ERROR" not in printed
    assert "Smaller servers" in printed


def test_failed_run_saves_nothing_and_menu_survives(fake_llm, environment, monkeypatch, capsys):
    fake_llm.add(PROFILE)
    for _ in range(3):
        fake_llm.add("broken")
    run_menu(monkeypatch, *DESCRIBE, "2", "1", "3", "5")
    assert [path.name for path in environment.iterdir()] == ["project_description.txt"]
    printed = capsys.readouterr().out
    assert "no valid answer in 3 attempts" in printed
    assert "No report yet" in printed
    assert printed.endswith("Bye.\n")


def test_new_description_removes_old_results(tmp_path):
    store = Storage(tmp_path)
    store.save_json("cost_optimization_report.json", {})
    store.save_description("A new project")
    with pytest.raises(OptimizerError, match="No report yet"):
        store.load_report()


def test_placeholder_key_is_refused(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://x")
    monkeypatch.setenv("LLM_MODEL", "x")
    monkeypatch.setenv("LLM_API_KEY", "paste_your_key_here")
    with pytest.raises(ConfigError, match="LLM_API_KEY"):
        config.load_config()
