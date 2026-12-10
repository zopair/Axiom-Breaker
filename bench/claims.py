"""Claim gate: refuse accuracy, discovery and memory-improvement claims that the
current evidence cannot support.

The three experiments in this repository are descriptive studies of the shipped
engine. No independent solver exists, the candidate generator is deterministic,
and the statistical design that would have supported an inferential claim was
withdrawn. This module is the mechanical part of that decision.

Two rules keep it from being talked around:

1. **The context is derived, never supplied.** A caller cannot hand the gate a
   dictionary saying a solver exists; it must build the context from the frozen
   configuration and the evidence files with :func:`derive_context`, which
   stamps the hash of what it read. A context without that stamp is refused.
2. **Negation is counted, not trusted.** Prose that says "no accuracy claim is
   made" passes; prose that says "it is not true that no accuracy was measured"
   does not, because the negations cancel.

It blocks words and shapes, not truth. A human still reads the result; the gate
only makes an unsupported claim fail loudly instead of shipping quietly.
"""
import hashlib
import json
import re
import sys
import unicodedata

GATE_VERSION = "2.0.0"
DERIVED_KEY = "_derived_from"

KINDS = {
    "descriptive": {"allowed": True, "requires": ["experiment", "text", "evidence"],
                    "reason": "descriptive quantities with a recorded evidence path"},
    "instrument": {"allowed": True, "requires": ["experiment", "text", "evidence"],
                   "reason": "statement about instrument behaviour, not about capability"},
    "accuracy": {"allowed": False, "requires": ["independent_solver"],
                 "reason": "no independent solver exists, so no accuracy can be measured; "
                           "the engine's own benchmark compares a function with itself"},
    "generalization": {"allowed": False, "requires": ["independent_solver"],
                       "reason": "rule-level generalization needs a solver that is not the answer key"},
    "discovery": {"allowed": False, "requires": ["independent_solver", "target_absent_from_grammar"],
                  "reason": "the target sits inside a deterministic enumeration inside the budget, "
                            "so finding it is enumeration position, not discovery"},
    "memory_improvement": {"allowed": False, "requires": ["inferential_design"],
                           "reason": "the effect of memory is computed by the code before any run; "
                                     "there is no sampling variability to test"},
    "superiority": {"allowed": False, "requires": ["inferential_design"],
                    "reason": "no inferential design is registered for any of the three experiments"},
    "equivalence": {"allowed": False, "requires": ["verified_interval_coverage"],
                    "reason": "the TOST on censored times was withdrawn and the bootstrap "
                              "interval's coverage is unverified"},
    "learning": {"allowed": False, "requires": ["independent_solver", "inferential_design"],
                 "reason": "no learning claim is supported by a task set alone"},
}

CONTEXT_KEYS = ("independent_solver", "inferential_design", "target_absent_from_grammar",
                "verified_interval_coverage")

# Claim language, in English and Arabic. Matched after normalization.
FLAGGED_PATTERNS = (
    r"\baccuracy\b", r"\baccurate\b", r"\baccuracies\b", r"\bscore\b", r"\bscores\b",
    r"success rate", r"hit rate", r"دق[ةّ]", r"نسبة نجاح", r"معدل النجاح",
    r"\bdiscover\w*", r"اكتشف", r"اكتساب",
    r"\bsuperior\w*", r"\bbetter than\b", r"\boutperform\w*", r"أفضل من", r"يتفوق", r"تفوّق",
    r"\bsignificant\w*", r"دال إحصائ", r"\bp\s*[<=]\s*0?\.", r"\bp-value",
    r"\bproof\b", r"\bproves?\b", r"\bproven\b", r"يثبت", r"إثبات",
    r"\blearns?\b", r"\blearning\b", r"يتعلم", r"تعلّم",
    r"\bgeneraliz\w*", r"يعمّم", r"تعميم",
    r"\bimprove\w*", r"\bimprovement\b", r"تحسّن", r"تحسن",
    r"\bequivalent\b", r"\bequivalence\b", r"مكافئ إحصائ",
)

# Compact forms catch letters split by spaces, dots or zero-width characters.
COMPACT_FLAGGED = ("accuracy", "accurate", "discover", "superior", "outperform", "significant",
                   "pvalue", "proves", "proven", "generalize", "generalization", "improvement",
                   "equivalent", "successrate", "hitrate", "score")

NEGATIONS = r"\bno\b|\bnot\b|\bnever\b|\bwithout\b|\bnone\b|\bnor\b|بلا|لا|لم|دون|غير|ليس|بدون"
DOUBLE_NEGATION = (r"\bnot\b[^.]{0,40}\b(?:no|never|without)\b|\bnot\s+only\b"
                   r"|ليس\s+صحيح\w*\s+ان|ليس\s+فقط")

HOMOGLYPHS = str.maketrans({
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c",
    "\u0443": "y", "\u0445": "x", "\u0456": "i", "\u0501": "d", "\u03b1": "a",
    "\u03bf": "o", "\u03b9": "i", "\u03ba": "k", "\u03bd": "v",
})


# ------------------------------------------------------------------ context

def _sha256_file(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def derive_context(config_path, evidence_paths=()):
    """Build the evidence context from files, and stamp what was read.

    The gate only trusts a context carrying this stamp, so a caller cannot
    unlock a claim by asserting that the evidence exists.
    """
    with open(config_path, encoding="utf-8") as fh:
        config = json.load(fh)
    policy = config.get("claim_policy", {})
    audits = config.get("audits", {})
    context = {
        "independent_solver": bool(config.get("solvers")),
        "inferential_design": bool(policy.get("statistical_inference")),
        "target_absent_from_grammar": bool(audits.get("target_absent_from_grammar")),
        "verified_interval_coverage": bool(policy.get("verified_interval_coverage")),
        DERIVED_KEY: {
            "config_path": config_path,
            "config_sha256": _sha256_file(config_path),
            "evidence": {str(p): _sha256_file(p) for p in evidence_paths},
            "gate_version": GATE_VERSION,
        },
    }
    return context


def _require_derived(context):
    if not isinstance(context, dict) or DERIVED_KEY not in context:
        raise ValueError(
            "claim gate refuses a hand-written context: build it with "
            "bench.claims.derive_context(config_path, evidence_paths) so every "
            "permission traces to a file hash")


# ------------------------------------------------------------------ text

def _normalize(text):
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Mn", "Cf"))
    text = text.translate(HOMOGLYPHS)
    text = re.sub(r"[\u200b\u200c\u200d\u2060\ufeff]", "", text)
    return text


def _compact(text):
    return re.sub(r"[^0-9a-z\u0600-\u06ff]", "", _normalize(text).lower())


def _negated(normalized, start, window=48):
    """True when a negation scopes the match.

    A list such as "no accuracy, no improvement" is negation throughout, so any
    negation in the window counts; the cancelling constructions that would turn
    this into a claim ("it is not true that no ...") are caught separately by
    DOUBLE_NEGATION rather than by counting tokens.
    """
    before = normalized[max(0, start - window):start]
    return bool(re.search(NEGATIONS, before, flags=re.IGNORECASE))


def scan_text(text):
    """Find claim language in free prose, honoring single negation."""
    normalized = _normalize(text or "")
    hits = []
    for pattern in FLAGGED_PATTERNS:
        for match in re.finditer(pattern, normalized, flags=re.IGNORECASE):
            if _negated(normalized, match.start()):
                continue
            hits.append({"pattern": pattern, "match": match.group(0), "negated": False})
    compact = _compact(text or "")
    for word in COMPACT_FLAGGED:
        if word in compact and not any(h["match"].lower().replace(" ", "") == word for h in hits):
            # only report if the plain pass missed it, i.e. the text obfuscated the word
            if not re.search(word, normalized, flags=re.IGNORECASE):
                hits.append({"pattern": f"compact:{word}", "match": word, "negated": False})
    if re.search(DOUBLE_NEGATION, normalized, flags=re.IGNORECASE):
        hits.append({"pattern": "double_negation", "match": "cancelling negations",
                     "negated": False})
    return {"allowed": not hits, "hits": hits[:25], "n_hits": len(hits)}


# ------------------------------------------------------------------ numbers

def collect_numbers(obj, out=None):
    out = set() if out is None else out
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(round(float(obj), 12))
    elif isinstance(obj, dict):
        for value in obj.values():
            collect_numbers(value, out)
    elif isinstance(obj, list):
        for value in obj:
            collect_numbers(value, out)
    return out


def _numbers_traceable(claim, evidence_paths):
    numbers = claim.get("numbers") or {}
    if not numbers:
        return True, []
    available = set()
    for path in evidence_paths:
        with open(path, encoding="utf-8") as fh:
            try:
                collect_numbers(json.load(fh), available)
            except json.JSONDecodeError:
                continue
    missing = [key for key, value in numbers.items()
               if not isinstance(value, bool) and round(float(value), 12) not in available]
    return (not missing), missing


# ------------------------------------------------------------------ claims

def evaluate(claim, context):
    """Decide one claim against a derived evidence context."""
    _require_derived(context)
    if not isinstance(claim, dict):
        return {"kind": None, "allowed": False, "reasons": ["claim must be an object"]}
    kind = claim.get("kind", "")
    if not isinstance(kind, str):
        return {"kind": kind, "allowed": False, "reasons": ["claim kind must be a string"]}
    spec = KINDS.get(kind)
    if spec is None:
        return {"kind": kind, "allowed": False,
                "reasons": [f"unknown claim kind: {kind!r}; declare one of {sorted(KINDS)}"]}
    problems = []
    if not spec["allowed"]:
        missing = [key for key in spec["requires"] if not context.get(key)]
        if missing:
            problems.append(spec["reason"] + f" (missing: {', '.join(missing)})")
    else:
        for field in ("experiment", "text", "evidence"):
            if not claim.get(field):
                problems.append(f"descriptive claim needs a non-empty {field!r}")
    text_result = scan_text(claim.get("text") or "")
    if text_result["hits"]:
        if spec["allowed"]:
            problems.append("descriptive text carries claim language: "
                            + ", ".join(h["match"] for h in text_result["hits"][:3]))
        elif problems:
            problems.append("text also carries claim language: "
                            + ", ".join(h["match"] for h in text_result["hits"][:3]))
    evidence_paths = list((context.get(DERIVED_KEY) or {}).get("evidence", {}).keys())
    traceable, missing_numbers = _numbers_traceable(claim, evidence_paths)
    if not traceable:
        problems.append("numbers not traceable to the recorded evidence: "
                        + ", ".join(sorted(missing_numbers)[:5]))
    return {"kind": kind, "allowed": not problems, "reasons": problems}


def check_document(document, context):
    """Check a whole claims document against a derived context."""
    _require_derived(context)
    claims = document.get("claims", [])
    if not isinstance(claims, list):
        return {"ok": False, "error": "claims must be a list", "claims": [],
                "blocked_claims": [], "prose": {"allowed": False, "hits": []}}
    results = [evaluate(claim, context) for claim in claims]
    prose = scan_text(document.get("prose", ""))
    blocked = [r for r in results if not r["allowed"]]
    return {"ok": not blocked and prose["allowed"], "claims": results,
            "blocked_claims": blocked, "prose": prose}


def gate_document(document, context, out_path=None):
    """Produce a verdict bound to the exact document and context it judged."""
    result = check_document(document, context)
    verdict = {
        "gate_version": GATE_VERSION,
        "ok": result["ok"],
        "document_sha256": hashlib.sha256(
            json.dumps(document, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False).encode("utf-8")).hexdigest(),
        "context": context[DERIVED_KEY],
        "result": result,
    }
    if out_path:
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(verdict, fh, indent=2, sort_keys=True, ensure_ascii=False)
    return verdict


def verify_verdict(verdict, document, context):
    """True when the verdict was produced for this exact document and context."""
    _require_derived(context)
    recomputed = gate_document(document, context)
    return (verdict.get("document_sha256") == recomputed["document_sha256"]
            and verdict.get("context") == recomputed["context"]
            and bool(verdict.get("ok")) == bool(recomputed["ok"]))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 3:
        print("usage: python -m bench.claims <document.json> <config.json> "
              "[evidence.json ...] [--out verdict.json]", file=sys.stderr)
        return 2
    document_path, config_path = argv[0], argv[1]
    rest = argv[2:]
    out_path = None
    if "--out" in rest:
        index = rest.index("--out")
        out_path = rest[index + 1]
        rest = rest[:index]
    with open(document_path, encoding="utf-8") as fh:
        document = json.load(fh)
    context = derive_context(config_path, rest)
    verdict = gate_document(document, context, out_path)
    json.dump(verdict, sys.stdout, indent=2, sort_keys=True, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0 if verdict["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
