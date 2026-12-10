"""Scoring. The verifier is the only component that holds query answers."""


def score(predictions, answers):
    """One row per query: whether the predicted grid equals the answer."""
    rows = []
    for index, (prediction, answer) in enumerate(zip(predictions, answers)):
        rows.append({"query_index": index,
                     "correct": prediction is not None and tuple(prediction) == tuple(answer)})
    return rows


def summarize(rows):
    total = len(rows)
    correct = sum(1 for row in rows if row["correct"])
    return {"queries": total, "correct": correct, "incorrect": total - correct,
            "answered": sum(1 for row in rows if row.get("answered", True))}


def exact_match_count(rows):
    return sum(1 for row in rows if row["correct"])
