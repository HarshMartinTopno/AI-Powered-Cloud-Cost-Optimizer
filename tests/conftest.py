"""A small fake LLM server, so the tests need no API key and no internet.

All answers below are hand-written test data, not real LLM output.
"""

import copy
import json
import sys
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from optimizer.config import Config
from optimizer.llm_client import LLMClient

PROFILE = {
    "name": "Food Delivery App",
    "budget_inr_per_month": 50000,
    "description": "Food delivery app for 10,000 users per month.",
    "tech_stack": {"backend": "Node.js", "database": "PostgreSQL"},
    "non_functional_requirements": ["scalability"],
}

# (service, category, cost): the total is 52,000.
SERVICES = [("EC2", "compute", 9000), ("RDS", "database", 6000), ("S3", "storage", 2000),
            ("CloudFront", "networking", 5000), ("CloudWatch", "monitoring", 1000),
            ("Load Balancer", "networking", 3000)]


def make_billing() -> dict:
    return {"records": [
        {"month": date.today().strftime("%Y-%m"), "provider": "AWS", "service": service,
         "category": category, "resource_id": f"res-{number}", "region": "ap-south-1",
         "usage_type": "on-demand", "usage_quantity": 720, "unit": "hours",
         "cost_inr": cost, "desc": "test record"}
        for number, (service, category, cost) in enumerate(SERVICES * 2)
    ]}


def make_recommendations() -> dict:
    def item(title, service, savings, kind, clouds):
        return {"title": title, "service": service, "potential_savings": savings,
                "recommendation_type": kind, "description": "Why it helps.",
                "implementation_effort": "medium", "risk_level": "low",
                "steps": ["Check usage", "Make the change"], "cloud_providers": clouds}

    return {"recommendations": [
        item("Smaller servers", "EC2", 6000, "right_sizing", ["AWS", "Microsoft Azure"]),
        item("Reserved servers", "EC2", 5000, "reserved_instances", ["AWS"]),
        item("Self-host PostgreSQL", "RDS", 4000, "open_source", ["Open Source"]),
        item("Move old images", "S3", 1500, "cost_effective_storage", ["Google Cloud"]),
        item("Cache more", "CloudFront", 2000, "optimization", ["AWS"]),
        item("Use Prometheus", "CloudWatch", 1000, "open_source", ["Open Source"]),
    ]}


class FakeLLM:
    """Hands out queued replies in order and records every request."""

    def __init__(self):
        self.replies, self.requests = [], []

    def add(self, content, status=200, headers=None, finish_reason="stop"):
        text = content if isinstance(content, str) else json.dumps(content)
        body = {"choices": [{"message": {"content": text}, "finish_reason": finish_reason}]}
        self.replies.append((status, headers or {}, body))

    def add_full_run(self):
        self.add(copy.deepcopy(PROFILE))
        self.add(make_billing())
        self.add(make_recommendations())


@pytest.fixture
def fake_llm():
    fake = FakeLLM()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            fake.requests.append(json.loads(self.rfile.read(length)))
            status, headers, body = fake.replies.pop(0)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    fake.url = f"http://127.0.0.1:{server.server_port}"
    yield fake
    server.shutdown()
    server.server_close()


@pytest.fixture
def llm(fake_llm):
    return LLMClient(Config(base_url=fake_llm.url, model="fake", api_key="fake"))
