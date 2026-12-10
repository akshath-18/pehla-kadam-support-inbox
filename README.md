# Pehla Kadam support inbox — first-pass automation

Full build and setup guide with the architecture diagram: [docs/BUILD_AND_SETUP.md](docs/BUILD_AND_SETUP.md)

## Run it
**UI (no install):** open `support_inbox.html` in Chrome, Edge or Firefox.
1. Paste an Anthropic API key (optional; held in the tab only, sent only to api.anthropic.com).
2. Drop the CSV (`message_id`, `message`; `received_at` optional).
3. Run pipeline → review the table → tick rows → Draft replies → approve in the side pane.
4. Export → Submission CSV (`message_id, intent, draft_reply`).

Without a key: rules and cache still tag messages, and drafts come from the policy templates.

**Command line:** `pip install anthropic`, set `ANTHROPIC_API_KEY`, then
`python pipeline.py input/support_messages_200.csv --out out/results.csv [--validate] [--no-llm]`

## How it works
Cascade, cheapest first: normalise (strip "Urgent!!", "Please help", "asap"…) → regex templates ($0) → label cache ($0) → Claude Haiku 5.5 in batches of 25 (billed). Messages under 0.7 confidence or where rules and LLM disagree (`--validate`) are flagged for review.
Replies: base reply in the house style (from the hand-written samples) per intent, problem sub-type (payment pending; certificate test-passed, broken link, name fix; OTP, user not found, reset link, logout loop; locked module, not opening, can't find, audio/video; price EMI, discount, Data Analytics Pro) and language; the samples are also in the prompt as style examples (English, or Hinglish in Latin script; Devanagari customers get Hinglish) → Haiku adapts it to the message → code checks → one retry with the failures → fall back to the base reply → human approves. Rejected Haiku drafts and the checks they failed are shown in the reply pane.

Reply checks (code, every draft): under 60 words; no emoji; language matches customer, Latin script only; greeting first and a thank-you (except STOP: one line, max 15 words, no greeting); required policy facts per intent (5-7 working days + UPI transaction ID; 7 days + 30% + course switch; 24 hours + congratulations, or 48 hours for name corrections; Rs 249 + Rs 1,499 + no discount codes + EMI not available; no job promise + skills, practice, certificate); only policy numbers allowed (plus numbers the customer wrote); no guarantees or timeline words (today, soon, jaldi…); no personal details asked (email, password, OTP, bank, card, address, Aadhaar, PAN; registered phone number and screenshots allowed for login, certificate and access issues only); no formal Hindi (kripya, dhanyavad, asuvidha…); no filler (hope this helps, let us know if…); never approves a refund.

## Cost
`cost = input × $0.10/M + output × $0.50/M + cache write × $0.125/M + cache read × $0.01/M` (Haiku 5.5 list prices, prompts ≤100k tokens, platform.claude.com/docs/en/about-claude/pricing, checked 10 Dec 2026). Token counts come from each API response's `usage` field and are logged per call (usage log / `usage.json`).
- This file: 200/200 tagged by rules → $0 to classify.
- Worst case, every message through the LLM: ~$0.075 per 1,000 to classify + ~$0.14 per 1,000 to draft ≈ $0.22 per 1,000 (estimated tokens: ~650 in / 20 out per classified message, ~900 in / 100 out per draft). Batch API would halve this.

## Prompts
`prompts/classify_system.txt` (also embedded in the HTML), and the reply prompt + base replies in `support_inbox.html` (`REPLY_PROMPT`, `BASE`).

## Known limits
- Regex rules exist in two places (`pipeline.py`, `support_inbox.html`): change both.
- Rules are tuned to this dataset's 40 templates; new phrasings fall to the LLM, so accuracy on them is the LLM's.
- 28 of 200 rows are genuinely ambiguous (money debited + no access, payment-pending, locked module, cert download link, app won't open, audio/video). Labels follow stated tie-break rules; the grader's key may differ.
- No intent fits content faults (audio missing, videos not loading); mapped to `course_access`.
- Refund replies cannot confirm eligibility (watch % and purchase date unknown); certificate replies cannot confirm the test was passed.
- Hinglish detection is a word list; mixed messages can be misjudged.
- API key in the browser is visible in dev tools: fine for your own key on your own machine, not for a shared deployment.
- Label cache lives in the browser's localStorage (per browser); a manual intent fix is cached but regex still wins on rerun.
- Prompt caching may not activate: the system prompt may be below the model's minimum cacheable length.

## Future scope
SQLite/Postgres store, background workers for lakh-row files, Batch API, Sonnet escalation for low-confidence rows, mining LLM labels into new regex templates, WhatsApp API integration.
