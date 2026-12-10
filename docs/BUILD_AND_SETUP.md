# Pehla Kadam support inbox: build and setup guide

The tool is one HTML file plus one Python script: regex rules tag known phrasings for free, and Claude Haiku 5.5 handles only what the rules cannot.

## What was used to build it

| Part | Built with | What it does |
| --- | --- | --- |
| Intent rules | Regex, same rules in JavaScript and Python | Tags the 40 known message templates into the 8 intents at $0 |
| LLM | Claude Haiku 5.5 (`claude-haiku-5-5`) via the Anthropic Messages API | Tags new phrasings the rules miss; rewrites base replies to fit each message |
| Reply module | Base replies per intent, problem type and language + code guardrails | Drafts policy-safe replies; rejects drafts that break a rule |
| UI | One HTML file, plain JavaScript, no install or server | Upload, review, edit intents, approve replies, dashboard, export |
| Command line | Python 3 + `anthropic` package | Reruns classification from a terminal (`pipeline.py`) |
| Label cache | Browser storage (UI), `label_cache.json` (CLI) | Messages seen before are not sent to the LLM again |
| Testing | Playwright + headless Chrome | 230 test messages, 11 deliberately bad drafts, Python vs browser parity |
| Built with | Claude (Anthropic) as the AI coding assistant | Design, code and tests |

## Architecture

A message stops at the first step that can tag it, so the LLM is paid for only when the free steps fail.

![Pipeline architecture](architecture.png)

On the 200 task messages the regex rules tagged all 200, so classification cost $0; Haiku was used only to draft replies. On 20 reworded test messages the rules tagged 8 and Haiku tagged the other 12. Every draft passes the code guardrails before a person approves it.

## How to run it

### App (recommended)

1. Download or clone this repo.
2. Open `support_inbox.html` in Chrome, Edge or Firefox (or run `open_ui.sh` / `open_ui.bat`).
3. Paste an Anthropic API key in the top bar. It stays in that browser tab and is sent only to api.anthropic.com. Without a key, the rules still tag messages and replies come from the base templates.
4. Pick a model (default Claude Haiku 5.5). If a run fails with a model error, click **List my models** and pick one your key can use. Optional: enter the INR per USD rate.
5. Drop a CSV on the upload box (`message_id`, `message`; `received_at` optional).
6. Click **Run pipeline**. Check the table; fix any intent with its dropdown; use the filters and search.
7. Tick the messages to reply to and click **Draft replies for selected**.
8. Click a row to open the reply pane: edit, **Regenerate** or **Approve**.
9. Click **Submission CSV** to export `message_id, intent, draft_reply` (replies only on approved rows).

### Models

| Model | API model ID | Input / output, $ per 1M tokens |
| --- | --- | --- |
| Claude Haiku 5.5 (default) | `claude-haiku-5-5` | 0.10 / 0.50 |
| Claude Haiku 4.5 | `claude-haiku-4-5` | 1 / 5 |
| Claude Sonnet 5.5 | `claude-sonnet-5-5` | 2 / 10 |
| Claude Sonnet 4.6 | `claude-sonnet-4-6` | 3 / 15 |

Prices: Anthropic list prices checked 10 Dec 2026 ([models overview](https://platform.claude.com/docs/en/models/overview)). Cache prices are verified for Haiku 5.5 only and estimated for the others.

### Command line

1. Run `./setup.sh` (macOS/Linux) or `setup.bat` (Windows) once.
2. `export ANTHROPIC_API_KEY=sk-ant-...` (Windows: `set ANTHROPIC_API_KEY=sk-ant-...`).
3. `./run_cli.sh input/support_messages_200.csv` (Windows: `run_cli.bat input\support_messages_200.csv`).
4. Add `--validate` to compare rules with the LLM, `--no-llm` for rules only, `--model <id>` to change model.
5. Results: `out/results.csv`; token and cost log: `out/results.usage.json`.

The command line tags intents only; reply drafting is in the app. The Windows `.bat` scripts were not tested.

## Repo contents

| File | What it is |
| --- | --- |
| `support_inbox.html` | The full app: rules, LLM calls, reply module, guardrails, dashboard, exports |
| `pipeline.py` | Command-line classifier with the same rules as the app |
| `prompts/classify_system.txt` | The classification prompt (also embedded in the app) |
| `requirements.txt` | Python dependency: `anthropic` |
| `setup.sh` / `setup.bat` | One-time command-line setup |
| `run_cli.sh` / `run_cli.bat` | Runs `pipeline.py` on a CSV |
| `open_ui.sh` / `open_ui.bat` | Opens the app in the default browser |
| `input/` | The 200 task messages and two test sets with expected intents |
| `out/` | Command-line output |
| `docs/` | This guide and the architecture diagram |

The reply prompt, base replies and guardrails are in `support_inbox.html` (`REPLY_PROMPT`, `BASE`, `NEED`, `BAN`). The intent rules (`TEMPLATES`) are in both `support_inbox.html` and `pipeline.py`: a rule change has to be made in both.
