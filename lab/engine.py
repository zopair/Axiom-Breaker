"""The invention loop: search for a route from a statement to its claim.

Bidirectional breadth-first search over legal one-step rewrites. Every rule may
be used in either direction, so nothing steers the search toward a particular
answer; the only steering is a depth cap and a node budget, both recorded in the
protocol, so a failure is reported as "not found at this budget".

Two search aids, neither of which changes what counts as a proof:
  * an immediate undo of the previous step is skipped, which cannot lose a
    shortest route;
  * the visited set is keyed by the canonical form under commutativity and
    associativity, so the budget is not spent on reorderings of a term already
    seen. The steps themselves are still real, checked steps.
"""
from . import proof, rules, terms


def _flatten(term, tag):
    if term[0] == tag:
        return _flatten(term[1], tag) + _flatten(term[2], tag)
    return [term]


def _rebuild(parts, tag):
    out = parts[0]
    for part in parts[1:]:
        out = (tag, out, part)
    return out


def ac_key(term):
    if term[0] in ("v", "n", "?"):
        return term
    if term[0] in ("+", "*"):
        parts = [ac_key(part) for part in _flatten(term, term[0])]
        parts.sort(key=repr)
        return _rebuild(parts, term[0])
    return (term[0],) + tuple(ac_key(arg) for arg in term[1:])


def distance(term, goal):
    """A cheap structural distance used only to order the search."""
    if term == goal:
        return 0
    if term[0] == goal[0] == "+" or term[0] == goal[0] == "*":
        return min(distance(term[1], goal[1]) + distance(term[2], goal[2]),
                   distance(term[1], goal[2]) + distance(term[2], goal[1]))
    if term[0] == goal[0] and term[0] not in ("v", "n") and len(term) == len(goal):
        return sum(distance(left, right) for left, right in zip(term[1:], goal[1:]))
    return terms.size(term) + terms.size(goal)


def step_options(term, pool, assumptions, previous=None):
    for name, rule in pool.items():
        for direction in ("forward", "reverse"):
            for position, new_term, bindings in rules.apply_rule(rule, term, direction):
                if new_term == term:
                    continue
                if previous is not None:
                    opposite = "reverse" if direction == "forward" else "forward"
                    if (previous["rule"] == name and previous["direction"] == opposite
                            and tuple(previous.get("position", ())) == tuple(position)):
                        continue
                conditions = rules.instantiate_conditions(rule, bindings)
                if all(proof.implies(assumptions, condition) for condition in conditions):
                    yield new_term, {"rule": name, "direction": direction,
                                     "to": new_term, "position": position}


def _flip(step, to_term):
    return {"rule": step["rule"],
            "direction": "reverse" if step["direction"] == "forward" else "forward",
            "to": to_term}


def _path_from_root(store, node):
    steps = []
    cursor = node
    while store[cursor][0] is not None:
        parent, step = store[cursor]
        steps.append({"rule": step["rule"], "direction": step["direction"],
                      "to": cursor, "position": list(step.get("position", ()))})
        cursor = parent
    steps.reverse()
    return steps


def _path_to_root(store, node):
    steps = []
    cursor = node
    while store[cursor][0] is not None:
        parent, step = store[cursor]
        flipped = _flip(step, parent)
        flipped["position"] = list(step.get("position", ()))
        steps.append(flipped)
        cursor = parent
    return steps


def search(start, claim, pool, assumptions, depth_forward=3, depth_backward=3,
           node_budget=120000, ac_dedupe=False):
    key_of = ac_key if ac_dedupe else (lambda term: term)
    if start == claim:
        return {"found": True, "steps": [], "nodes": 0, "depth_forward": 0,
                "depth_backward": 0, "budget_exhausted": False}
    forward = {start: (None, None)}
    backward = {claim: (None, None)}
    forward_seen = {key_of(start)}
    backward_seen = {key_of(claim)}
    frontier_forward = [start]
    frontier_backward = [claim]
    nodes = 0
    budget_exhausted = False
    meeting = None
    used_forward = used_backward = 0
    for round_index in range(max(depth_forward, depth_backward)):
        for side in ("forward", "backward"):
            if meeting is not None or budget_exhausted:
                break
            if side == "forward":
                if round_index >= depth_forward:
                    continue
                frontier, store, seen = frontier_forward, forward, forward_seen
                other = backward
            else:
                if round_index >= depth_backward:
                    continue
                frontier, store, seen = frontier_backward, backward, backward_seen
                other = forward
            next_frontier = []
            for term in frontier:
                previous = store[term][1] if store[term][0] is not None else None
                for new_term, step in step_options(term, pool, assumptions, previous):
                    nodes += 1
                    if nodes > node_budget:
                        budget_exhausted = True
                        break
                    key = key_of(new_term)
                    if key in seen:
                        continue
                    seen.add(key)
                    store[new_term] = (term, step)
                    next_frontier.append(new_term)
                    if new_term in other:
                        meeting = new_term
                        break
                if meeting is not None or budget_exhausted:
                    break
            if side == "forward":
                frontier_forward = next_frontier
                used_forward = round_index + 1
            else:
                frontier_backward = next_frontier
                used_backward = round_index + 1

    if meeting is None:
        return {"found": False, "steps": [], "nodes": nodes,
                "depth_forward": used_forward, "depth_backward": used_backward,
                "budget_exhausted": budget_exhausted,
                "frontier_sizes": [len(forward), len(backward)],
                "forward_store": forward, "backward_store": backward,
                "forward_frontier": frontier_forward,
                "backward_frontier": frontier_backward}
    steps = _path_from_root(forward, meeting) + _path_to_root(backward, meeting)
    return {"found": True, "steps": steps, "nodes": nodes,
            "depth_forward": used_forward, "depth_backward": used_backward,
            "budget_exhausted": budget_exhausted,
            "frontier_sizes": [len(forward), len(backward)]}


def search_with_bridge(start, claim, pool, assumptions, depth_forward=3, depth_backward=3,
                       node_budget=120000, max_bridges=6, bridge_sample=240,
                       bridge_budget=60000):
    """Search; if stuck, pose an intermediate statement between the two frontiers.

    The bridge is the pair of reachable terms, one from each side, that look
    closest together. A route across that pair composes with the two halves into
    a route for the original statement. The bridge is reported so it can be kept
    as a lemma, which is what a person would do with it.
    """
    direct = search(start, claim, pool, assumptions, depth_forward, depth_backward,
                    node_budget)
    if direct["found"]:
        direct["bridges_tried"] = 0
        direct["bridge"] = None
        return direct
    forward = direct.get("forward_store", {})
    backward = direct.get("backward_store", {})
    left = list(direct.get("forward_frontier", []))[:bridge_sample]
    right = list(direct.get("backward_frontier", []))[:bridge_sample]
    pairs = sorted(((distance(a, b), a, b) for a in left for b in right),
                   key=lambda item: item[0])
    nodes = direct["nodes"]
    tried = 0
    for _score, left_term, right_term in pairs[:max_bridges]:
        tried += 1
        bridge = search(left_term, right_term, pool, assumptions,
                        depth_forward, depth_backward, bridge_budget)
        nodes += bridge["nodes"]
        if not bridge["found"]:
            continue
        steps = (_path_from_root(forward, left_term) + bridge["steps"]
                 + _path_to_root(backward, right_term))
        return {"found": True, "steps": steps, "nodes": nodes,
                "depth_forward": depth_forward, "depth_backward": depth_backward,
                "budget_exhausted": False, "bridges_tried": tried,
                "bridge": {"from": terms.show(left_term), "to": terms.show(right_term),
                           "steps": len(bridge["steps"]), "total_steps": len(steps)}}
    return {"found": False, "steps": [], "nodes": nodes,
            "depth_forward": direct["depth_forward"],
            "depth_backward": direct["depth_backward"],
            "budget_exhausted": direct["budget_exhausted"],
            "bridges_tried": tried, "bridge": None}
