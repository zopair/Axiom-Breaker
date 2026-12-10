"""Terms to JSON and back, so a protocol and a lemma vault can be frozen on disk."""
from . import terms


def encode(term):
    if term[0] in ("v", "n", "?"):
        return [term[0], term[1]]
    return [term[0]] + [encode(arg) for arg in term[1:]]


def decode(obj):
    if isinstance(obj, (list, tuple)):
        if obj[0] in ("v", "n", "?"):
            return (obj[0], obj[1])
        return (obj[0],) + tuple(decode(arg) for arg in obj[1:])
    return obj


def encode_lemma(lemma):
    return {"name": lemma["name"], "key": lemma.get("key", lemma["name"]),
            "start": encode(lemma["start"]), "claim": encode(lemma["claim"]),
            "assumptions": [[kind, encode(term)] for kind, term in lemma["assumptions"]],
            "lhs_pattern": encode(lemma["lhs_pattern"]),
            "rhs_pattern": encode(lemma["rhs_pattern"]),
            "conditions": [[kind, encode(term)] for kind, term in lemma["conditions"]],
            "proof": [{"rule": step["rule"], "direction": step["direction"],
                       "to": encode(step["to"])} for step in lemma["proof"]],
            "derived_steps": len(lemma["proof"]),
            "schematic_checks": lemma.get("schematic_checks", 0)}


def decode_lemma(obj):
    return {"name": obj["name"], "key": obj.get("key", obj["name"]),
            "start": decode(obj["start"]), "claim": decode(obj["claim"]),
            "assumptions": tuple((kind, decode(term)) for kind, term in obj["assumptions"]),
            "lhs_pattern": decode(obj["lhs_pattern"]),
            "rhs_pattern": decode(obj["rhs_pattern"]),
            "conditions": tuple((kind, decode(term)) for kind, term in obj["conditions"]),
            "proof": [{"rule": step["rule"], "direction": step["direction"],
                       "to": decode(step["to"])} for step in obj["proof"]],
            "schematic_checks": obj.get("schematic_checks", 0)}
