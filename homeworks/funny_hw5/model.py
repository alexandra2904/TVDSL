from collections import deque

NAMES = ["s0", "s1", "s2", "s3"]
LABEL = {"s0": "idle", "s1": "req", "s2": "ack", "s3": "error"}
EDGES = {
    "base":     {"s0": ["s1"], "s1": ["s1", "s2"], "s2": ["s0"], "s3": ["s3"]},
    "modified": {"s0": ["s1"], "s1": ["s2"],       "s2": ["s0"], "s3": ["s3"]},
}
VARIANTS = tuple(EDGES)


class Graph:

    def __init__(self, variant="base"):
        self.variant, self.names = variant, NAMES
        idx = {n: i for i, n in enumerate(NAMES)}
        self.succ = [[(idx[m], 0) for m in EDGES[variant][n]] for n in NAMES]
        self.pred = [[] for _ in NAMES]
        for u, es in enumerate(self.succ):
            for v, _ in es:
                self.pred[v].append(u)
        self.atoms = [{a: LABEL[n] == a for a in LABEL.values()} for n in NAMES]
        assert all(self.succ), "отношение переходов должно быть тотальным"
        seen, q = {0}, deque([0])
        while q:
            u = q.popleft()
            for v, _ in self.succ[u]:
                if v not in seen:
                    seen.add(v); q.append(v)
        self.reach = seen

    def __len__(self):
        return len(NAMES)

    def fmt(self, u):
        return f"{NAMES[u]} {{{LABEL[NAMES[u]]}}}"

    def names_of(self, s):
        return "{" + ", ".join(NAMES[u] for u in sorted(s)) + "}"
