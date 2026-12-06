from z3 import IntVal, Ints, Int, And, Or, Not, Implies, Solver, substitute, simplify, unsat, sat

_fresh = [0]


def wp(s, Q, vcs):
    k = s[0]
    if k == "assign":                                   
        e = IntVal(s[2]) if isinstance(s[2], int) else s[2]
        return substitute(Q, (s[1], e))
    if k == "seq":                                      
        for t in reversed(s[1]):
            Q = wp(t, Q, vcs)
        return Q
    if k == "if":                                       
        return And(Implies(s[1], wp(s[2], Q, vcs)), Implies(Not(s[1]), wp(s[3], Q, vcs)))
    if k == "while":                                    
        _, b, I, V, body = s
        vcs.append(("выход:         I & !b -> Q", Implies(And(I, Not(b)), Q)))
        vcs.append(("сохранение:    I & b -> wp(S, I)", Implies(And(I, b), wp(body, I, vcs))))
        _fresh[0] += 1
        v0 = Int(f"v0_{_fresh[0]}")
        vcs.append(("ограниченность: I & b -> V >= 0", Implies(And(I, b), V >= 0)))
        vcs.append(("убывание:      I & b & V=v0 -> wp(S, V < v0)",
                    Implies(And(I, b, V == v0), wp(body, V < v0, [])))) 
        return I
    raise ValueError(k)


def valid(F):
    sol = Solver(); sol.set(timeout=20000); sol.add(Not(F))
    r = sol.check()
    return ("доказано", None) if r == unsat else (("ОПРОВЕРГНУТО", sol.model()) if r == sat else ("неизвестно", None))


def verify(name, P, Q, body, show_wp=True):
    vcs = []
    W = wp(body, Q, vcs)
    vcs.insert(0, ("начало:        P -> wp(тело, Q)", Implies(P, W)))
    print(f"\n=== {name}")
    if show_wp: print("wp(тело, Q) =", simplify(W))
    ok = True
    for text, f in vcs:
        verdict, model = valid(f)
        ok &= verdict == "доказано"
        print(f"  [{verdict}] {text}" + (f"   контрпример: {model}" if model is not None else ""))
    return ok


x, lo, hi, r, n, s, i, d, q, a, b, y = Ints("x lo hi r n s i d q a b y")


def clamp(pre=lo <= hi):
    Q = And(lo <= r, r <= hi, Implies(And(lo <= x, x <= hi), r == x))
    body = ("seq", [("assign", r, x),
                    ("if", r < lo, ("assign", r, lo), ("seq", [])),
                    ("if", r > hi, ("assign", r, hi), ("seq", []))])
    return pre, Q, body


def sumto(inv=And(0 <= i, i <= n, 2 * s == i * (i + 1))):
    body = ("seq", [("assign", s, 0), ("assign", i, 0),
                    ("while", i < n, inv, n - i, ("seq", [("assign", i, i + 1), ("assign", s, s + i)]))])
    return n >= 0, 2 * s == n * (n + 1), body


def divmod_():
    inv = And(x == q * d + r, r >= 0, d > 0)
    body = ("seq", [("assign", q, 0), ("assign", r, x),
                    ("while", r >= d, inv, r, ("seq", [("assign", r, r - d), ("assign", q, q + 1)]))])
    return And(x >= 0, d > 0), And(x == q * d + r, r >= 0, r < d), body


def mul():
    inv = And(y >= 0, r + x * y == a * b)       
    loop = ("while", y > 0, inv, y,
            ("seq", [("if", y - 2 * (y / 2) == 1, ("assign", r, r + x), ("seq", [])),
                     ("assign", x, 2 * x), ("assign", y, y / 2)]))
    body = ("seq", [("assign", x, a), ("assign", y, b), ("assign", r, 0), loop])
    return b >= 0, r == a * b, body


if __name__ == "__main__":
    allok = True
    for name, f in (("clamp", clamp), ("sumto", sumto), ("divmod", divmod_), ("mul", mul)):
        allok &= verify(name, *f())
    print("\n--- Негативные проверки (скрипт обязан найти ошибку) ---")
    bad = []
    bad.append(verify("clamp без предусловия lo <= hi", *clamp(pre=Or(lo <= hi, lo > hi)), show_wp=False))
    bad.append(verify("sumto со слабым инвариантом (без i <= n)", *sumto(inv=And(0 <= i, 2 * s == i * (i + 1))), show_wp=False))
    print("\nИТОГ: все 4 процедуры доказаны:", allok, "| негативные примеры отвергнуты:", not any(bad))
