"""Claim gate: refuse accuracy, discovery and memory-improvement claims that
the current evidence cannot support.

The three experiments in this repository are descriptive studies of the shipped
engine. No independent solver exists, the candidate generator is deterministic,
and the statistical design that would be needed for an inferential claim was
withdrawn in cycle 3. This module is the mechanical part of that decision: it
takes a proposed claim, checks it against the evidence the experiment actually
produced, and refuses the ones that would overstate it.

It blocks words and shapes, not truth. A human still reads the result; the gate
only makes an unsupported claim fail loudly instead of shipping quietly.

Claim record::

    {"kind": "accuracy", "experiment": "E3", "text": "...", "numbers": {...}}

Context record (what the experiment actually has)::

    {"independent_solver": false, "inferential_design": false,
     "target_absent_from_grammar": false, "has_evidence_path": true}
"""
import json
import re
import sys

# Every kind a document might want to claim, and what it requires.
KINDS = {
    "descriptive": {
        "allowed": True,
        "requires": ["experiment", "text", "evidence"],
        "reason": "descriptive quantities with a recorded evidence path",
    },
    "instrument": {
        "allowed": True,
        "requires": ["experiment", "text", "evidence"],
        "reason": "statement about instrument behaviour, not about capability",
    },
    "accuracy": {
        "allowed": False,
        "requires": ["independent_solver"],
        "reason": "no independent solver exists, so no accuracy can be measured; "
                  "the engine's own benchmark compares a function with itself",
    },
    "generalization": {
        "allowed": False,
        "requires": ["independent_solver"],
        "reason": "rule-level generalization needs a solver that is not the answer key",
    },
    "discovery": {
        "allowed": False,
        "requires": ["independent_solver", "target_absent_from_grammar"],
        "reason": "the target sits inside a deterministic enumeration inside the "
                  "budget, so finding it is enumeration position, not discovery",
    },
    "memory_improvement": {
        "allowed": False,
        "requires": ["inferential_design"],
        "reason": "the effect of memory is computed by the code before any run "
                  "(one accelerated expression, fixed delay elsewhere); there is "
                  "no sampling variability to test",
    },
    "superiority": {
        "allowed": False,
        "requires": ["inferential_design"],
        "reason": "no inferential design is registered for any of the three experiments",
    },
    "equivalence": {
        "allowed": False,
        "requires": ["verified_interval_coverage"],
        "reason": "the TOST on censored times was withdrawn and the bootstrap "
                  "interval's coverage is unverified",
    },
    "learning": {
        "allowed": False,
        "requires": ["independent_solver", "inferential_design"],
        "reason": "no learning claim is supported by a task set alone",
    },
}

REQUIRED_FIELDS = {
    "descriptive": ("experiment", "text", "evidence"),
    "instrument": ("experiment", "text", "evidence"),
}

# Phrases that carry a claim the gate must catch even inside descriptive prose.
FLAGGED_PATTERNS = (
    r"\baccuracy\b", r"\baccurate\b", r"دق[ةّ]", r"\bdiscover", r"اكتشف", r"اكتساب",
    r"\bsuperior\b", r"\bbetter than\b", r"أفضل من", r"يتفوق", r"\boutperform",
    r"\bsignificant", r"دال إحصائ", r"\bp\s*[<=]\s*0?\.", r"\bp-value",
    r"\bproof\b", r"\bproves\b", r"يثبت", r"\bstate.of.the.art\b",
    r"\blearns?\b", r"يتعلم", r"\bgeneraliz", r"يعمّم", r"\bimprovement\b",
    r"تحسّن", r"\bequivalent\b", r"مكافئ إحصائ",
)


def evaluate(claim, context):
    """Decide one claim against the experiment's actual evidence."""
    kind = claim.get("kind", "")
    spec = KINDS.get(kind)
    problems = []
    if spec is None:
        return {"kind": kind, "allowed": False,
                "reasons": [f"unknown claim kind: {kind!r}; declare one of {sorted(KINDS)}"]}
    if not spec["allowed"]:
        missing = [r for r in spec["requires"] if not context.get(r)]
        if missing:
            problems.append(spec["reason"] + f" (missing: {', '.join(missing)})")
    for field in spec["requires"]:
        if spec["allowed"] and field in REQUIRED_FIELDS.get(kind, ()) and not claim.get(field):
            problems.append(f"descriptive claim needs a non-empty {field!r}")
    text = claim.get("text") or ""
    for pattern in FLAGGED_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            if spec["allowed"]:
                # a descriptive or instrument claim must be phrased as one
                problems.append(f"descriptive text carries claim language matching {pattern!r}")
            elif problems:
                # the claim is already refused; name the phrase without masking the reason
                problems.append(f"text also carries a blocked phrase matching {pattern!r}")
            break
    return {"kind": kind, "allowed": not problems, "reasons": problems}


def scan_text(text, context=None):
    """Scan free prose for claim language that no experiment here supports."""
    context = context or {}
    hits = []
    for pattern in FLAGGED_PATTERNS:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE):
            hits.append({"pattern": pattern, "match": match.group(0)})
    allowed = not hits or bool(context.get("independent_solver") and context.get("inferential_design"))
    return {"allowed": allowed, "hits": hits[:20], "n_hits": len(hits)}


def check_document(document, context=None):
    """Check a whole claims document: every claim must pass, and the prose must not
    contain claim language the gate blocks."""
    context = context or {}
    results = [evaluate(c, context) for c in document.get("claims", [])]
    prose = scan_text(document.get("prose", ""), context)
    blocked = [r for r in results if not r["allowed"]]
    return {
        "ok": not blocked and prose["allowed"],
        "claims": results,
        "blocked_claims": blocked,
        "prose": prose,
    }


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("usage: python -m bench.claims <claims.json> [context.json]", file=sys.stderr)
        return 2
    with open(argv[0], encoding="utf-8") as fh:
        document = json.load(fh)
    context = {}
    if len(argv) > 1:
        with open(argv[1], encoding="utf-8") as fh:
            context = json.load(fh)
    report = check_document(document, context)
    json.dump(report, sys.stdout, indent=2, sort_keys=True, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
