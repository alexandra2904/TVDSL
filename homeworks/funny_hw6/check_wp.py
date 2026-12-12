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
        _, alpha, INV, f, B = s
        vcs.append(("УК2  сохранение:            INV ∧ α → wp(B, INV)", Implies(And(INV, alpha), wp(B, INV, vcs))))
        vcs.append(("УК3  выход:                 INV ∧ ¬α → Q", Implies(And(INV, Not(alpha)), Q)))
        _fresh[0] += 1
        v0 = Int(f"v0_{_fresh[0]}")
        vcs.append(("УК4а завершение, f ∈ ℕ:      INV ∧ α → f ≥ 0", Implies(And(INV, alpha), f >= 0)))
        vcs.append(("УК4б завершение, f убывает: INV ∧ α ∧ f = v0 → wp(B, f < v0)",
                    Implies(And(INV, alpha, f == v0), wp(B, f < v0, []))))
        return INV
    raise ValueError(k)


def valid(F):
    sol = Solver(); sol.set(timeout=20000); sol.add(Not(F))
    r = sol.check()
    return ("доказано", None) if r == unsat else (("ОПРОВЕРГНУТО", sol.model()) if r == sat else ("неизвестно", None))


def verify(name, P, Q, body, show_wp=True):
    vcs = []
    W = wp(body, Q, vcs)
    first = "УК1  инициализация:          P → wp(A, INV)" if vcs else "P → wp(тело, Q)"
    vcs.insert(0, (first, Implies(P, W)))
    print(f"\n=== {name}")
    if show_wp: print("wp(тело, Q) =", simplify(W))
    ok = True
    for text, f in vcs:
        verdict, model = valid(f)
        ok &= verdict == "доказано"
        print(f"  [{verdict}] {text}" + (f"   контрпример: {model}" if model is not None else ""))
    return ok


x, lo, hi, r, n, s, i, d, q = Ints("x lo hi r n s i d q")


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


def clamp_paths():
    P, Q, _ = clamp()
    print("\n=== clamp: четыре пути выполнения (if 1: r < lo, if 2: r > hi)")
    ok = True
    for t1 in (True, False):
        c1, r1 = ((x < lo), lo) if t1 else (Not(x < lo), x)
        for t2 in (True, False):
            c2, r2 = ((r1 > hi), hi) if t2 else (Not(r1 > hi), r1)
            name = f"if1: {'then' if t1 else 'else'}, if2: {'then' if t2 else 'else'}"
            sol = Solver(); sol.add(P, c1, c2)
            if sol.check() != sat:
                print(f"  [недостижим при P] {name}  (путь пуст)")
                continue
            verdict, model = valid(Implies(And(P, c1, c2), substitute(Q, (r, r2))))
            ok &= verdict == "доказано"
            print(f"  [{verdict}] {name}: P ∧ условия пути → Q[r = {r2}]")
    return ok


if __name__ == "__main__":
    allok = True
    for name, f in (("clamp", clamp), ("sumto", sumto), ("divmod", divmod_)):
        allok &= verify(name, *f())
    allok &= clamp_paths()
    print("\n--- Негативные проверки (скрипт обязан найти ошибку) ---")
    bad = []
    bad.append(verify("clamp без предусловия lo <= hi", *clamp(pre=Or(lo <= hi, lo > hi)), show_wp=False))
    bad.append(verify("sumto со слабым инвариантом (без i <= n)", *sumto(inv=And(0 <= i, 2 * s == i * (i + 1))), show_wp=False))
    print("\nИТОГ: все 3 процедуры доказаны:", allok, "| негативные примеры отвергнуты:", not any(bad))
