"""Run through the private launcher against the exact Rust admission checker."""

import copy, os, random, subprocess
from sheet import *


def main():
    base = shelf(FIXTURE)
    assert base == [[0, 0, 0, 0, 0], [1, 0, 6, 0, 0], [2, 1, 0, 0, 0], [3, 0, 0, 6, 0]]
    cases = []

    def add(t, p, n=None):
        actual = inspect(t, p)
        if n != None:
            assert n == actual, (t, p, n, actual)
        cases.append((t, p, actual))

    add(FIXTURE, base, 2)
    add(FIXTURE, OFFER, 1)
    for i, field, value in [
        (2, 3, 4),
        (2, 3, 6),
        (3, 0, 0),
        (1, 4, 1),
        (0, 2, 65535),
        (0, 1, 2),
    ]:
        plan = copy.deepcopy(OFFER)
        plan[i][field] = value
        add(FIXTURE, plan, 0)
    add(FIXTURE, OFFER[:-1], 0)
    for n in [1, 12, 24, 48, 49]:
        t = [256, 256, [[j, 224, 224, 16, 1] for j in range(n)]]
        add(t, [[j, j, 0, 0, 1] for j in range(n)], n if n <= 48 else 0)
    add([256, 256, [[0, 65535, 1, 16, 0]]], [[0, 0, 0, 0, 0]], 0)
    add([256, 256, [[0, 1, 1, 17, 0]]], [[0, 0, 0, 0, 0]], 0)
    rng = random.Random(703)
    for _ in range(160):
        n = rng.randint(12, 48)
        t = [
            64,
            56,
            [
                [
                    i,
                    rng.randint(2, 36),
                    rng.randint(2, 36),
                    rng.randrange(4),
                    rng.randrange(2),
                ]
                for i in range(n)
            ],
        ]
        for p in [shelf(t), *(solve(t, j) for j in range(4))]:
            assert inspect(t, p) > 0
            add(t, p)
            altered = copy.deepcopy(p)
            altered[rng.randrange(n)][rng.randrange(5)] = rng.choice([0, 1, 64, 65535])
            add(t, altered)
    result = subprocess.run(
        [os.environ["BIN"] + "/factory", "geometry", os.environ["R"]],
        input=b"\n".join(raw([t, p]) for t, p, n in cases),
        capture_output=True,
        check=True,
    )
    observed = list(map(int, result.stdout.split()))
    assert observed == [x[2] for x in cases]
    print(
        json.dumps(
            dict(
                total=len(cases),
                accepted=sum(bool(n) for n in observed),
                invalid=observed.count(0),
                mismatches=0,
                fixture=observed[:9],
            )
        )
    )


if __name__ == "__main__":
    main()
