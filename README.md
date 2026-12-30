# AI-Powered Cloud Cost Optimizer

Describe a project in plain English. The tool uses an LLM to write a project
profile, make a realistic synthetic cloud bill, and suggest ways to cut the cost
across AWS, Azure, GCP and open-source tools.

It runs in the terminal on Windows, macOS and Linux.

## How it works

| Step | Input | Output | Who does the work |
| --- | --- | --- | --- |
| 1. Profile | `project_description.txt` | `project_profile.json` | LLM |
| 2. Bill | `project_profile.json` | `mock_billing.json` (12 to 20 records) | LLM |
| 3. Report | profile and bill | `cost_optimization_report.json` | Python does the sums, the LLM writes 6 to 10 recommendations |

Every LLM answer must be pure JSON and pass a JSON Schema plus extra checks.
A bad answer goes back to the LLM with the exact reason and stricter
instructions. After 3 bad answers the run stops with a clear error and saves nothing.

## Setup

You need Python 3.10 or newer.

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
```

macOS or Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

Then open `.env` and fill in one LLM service:

| Service | Cost | What you need |
| --- | --- | --- |
| Groq | Free plan with limits | Key from <https://console.groq.com/keys> |
| Hugging Face | Paid credits | Token with the "Make calls to Inference Providers" permission |
| Ollama | Free, runs on your computer | Install Ollama, then `ollama pull llama3.1` |

All three use the same request format, so only `.env` changes. `.env` is in
`.gitignore`. Never commit it.

## Run

Windows: `.venv\Scripts\python cost_optimizer.py`

macOS or Linux: `.venv/bin/python cost_optimizer.py`

```text
=== AI Cloud Cost Optimizer ===
1. Enter new project description
2. Run Complete Cost Analysis
3. View Recommendations
4. Export Report (HTML)
5. Exit
```

1. Choose 1. Type or paste the description. Type `END` on its own line.
2. Choose 2. Pick a cloud for the bill, or press Enter to let the LLM decide.
3. Choose 3 to read the recommendations.
4. Choose 4 to make an HTML report you can open in a browser.

All files go to the `output/` folder. A new description deletes the old results,
so files from two projects never mix.

### Example input

```text
We are building a food delivery app for 10,000 users per month.
Budget: ₹50,000 per month.
Tech stack: Node.js backend, PostgreSQL database, object storage for images,
monitoring, and basic analytics.
Non-functional requirements: scalability, cost efficiency, uptime monitoring.
```

Sample files are in [`samples/`](samples/).

## Report fields

- `budget_variance`: cost minus budget. Above 0 means over budget.
- `high_cost_services`: services that take 25% or more of the bill.
- `high_impact_recommendations`: tips that save 10% or more of the bill.
- `total_potential_savings`: the best tip per service, added up. Two tips for one
  service often overlap, so adding both would promise too much.

## Code layout

```text
cost_optimizer.py          menu
optimizer/
  pipeline.py              runs the 3 steps, then saves the files
  profile_extractor.py     step 1
  billing_generator.py     step 2
  cost_analyzer.py         step 3
  llm_client.py            HTTP call, strict JSON parsing, retries
  schemas.py               JSON Schemas
  storage.py               reads and writes files
  html_report.py           HTML export
  config.py                reads .env
  errors.py                error types
tests/                     run against a fake LLM server, no key needed
samples/                   example input and output
```

## Tests

```text
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

On macOS or Linux, use `.venv/bin/python`.

## Limits

- The bill is synthetic. The prices are the LLM's guesses, not real cloud prices.
- Savings are LLM estimates. The code checks that they are possible, not that they are true.
- Only budgets in INR are supported.

## Problems

| Message | Fix |
| --- | --- |
| `LLM_API_KEY is not set` | Copy `.env.example` to `.env` and paste your key |
| `Service busy (HTTP 429)` | The tool waits and tries again by itself |
| `Rate limit reached` | Wait a minute. If it stays, the daily limit is used up |
| `No valid answer in 3 attempts` | Run again, or use a bigger model |
| `The account has no credits left` | Buy credits or use Groq or Ollama |

## Tools Used

- Python, [requests](https://pypi.org/project/requests/),
  [python-dotenv](https://pypi.org/project/python-dotenv/),
  [jsonschema](https://pypi.org/project/jsonschema/), [pytest](https://pypi.org/project/pytest/)
- AI assistance: Claude (Anthropic) helped with the code, tests and this README.
- The LLM set in `.env` writes the profile, bill and recommendations at run time.
