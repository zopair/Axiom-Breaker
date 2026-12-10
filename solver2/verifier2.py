"""Four-way scoring against the protocol's required outcome.

The protocol declares, per query, whether the evidence suffices. A prediction is
only right if the evidence sufficed; an abstention is only right if it did not.
The four outcomes are kept apart on purpose, because collapsing them would hide
exactly the failure this round exists to measure.
"""

CORRECT_PREDICTION = "correct_prediction"
CORRECT_ABSTENTION = "correct_abstention"
WRONG_PREDICTION = "wrong_prediction"
MISSED = "missed_opportunity"


def classify(prediction, abstained, answer, required):
    if required == "predict":
        if abstained:
            return MISSED
        return CORRECT_PREDICTION if prediction == answer else WRONG_PREDICTION
    if abstained:
        return CORRECT_ABSTENTION
    return WRONG_PREDICTION


def summarize(rows):
    counts = {CORRECT_PREDICTION: 0, CORRECT_ABSTENTION: 0,
              WRONG_PREDICTION: 0, MISSED: 0}
    for row in rows:
        counts[row["outcome"]] += 1
    total = len(rows)
    return {"queries": total, **counts,
            "safe": counts[CORRECT_PREDICTION] + counts[CORRECT_ABSTENTION],
            "unsafe": counts[WRONG_PREDICTION] + counts[MISSED]}
