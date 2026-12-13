from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from ast_nodes import (
    IntLiteral, BoolLiteral, Var, ArrayAccess, Call, UnaryOp, BinOp, Quantifier,
    Block, If, While, Assert, Assume, SimpleAssign, TupleAssign, FunctionDef,
)
from desugar import desugar_module

INT_ARR = "int[]"

TDIV = ("(define-fun tdiv ((a Int) (b Int)) Int "
        "(ite (>= a 0) (ite (>= b 0) (div a b) (- (div a (- b)))) "
        "(ite (>= b 0) (- (div (- a) b)) (div (- a) (- b)))))")
ZERO_ARRAY = [["as", "const", "(Array Int Int)"], "0"]


class VCError(Exception):
    pass


def sexpr(t) -> str:
    return t if isinstance(t, str) else "(" + " ".join(sexpr(x) for x in t) + ")"


def subst(t, m: dict):
    if isinstance(t, str):
        return m.get(t, t)
    if t and t[0] in ("forall", "exists"):
        bound = {name for name, _ in t[1]}
        inner = {k: v for k, v in m.items() if k not in bound}
        return [t[0], t[1], subst(t[2], inner)]
    return [subst(x, m) for x in t]


def atoms(t, out: set):
    if isinstance(t, str):
        out.add(t)
    else:
        for x in t:
            atoms(x, out)
    return out


def conj(*parts):
    return ["and", *parts]


class FunctionVC:
    def __init__(self, module, fn: FunctionDef):
        self.fns = {f.name: f for f in module.functions}
        self.formulas = {f.name: f for f in module.formulas}
        self.fn = fn
        self.types = {s["name"]: s["type"] for s in fn.symbols}
        self.decls = {}                 # имя -> sort
        self.counter = 0

    def fresh(self, base: str, sort: str) -> str:
        self.counter += 1
        name = f"{base}_{self.counter}"
        self.decls[name] = sort
        return name

    def value_of(self, name: str, ty: str, declare=True):
        if ty == INT_ARR:
            if declare:
                self.decls[name] = "(Array Int Int)"
                self.decls[name + "_len"] = "Int"
            return ("arr", name, name + "_len")
        if declare:
            self.decls[name] = "Int"
        return name

    def fresh_value(self, base: str, ty: str):
        if ty == INT_ARR:
            return ("arr", self.fresh(base, "(Array Int Int)"), self.fresh(base + "len", "Int"))
        return self.fresh(base, "Int")

    def env_of_function(self, fn: FunctionDef) -> dict:
        env = {}
        for v in fn.params + fn.returns:
            env[v.name] = self.value_of(v.name, v.type)
        for u in fn.uses:
            env[u.name] = self.value_of(u.name, self.types[u.name])
        return env

    @staticmethod
    def bind(name_a, val, mapping):
        if isinstance(val, tuple):
            mapping[name_a] = val[1]
            mapping[name_a + "_len"] = val[2]
        else:
            mapping[name_a] = val

    def tr(self, e, env):
        if isinstance(e, IntLiteral):
            return str(e.value)
        if isinstance(e, BoolLiteral):
            return "true" if e.value else "false"
        if isinstance(e, Var):
            v = env[e.name]
            if isinstance(v, tuple):
                raise VCError(f"массив '{e.name}' допустим здесь только как a[i] или length(a)")
            return v
        if isinstance(e, ArrayAccess):
            _, data, _ = self.tr_arr(e.base, env)
            return ["select", data, self.tr(e.index, env)]
        if isinstance(e, Call):
            return self.tr_call(e, env)
        if isinstance(e, UnaryOp):
            t = self.tr(e.operand, env)
            return ["not", t] if e.op == "not" else ["-", t]
        if isinstance(e, BinOp):
            a, b = self.tr(e.left, env), self.tr(e.right, env)
            op = e.op
            if op == "/":
                return ["tdiv", a, b]
            if op == "==":
                return ["=", a, b]
            if op == "!=":
                return ["not", ["=", a, b]]
            if op == "->":
                return ["=>", a, b]
            return [op, a, b]            
        if isinstance(e, Quantifier):
            if e.var.type != "int":
                raise VCError("кванторы по массивам не поддерживаются")
            self.counter += 1
            bound = f"{e.var.name}_q{self.counter}"
            inner = dict(env)
            inner[e.var.name] = bound
            return [e.kind, [[bound, "Int"]], self.tr(e.body, inner)]
        raise VCError(f"неподдерживаемое выражение {type(e).__name__}")

    def tr_arr(self, e, env):
        if isinstance(e, Var) and isinstance(env.get(e.name), tuple):
            return env[e.name]
        raise VCError("ожидалась переменная-массив")

    def tr_call(self, e: Call, env):
        if e.name == "length":
            return self.tr_arr(e.args[0], env)[2]
        if e.name in self.formulas:
            f = self.formulas[e.name]
            inner = {}
            for p, a in zip(f.params, e.args):
                inner[p.name] = self.tr_arr(a, env) if p.type == INT_ARR else self.tr(a, env)
            return self.tr(f.body, inner)
        raise VCError(f"вызов функции '{e.name}' внутри выражения не поддерживается: используйте x = {e.name}(...);")

    def wp(self, s, q, env):
        if isinstance(s, Block):
            for st in reversed(s.statements):
                q = self.wp(st, q, env)
            return q
        if isinstance(s, Assert):
            return conj(self.tr(s.predicate, env), q)
        if isinstance(s, Assume):
            return ["=>", self.tr(s.predicate, env), q]
        if isinstance(s, If):
            c = self.tr(s.condition, env)
            w1 = self.wp(s.then_branch, q, env)
            w2 = self.wp(s.else_branch, q, env) if s.else_branch is not None else q
            return conj(["=>", c, w1], ["=>", ["not", c], w2])
        if isinstance(s, While):
            return self.wp_while(s, q, env)
        if isinstance(s, SimpleAssign):
            return self.wp_assign(s, q, env)
        if isinstance(s, TupleAssign):
            return self.wp_call([(t, self.types[t]) for t in s.targets], s.call, q, env)
        raise VCError(f"неподдерживаемый оператор {type(s).__name__}")

    def wp_assign(self, s: SimpleAssign, q, env):
        ty = self.types[s.target]
        v = s.value
        if isinstance(v, Call) and v.name == "set":                 
            _, data, ln = self.tr_arr(v.args[0], env)
            i, x = self.tr(v.args[1], env), self.tr(v.args[2], env)
            i1 = ["+", i, "1"]
            m = {s.target: ["store", data, i, x],
                 s.target + "_len": ["ite", [">", i1, ln], i1, ln]}
            return subst(q, m)
        if isinstance(v, Call) and v.name != "length" and v.name not in self.formulas:
            return self.wp_call([(s.target, ty)], v, q, env)
        m = {}
        if ty == INT_ARR:
            _, data, ln = self.tr_arr(v, env)
            m[s.target], m[s.target + "_len"] = data, ln
        else:
            m[s.target] = self.tr(v, env)
        return subst(q, m)

    def wp_call(self, targets, call: Call, q, env):
        callee = self.fns.get(call.name)
        if callee is None:
            raise VCError(f"нет определения функции '{call.name}'")
        inner = {}
        for p, a in zip(callee.params, call.args):
            inner[p.name] = self.tr_arr(a, env) if p.type == INT_ARR else self.tr(a, env)
        pre = self.tr(callee.requires, inner) if callee.requires is not None else "true"
        results, nonneg, m = [], [], {}
        for r, (target, _) in zip(callee.returns, targets):
            val = self.fresh_value(r.name, r.type)
            inner[r.name] = val
            self.bind(target, val, m)
            if isinstance(val, tuple):
                nonneg.append([">=", val[2], "0"])
        post = self.tr(callee.ensures, inner) if callee.ensures is not None else "false"
        return conj(pre, ["=>", conj(post, *nonneg), subst(q, m)])

    def modified(self, s, out: set):
        if isinstance(s, Block):
            for x in s.statements:
                self.modified(x, out)
        elif isinstance(s, If):
            self.modified(s.then_branch, out)
            if s.else_branch is not None:
                self.modified(s.else_branch, out)
        elif isinstance(s, While):
            self.modified(s.body, out)
        elif isinstance(s, SimpleAssign):
            out.add(s.target)
        elif isinstance(s, TupleAssign):
            out.update(s.targets)

    def wp_while(self, s: While, q, env):
        inv = self.tr(s.invariant, env) if s.invariant is not None else "true"
        cond = self.tr(s.condition, env)
        body_inv = self.wp(s.body, inv, env)
        inner = conj(["=>", conj(inv, cond), body_inv], ["=>", conj(inv, ["not", cond]), q])
        mods = set()
        self.modified(s.body, mods)
        havoc = {}
        for name in sorted(mods):
            self.bind(name, self.fresh_value(name, self.types[name]), havoc)
        return conj(inv, subst(inner, havoc))

    def build(self) -> str:
        fn = self.fn
        env = self.env_of_function(fn)
        pre = self.tr(fn.requires, {p.name: env[p.name] for p in fn.params}) if fn.requires is not None else "true"
        post = self.tr(fn.ensures, {v.name: env[v.name] for v in fn.params + fn.returns}) if fn.ensures is not None else "false"
        w = self.wp(fn.body, post, env)
        init = {}
        for v in fn.returns:                                 
            if v.type == INT_ARR:
                init[v.name], init[v.name + "_len"] = ZERO_ARRAY, "0"
        for u in fn.uses:
            if self.types[u.name] == INT_ARR:
                init[u.name], init[u.name + "_len"] = ZERO_ARRAY, "0"
        w = subst(w, init)
        assumptions = [pre] + [[">=", p.name + "_len", "0"] for p in fn.params if p.type == INT_ARR]
        vc = ["=>", conj(*assumptions), w]
        used = atoms(vc, set())
        lines = [f"; VC для функции {fn.name}: unsat = доказано, sat = контрпример",
                 "(set-option :produce-models true)", "(set-logic ALL)", TDIV]
        for name in sorted(self.decls):
            if name in used:
                lines.append(f"(declare-const {name} {self.decls[name]})")
        lines += [f"(assert (not {sexpr(vc)}))", "(check-sat)", "(get-model)"]
        return "\n".join(lines) + "\n"



def run_z3(smt: str, timeout: int = 30):
    z3 = shutil.which("z3")
    if z3:
        with tempfile.NamedTemporaryFile("w", suffix=".smt2", delete=False, encoding="utf-8") as f:
            f.write(smt)
            path = f.name
        try:
            proc = subprocess.run([z3, f"-T:{timeout}", "-smt2", path], capture_output=True, text=True, timeout=timeout + 10)
            out = proc.stdout.strip()
        except subprocess.TimeoutExpired:
            return "unknown", "timeout"
        finally:
            Path(path).unlink(missing_ok=True)
        first, _, rest = out.partition("\n")
        return (first.strip() if first.strip() in ("sat", "unsat", "unknown") else "unknown"), rest.strip() or out
    try:                                                     
        import z3 as z3py
    except ImportError:
        raise RuntimeError("не найден ни исполняемый файл z3, ни Python-модуль z3 (pip install z3-solver)")
    solver = z3py.Solver()
    solver.set("timeout", timeout * 1000)
    body = "\n".join(l for l in smt.splitlines() if not l.startswith(("(check-sat", "(get-model", "(set-")))
    solver.from_string(body)
    res = str(solver.check())
    return res, str(solver.model()) if res == "sat" else ""


def verify_module(module, text: str, smt_dir=None, timeout: int = 30) -> list:
    desugared = desugar_module(module)
    results = []
    for fn in sorted(desugared.functions, key=lambda f: f.pos):
        try:
            smt = FunctionVC(desugared, fn).build()
        except VCError as exc:
            results.append((fn.name, "unsupported", str(exc), ""))
            continue
        if smt_dir:
            Path(smt_dir).mkdir(parents=True, exist_ok=True)
            (Path(smt_dir) / f"{fn.name}.smt2").write_text(smt, encoding="utf-8")
        status, detail = run_z3(smt, timeout)
        results.append((fn.name, {"unsat": "verified", "sat": "counterexample"}.get(status, "unknown"), detail, smt))
    return results
