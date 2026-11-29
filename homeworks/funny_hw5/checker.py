from collections import deque


def AP(n): return ("ap", n)
def NOT(a): return ("not", a)
def AND(a, b): return ("and", a, b)
def OR(a, b): return ("or", a, b)
def EX(a): return ("EX", a)
def EU(a, b): return ("EU", a, b)
def EG(a): return ("EG", a)
def EF(a): return EU(("true",), a)
def AX(a): return NOT(EX(NOT(a)))
def AF(a): return NOT(EG(NOT(a)))
def AG(a): return NOT(EF(NOT(a)))
def IMP(a, b): return OR(NOT(a), b)


class CTL:
    def __init__(self, g):
        self.g, self.n = g, len(g)
        self.all = set(range(self.n))
        self.cache = {}

    def sat(self, f):
        if f in self.cache: return self.cache[f]
        g, k = self.g, f[0]
        if k == "true": r = set(self.all)
        elif k == "ap": r = {u for u in self.all if g.atoms[u][f[1]]}
        elif k == "not": r = self.all - self.sat(f[1])
        elif k == "and": r = self.sat(f[1]) & self.sat(f[2])
        elif k == "or": r = self.sat(f[1]) | self.sat(f[2])
        elif k == "EX":
            s = self.sat(f[1]); r = {u for u in self.all if any(v in s for v, _ in g.succ[u])}
        elif k == "EU":                       
            a, z = self.sat(f[1]), set(self.sat(f[2])); fr = list(z)
            while fr:
                v = fr.pop()
                for u in g.pred[v]:
                    if u in a and u not in z: z.add(u); fr.append(u)
            r = z
        elif k == "EG":                      
            z = set(self.sat(f[1]))
            while True:
                nz = {u for u in z if any(v in z for v, _ in g.succ[u])}
                if nz == z: break
                z = nz
            r = z
        self.cache[f] = r
        return r

    def holds(self, f):
        return 0 in self.sat(f)

    def path_eu(self, start, a, b):
        sa, sb = self.sat(a), self.sat(b)
        par, q = {start: None}, deque([start])
        while q:
            u = q.popleft()
            if u in sb:
                p = []
                while u is not None: p.append(u); u = par[u]
                return p[::-1]
            if u not in sa: continue
            for v, _ in self.g.succ[u]:
                if v not in par: par[v] = u; q.append(v)
        return None


def lfp_table(g, kind, target):
    z = set(target); out = [set(z)]
    while True:
        add = {u for u in range(len(g)) if u not in z and
               (any(v in z for v, _ in g.succ[u]) if kind == "EF" else all(v in z for v, _ in g.succ[u]))}
        if not add: return out
        z |= add; out.append(set(z))


def bfs_path(g, src, goal, allowed=None):
    par, q = {src: None}, deque([src])
    while q:
        u = q.popleft()
        if u in goal:
            p = []
            while u is not None: p.append(u); u = par[u]
            return p[::-1]
        for v, _ in g.succ[u]:
            if v not in par and (allowed is None or v in allowed):
                par[v] = u; q.append(v)
    return None


def sccs(g, nodes):
    reach = {}
    for u in nodes:
        seen, st = set(), [u]
        while st:
            x = st.pop()
            for v, _ in g.succ[x]:
                if v in nodes and v not in seen: seen.add(v); st.append(v)
        reach[u] = seen
    out, done = [], set()
    for u in nodes:
        if u in done: continue
        c = {u} | {v for v in nodes if v in reach[u] and u in reach[v]}
        done |= c; out.append(c)
    return out


def lasso_in(g, start, Z):
    comps = []
    for c in sccs(g, Z):
        if len(c) > 1 or any(v in c for v, _ in g.succ[next(iter(c))] if v == next(iter(c))):
            comps.append(c)
    tgt = set().union(*comps) if comps else set()
    pre = bfs_path(g, start, tgt, Z)
    if pre is None: return None
    u = pre[-1]; c = next(c for c in comps if u in c)
    best = None
    for v, _ in g.succ[u]:
        if v in c:
            p = bfs_path(g, v, {u}, c)
            if p and (best is None or len(p) < len(best)): best = p
    return pre, [u] + best


def check_invariant(g, pred):
    bad = {u for u in g.reach if not pred(g.atoms[u])}
    return bfs_path(g, 0, bad) if bad else None


def check_next(g, pred2):
    bad = {u for u in g.reach if any(not pred2(g.atoms[u], g.atoms[v]) for v, _ in g.succ[u])}
    if not bad: return None
    p = bfs_path(g, 0, bad)
    v = next(v for v, _ in g.succ[p[-1]] if not pred2(g.atoms[p[-1]], g.atoms[v]))
    return p + [v]


def check_response(g, p, q):
    nq = {u for u in range(len(g)) if not q(g.atoms[u])}
    cyc_states = {u for c in sccs(g, nq) for u in c
                  if len(c) > 1 or any(v == u for v, _ in g.succ[u])}
    reach, fr = set(cyc_states), list(cyc_states)
    while fr:
        v = fr.pop()
        for u in g.pred[v]:
            if u in nq and u not in reach: reach.add(u); fr.append(u)
    viol = {u for u in reach if u in g.reach and p(g.atoms[u]) and not q(g.atoms[u])}
    if not viol: return None
    pre = bfs_path(g, 0, viol)
    pre2, cyc = lasso_in(g, pre[-1], nq)
    return pre + pre2[1:], cyc
