from __future__ import annotations

import copy

from ast_nodes import (
    IntLiteral, BoolLiteral, Var, ArrayAccess, Call, UnaryOp, BinOp, Quantifier,
    Block, If, While, Assert, Assume, SimpleAssign, ArrayAssign, TupleAssign,
    FunctionDef, FormulaDef, Module,
)

INT_ARR = "int[]"


def desugar_stmt(s):
    if isinstance(s, ArrayAssign):
        base = s.target.base
        update = Call("set", [Var(base.name, base.pos, base.ty), s.target.index, s.value], s.pos, INT_ARR)
        return SimpleAssign(base.name, update, s.pos)
    if isinstance(s, Block):
        return Block([desugar_stmt(x) for x in s.statements], s.pos)
    if isinstance(s, If):
        return If(s.condition, desugar_stmt(s.then_branch),
                  desugar_stmt(s.else_branch) if s.else_branch is not None else None, s.pos)
    if isinstance(s, While):
        return While(s.condition, s.invariant, desugar_stmt(s.body), s.pos)
    return s


def desugar_module(module: Module) -> Module:
    out = copy.deepcopy(module)
    for fn in out.functions:
        fn.body = desugar_stmt(fn.body)
    return out



_PREC = {"->": 1, "or": 2, "and": 3, "==": 5, "!=": 5, "<": 5, "<=": 5, ">": 5, ">=": 5,
         "+": 6, "-": 6, "*": 7, "/": 7}


def unparse_expr(e, parent: int = 0, right: bool = False) -> str:
    if isinstance(e, IntLiteral):
        return str(e.value)
    if isinstance(e, BoolLiteral):
        return "true" if e.value else "false"
    if isinstance(e, Var):
        return e.name
    if isinstance(e, ArrayAccess):
        return f"{unparse_expr(e.base)}[{unparse_expr(e.index)}]"
    if isinstance(e, Call):
        return f"{e.name}({', '.join(unparse_expr(a) for a in e.args)})"
    if isinstance(e, Quantifier):
        return f"{e.kind}({e.var.name}: {e.var.type} | {unparse_expr(e.body)})"
    if isinstance(e, UnaryOp):
        if e.op == "not":
            text, p = "not " + unparse_expr(e.operand, 4), 4
        else:
            text, p = "-" + unparse_expr(e.operand, 8), 8
        return f"({text})" if p < parent else text
    if isinstance(e, BinOp):
        p = _PREC[e.op]
        if e.op == "->":
            text = f"{unparse_expr(e.left, p + 1)} -> {unparse_expr(e.right, p)}"
        else:
            text = f"{unparse_expr(e.left, p)} {e.op} {unparse_expr(e.right, p + 1)}"
        return f"({text})" if p < parent else text
    raise TypeError(type(e).__name__)


def unparse_stmt(s, ind: int = 0) -> list:
    pad = "  " * ind
    if isinstance(s, Block):
        lines = [pad + "{"]
        for x in s.statements:
            lines += unparse_stmt(x, ind + 1)
        return lines + [pad + "}"]
    if isinstance(s, SimpleAssign):
        return [f"{pad}{s.target} = {unparse_expr(s.value)};"]
    if isinstance(s, ArrayAssign):
        return [f"{pad}{unparse_expr(s.target)} = {unparse_expr(s.value)};"]
    if isinstance(s, TupleAssign):
        return [f"{pad}{', '.join(s.targets)} = {unparse_expr(s.call)};"]
    if isinstance(s, Assert):
        return [f"{pad}assert {unparse_expr(s.predicate)};"]
    if isinstance(s, Assume):
        return [f"{pad}assume {unparse_expr(s.predicate)};"]
    if isinstance(s, If):
        lines = [f"{pad}if ({unparse_expr(s.condition)})"] + unparse_stmt(s.then_branch, ind + 1)
        if s.else_branch is not None:
            lines += [pad + "else"] + unparse_stmt(s.else_branch, ind + 1)
        return lines
    if isinstance(s, While):
        head = f"{pad}while ({unparse_expr(s.condition)})"
        if s.invariant is not None:
            head += f" invariant {unparse_expr(s.invariant)}"
        return [head] + unparse_stmt(s.body, ind + 1)
    raise TypeError(type(s).__name__)


def unparse_function(fn: FunctionDef) -> str:
    vd = lambda items: ", ".join(f"{v.name}: {v.type}" for v in items)
    head = f"{fn.name}({vd(fn.params)})"
    if fn.requires is not None:
        head += f" requires {unparse_expr(fn.requires)}"
    head += f" returns {vd(fn.returns)}"
    if fn.ensures is not None:
        head += f" ensures {unparse_expr(fn.ensures)}"
    if fn.uses:
        head += " uses " + ", ".join(u.name + (f": {u.type}" if u.type else "") for u in fn.uses)
    return "\n".join([head] + unparse_stmt(fn.body))


def unparse_module(module: Module) -> str:
    parts = []
    for item in sorted(module.functions + module.formulas, key=lambda d: d.pos):
        if isinstance(item, FormulaDef):
            parts.append(f"{item.name}({', '.join(f'{p.name}: {p.type}' for p in item.params)}) => {unparse_expr(item.body)}")
        else:
            parts.append(unparse_function(item))
    return "\n\n".join(parts) + "\n"



def subst_expr(e, env: dict):
    if isinstance(e, Var):
        return copy.deepcopy(env[e.name]) if e.name in env else e
    if isinstance(e, (IntLiteral, BoolLiteral)):
        return e
    if isinstance(e, ArrayAccess):
        return ArrayAccess(subst_expr(e.base, env), subst_expr(e.index, env), e.pos, e.ty)
    if isinstance(e, Call):
        return Call(e.name, [subst_expr(a, env) for a in e.args], e.pos, e.ty)
    if isinstance(e, UnaryOp):
        return UnaryOp(e.op, subst_expr(e.operand, env), e.pos, e.ty)
    if isinstance(e, BinOp):
        return BinOp(e.op, subst_expr(e.left, env), subst_expr(e.right, env), e.pos, e.ty)
    if isinstance(e, Quantifier):
        inner = {k: v for k, v in env.items() if k != e.var.name}
        return Quantifier(e.kind, e.var, subst_expr(e.body, inner), e.pos, e.ty)
    raise TypeError(type(e).__name__)


def inline_formulas(e, formulas: dict):
    if isinstance(e, Call):
        args = [inline_formulas(a, formulas) for a in e.args]
        if e.name in formulas:
            f = formulas[e.name]
            body = subst_expr(f.body, {p.name: a for p, a in zip(f.params, args)})
            return inline_formulas(body, formulas)
        return Call(e.name, args, e.pos, e.ty)
    if isinstance(e, ArrayAccess):
        return ArrayAccess(inline_formulas(e.base, formulas), inline_formulas(e.index, formulas), e.pos, e.ty)
    if isinstance(e, UnaryOp):
        return UnaryOp(e.op, inline_formulas(e.operand, formulas), e.pos, e.ty)
    if isinstance(e, BinOp):
        return BinOp(e.op, inline_formulas(e.left, formulas), inline_formulas(e.right, formulas), e.pos, e.ty)
    if isinstance(e, Quantifier):
        return Quantifier(e.kind, e.var, inline_formulas(e.body, formulas), e.pos, e.ty)
    return e


def has_quantifier(e) -> bool:
    if isinstance(e, Quantifier):
        return True
    if isinstance(e, ArrayAccess):
        return has_quantifier(e.base) or has_quantifier(e.index)
    if isinstance(e, Call):
        return any(has_quantifier(a) for a in e.args)
    if isinstance(e, UnaryOp):
        return has_quantifier(e.operand)
    if isinstance(e, BinOp):
        return has_quantifier(e.left) or has_quantifier(e.right)
    return False
