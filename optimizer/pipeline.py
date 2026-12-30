"""Runs the three steps in order."""

from typing import Any

from . import storage
from .billing_generator import generate_billing
from .cost_analyzer import build_report
from .llm_client import LLMClient
from .profile_extractor import extract_profile
from .storage import Storage


def run_pipeline(store: Storage, llm: LLMClient, provider: str | None = None) -> dict[str, Any]:
    """Create all three JSON files.

    They are saved together at the end, so a failed run never leaves files
    from two different runs next to each other.
    """
    description = store.load_description()

    print("[1/3] Extracting the project profile...")
    profile = extract_profile(description, llm)
    print("[2/3] Generating the synthetic bill...")
    billing = generate_billing(profile, llm, provider)
    print("[3/3] Analyzing costs and writing recommendations...")
    report = build_report(profile, billing, llm)

    store.save_json(storage.PROFILE, profile)
    store.save_json(storage.BILLING, billing)
    store.save_json(storage.REPORT, report)
    return report
