import unittest
from model import Graph
from checker import *
from run_checks import PROPS, EXTRA


def valid(g, p):
    return all(any(v == b for v, _ in g.succ[a]) for a, b in zip(p, p[1:]))


def run(variant):
    g, c, out = Graph(variant), CTL(Graph(variant)), {}
    c = CTL(g)
    for pid, _, _, _, s in PROPS + EXTRA:
        if s[0] == "inv": out[pid] = check_invariant(g, s[1]) is None
        elif s[0] == "next": out[pid] = check_next(g, s[1]) is None
        elif s[0] == "resp": out[pid] = check_response(g, s[1], s[2]) is None
        else: out[pid] = c.holds(s[1])
    return g, c, out


class T(unittest.TestCase):
    def test_reach(self):
        self.assertEqual(Graph("base").reach, {0, 1, 2})

    def test_tables_match_course(self):
        g = Graph("base")
        self.assertEqual(lfp_table(g, "AF", {2})[-1], {2})
        self.assertEqual(lfp_table(g, "EF", {2})[-1], {0, 1, 2})
        g = Graph("modified")
        self.assertEqual(lfp_table(g, "AF", {2})[-1], {0, 1, 2})

    def test_base(self):
        g, c, r = run("base")
        exp = dict(P1=1, P2=1, P3=1, P4=0, P5=0, P6=1, E1=0, E2=0)
        self.assertEqual(r, {k: bool(v) for k, v in exp.items()})
        pre, cyc = check_response(g, PROPS[3][4][1], PROPS[3][4][2])
        self.assertEqual((pre, cyc), ([0, 1], [1, 1]))
        self.assertTrue(valid(g, pre + cyc) and cyc[0] == cyc[-1])

    def test_modified(self):
        _, _, r = run("modified")
        self.assertEqual(r, dict(P1=True, P2=True, P3=True, P4=True, P5=True, P6=True, E1=True, E2=False))

    def test_ltl_ctl_agree(self):
        for v in ("base", "modified"):
            _, _, r = run(v)
            self.assertEqual(r["P4"], r["P5"])


if __name__ == "__main__":
    unittest.main()
