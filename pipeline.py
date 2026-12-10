"""Pehla Kadam support inbox - classification pipeline (basic version).

Cascade: normalise -> regex templates ($0) -> label cache ($0) -> Claude Haiku (billed).

Usage:
  python pipeline.py input.csv --out results.csv            # regex + cache, LLM for misses
  python pipeline.py input.csv --validate                    # also send EVERY message to the LLM and compare
  python pipeline.py input.csv --no-llm                      # rules only, misses stay 'unclassified'
API key: env var ANTHROPIC_API_KEY (or pass api_key= when importing).
"""
import argparse, csv, hashlib, json, os, re, sys, time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
INTENTS = ["payment_failed", "refund_request", "certificate_not_received", "login_issue",
           "course_access", "price_question", "job_guarantee_question", "stop_messages"]

# USD per 1M tokens. Source: platform.claude.com/docs/en/about-claude/pricing (checked 2026-12-10).
# Add other models here before using them; unknown models report cost as None.
PRICES = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_write": 0.125, "cache_read": 0.01},
    # Input/output from platform.claude.com/docs/en/models/overview (checked 2026-12-10);
    # cache prices below are estimates at 1.25x / 0.1x of input (the ratio Haiku 5.5 uses).
    "claude-haiku-4-5": {"input": 1.0, "output": 5.0, "cache_write": 1.25, "cache_read": 0.10},
    "claude-sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_write": 2.5, "cache_read": 0.20},
    "claude-sonnet-4-6": {"input": 3.0, "output": 15.0, "cache_write": 3.75, "cache_read": 0.30},
}
DEFAULT_MODEL = "claude-haiku-5-5"
CONF_THRESHOLD = 0.7
LLM_BATCH = 25  # messages per API call

# ---------- 1. Normalise ----------
PREFIX = re.compile(r"^(?:(?:urgent|please help|pls reply|please reply|hello sir|hello|hi|hey|sir|madam|"
                    r"bhai|bro|dear team|team)\b[\s,.!:]*)+", re.I)
SUFFIX = re.compile(r"(?:[\s,.!?]*\b(?:asap|thanks|thank you|thanku|pls|plz|please|urgent)\b|[\s!?.]+)+$", re.I)

def normalise(text: str) -> str:
    s = (text or "").strip().lower()
    s = re.sub(r"\s+", " ", s)
    s = PREFIX.sub("", s).strip()
    s = SUFFIX.sub("", s).strip()
    return s

def key(norm: str) -> str:
    return hashlib.sha1(norm.encode()).hexdigest()[:12]

HINGLISH = re.compile(r"\b(hai|hain|kya|nahi|nahin|kab|chahiye|kiya|ka|ke|ki|ho|gaya|milega|milegi|mat|bhejo|baar|raha|rahi|aa|liye|wale|kyun|dilwaoge|paisa|kat|mera|meri|karo|karte|jata|khul|pehle|liya|galti|se|pe|kitne|itna|band|kar|aur|bhi|phir|apna|apne|aap|aapko|aapki|hum|humare|karenge|karke|dijiye|kijiye|lijiye|kariye|mein|kaunsa|batao|bata|dobara|agar|warna|wala|toh)\b", re.I)

def language(text: str) -> str:
    """Hindi = Devanagari script; Hinglish = Hindi words in Latin script (word list); else English."""
    if re.search(r"[\u0900-\u097F]", text or ""): return "Hindi"
    return "Hinglish" if HINGLISH.search(normalise(text)) else "English"

# ---------- 2. Regex templates ----------
# Order matters: first match wins. Order encodes the tie-break rules in prompts/classify_system.txt.
TEMPLATES = [
    ("stop_messages", "T_stop", r"^stop$|stop sending|mat bhejo|remove my number|unsubscribe"),
    ("job_guarantee_question", "T_job", r"job guarantee|placement guarantee|internship|job milegi|companies call"),
    ("payment_failed", "T_pay", r"payment failed|transaction failed|paisa kat gaya|amount deducted|debited|payment pending"),
    ("refund_request", "T_refund", r"refund|cancel my order|return my money"),
    ("certificate_not_received", "T_cert", r"certificate.*(?:kab|nahi|never|not|link|missing|didn|where)|(?:where|kab|nahi).*certificate"),
    ("login_issue", "T_login", r"otp|login|log in|user not found|forgot password|reset email|logout"),
    ("course_access", "T_access", r"\blocked\b|course khul nahi|purchased course|audio missing|videos? (?:are )?not loading"),
    ("price_question", "T_price", r"price|discount|mehenga|\bemi\b|kitne ka|cost"),
]
COMPILED = [(i, t, re.compile(p)) for i, t, p in TEMPLATES]

def regex_classify(norm: str):
    for intent, tid, pat in COMPILED:
        if pat.search(norm):
            return intent, tid
    return None, None

# ---------- 3. Label cache (JSON file) ----------
class LabelCache:
    def __init__(self, path):
        self.path = Path(path)
        self.data = json.loads(self.path.read_text()) if self.path.exists() else {}
    def get(self, k): return self.data.get(k)
    def put(self, k, norm, intent, conf):
        self.data[k] = {"normalised": norm, "intent": intent, "confidence": conf}
    def save(self): self.path.write_text(json.dumps(self.data, indent=1, ensure_ascii=False))

# ---------- 4. LLM ----------
class Usage:
    def __init__(self): self.calls = []
    def log(self, model, step, u):
        p = PRICES.get(model)
        inp, out = u.input_tokens, u.output_tokens
        cw = getattr(u, "cache_creation_input_tokens", 0) or 0
        cr = getattr(u, "cache_read_input_tokens", 0) or 0
        cost = None if not p else (inp * p["input"] + out * p["output"] + cw * p["cache_write"] + cr * p["cache_read"]) / 1e6
        self.calls.append({"step": step, "model": model, "input": inp, "output": out,
                           "cache_write": cw, "cache_read": cr, "cost_usd": cost})
    def total(self):
        costs = [c["cost_usd"] for c in self.calls]
        return None if any(c is None for c in costs) else sum(costs)

def llm_classify(items, model, api_key, usage, step="classify"):
    """items: list of (id, text). Returns {id: (intent, confidence)}."""
    import anthropic
    client = anthropic.Anthropic(api_key=api_key)
    system = (HERE / "prompts" / "classify_system.txt").read_text()
    out = {}
    for i in range(0, len(items), LLM_BATCH):
        chunk = items[i:i + LLM_BATCH]
        payload = json.dumps([{"id": k, "text": t} for k, t in chunk], ensure_ascii=False)
        for attempt in range(3):
            try:
                r = client.messages.create(
                    model=model, max_tokens=40 * len(chunk) + 100,
                    system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                    messages=[{"role": "user", "content": payload}])
                usage.log(model, step, r.usage)
                raw = r.content[0].text.strip()
                raw = raw[raw.find("["): raw.rfind("]") + 1]
                for o in json.loads(raw):
                    intent = o.get("intent")
                    out[str(o["id"])] = (intent if intent in INTENTS else None, float(o.get("confidence", 0)))
                break
            except Exception as e:
                if attempt == 2:
                    print(f"LLM batch failed: {e}", file=sys.stderr)
                time.sleep(2 ** attempt)
    return out

# ---------- 5. Pipeline ----------
def run(rows, model=DEFAULT_MODEL, api_key=None, use_llm=True, validate=False, cache_path=HERE / "label_cache.json"):
    cache, usage = LabelCache(cache_path), Usage()
    results, pending = [], {}
    for r in rows:
        norm = normalise(r["message"])
        k = key(norm)
        res = {**r, "language": language(r["message"]), "normalised": norm, "key": k, "template_id": "", "intent": "",
               "source": "", "confidence": "", "flag": ""}
        intent, tid = regex_classify(norm)
        if intent:
            res.update(intent=intent, template_id=tid, source="regex", confidence=1.0)
        elif (c := cache.get(k)):
            res.update(intent=c["intent"], source="cache", confidence=c["confidence"])
        else:
            pending[k] = norm  # dedupe: one LLM call per unique normalised text
        results.append(res)

    api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
    llm = {}
    if use_llm and api_key:
        to_send = dict(pending)
        if validate:
            to_send.update({x["key"]: x["normalised"] for x in results})
        if to_send:
            llm = llm_classify(list(to_send.items()), model, api_key, usage)
    for res in results:
        got = llm.get(res["key"])
        if res["source"] == "" :
            if got and got[0]:
                res.update(intent=got[0], source="llm", confidence=got[1])
                cache.put(res["key"], res["normalised"], got[0], got[1])
                if got[1] < CONF_THRESHOLD: res["flag"] = "low_confidence"
            else:
                res.update(intent="unclassified", source="none", flag="needs_review")
        if validate and got:
            res["llm_intent"], res["llm_confidence"] = got
            if res["source"] == "regex" and got[0] != res["intent"]:
                res["flag"] = "regex_llm_disagree"
    cache.save()
    return results, usage

def stats(results, usage):
    n = len(results)
    src = Counter(r["source"] for r in results)
    s = {"rows": n, "unique_messages": len({r["key"] for r in results}),
         "by_source": dict(src), "by_intent": dict(Counter(r["intent"] for r in results)),
         "flagged": sum(1 for r in results if r["flag"]),
         "llm_calls": len(usage.calls),
         "tokens_in": sum(c["input"] + c["cache_write"] + c["cache_read"] for c in usage.calls),
         "tokens_out": sum(c["output"] for c in usage.calls),
         "spend_usd": usage.total()}
    s["usd_per_1k_messages"] = None if s["spend_usd"] is None else round(s["spend_usd"] / n * 1000, 6)
    if any("llm_intent" in r for r in results):
        both = [r for r in results if r.get("llm_intent")]
        s["validate_agreement"] = round(sum(r["llm_intent"] == r["intent"] for r in both) / len(both), 4) if both else None
    return s

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input"); ap.add_argument("--out", default="results.csv")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--validate", action="store_true"); ap.add_argument("--no-llm", action="store_true")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.input, encoding="utf-8-sig")))
    results, usage = run(rows, a.model, use_llm=not a.no_llm, validate=a.validate)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    cols = ["message_id", "received_at", "message", "language", "normalised", "template_id", "intent",
            "source", "confidence", "flag", "llm_intent", "llm_confidence"]
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(results)
    json.dump(usage.calls, open(Path(a.out).with_suffix(".usage.json"), "w"), indent=1)
    print(json.dumps(stats(results, usage), indent=2))

if __name__ == "__main__":
    main()
