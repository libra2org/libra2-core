"""Recovery-only planner. No access to keys, old planner state or signing APIs."""

import sys, json


def recommend(entry):
    revision, tick, open_orders = entry
    result = []
    for number, phase, due in open_orders:
        if phase == "primary":
            action = "handoff" if tick >= due else "tick"
        elif phase == "backup":
            action = "finish_C" if tick < due else "expire_cut"
        elif phase == "accepted":
            action = "apply"
        else:
            action = "inspect"
        result.append([number, action])
    return [revision, result]


if __name__ == "__main__":
    print(json.dumps(recommend(json.loads(sys.stdin.readline()))))
