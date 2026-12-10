"""Two decision rules over the same program space.

``first_consistent`` is the rule the previous phase used: take the first program
that fits the support pairs and predict with it. It cannot abstain.

``unanimous`` predicts a query only when every behaviour consistent with the
support pairs agrees on that query, and abstains otherwise. Abstention is the
declared outcome for a query the support pairs do not decide.
"""
from . import space

ABSTAIN = None


def first_consistent(support_inputs, support_outputs, query_inputs, max_depth=space.MAX_DEPTH):
    for program in space.programs(max_depth):
        if space.consistent(program, support_inputs, support_outputs):
            from solver import dsl
            return {"rule": "first_consistent", "program": list(program),
                    "predictions": [dsl.apply_program(program, grid) for grid in query_inputs],
                    "abstained": [False] * len(query_inputs),
                    "consistent_behaviours": len(space.consistent_behaviours(
                        support_inputs, support_outputs, query_inputs, max_depth))}
    return {"rule": "first_consistent", "program": None,
            "predictions": [ABSTAIN] * len(query_inputs),
            "abstained": [True] * len(query_inputs), "consistent_behaviours": 0}


def unanimous(support_inputs, support_outputs, query_inputs, max_depth=space.MAX_DEPTH):
    behaviours = space.consistent_behaviours(support_inputs, support_outputs,
                                             query_inputs, max_depth)
    if not behaviours:
        return {"rule": "unanimous", "program": None,
                "predictions": [ABSTAIN] * len(query_inputs),
                "abstained": [True] * len(query_inputs), "consistent_behaviours": 0}
    predictions = []
    abstained = []
    for index in range(len(query_inputs)):
        values = {signature[index] for signature in behaviours}
        if len(values) == 1:
            predictions.append(values.pop())
            abstained.append(False)
        else:
            predictions.append(ABSTAIN)
            abstained.append(True)
    return {"rule": "unanimous", "program": None, "predictions": predictions,
            "abstained": abstained, "consistent_behaviours": len(behaviours)}
