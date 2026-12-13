from __future__ import annotations

import json
import tempfile
from pathlib import Path

from interp import IRRuntimeError, run_function
from jvmrun import compile_jvm, write_classes, run_batch_on_jvm, default_class_name
from optimize import parse_opt_spec
from pipeline import compile_text
from desugar import desugar_module, unparse_module

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"

EXC_OF_IR = (("деление на ноль", "java.lang.ArithmeticException"),
             ("выход за границы", "java.lang.ArrayIndexOutOfBoundsException"),
             ("отрицательному индексу", "java.lang.ArrayIndexOutOfBoundsException"),
             ("assert violated", "java.lang.IllegalStateException"),
             ("assume violated", "java.lang.IllegalStateException"))


def show_value(v) -> str:
    if isinstance(v, list):
        return "[" + ", ".join(str(x) for x in v) + "]"
    return str(v)


def show_result(values) -> str:
    return show_value(values[0]) if len(values) == 1 else "(" + ", ".join(show_value(v) for v in values) + ")"


def interp_outcome(program, func, args):
    try:
        return "result", show_result(run_function(program, func, args))
    except IRRuntimeError as exc:
        for needle, cls in EXC_OF_IR:
            if needle in str(exc):
                return "exception", cls
        return "exception", str(exc)


def _run_case(text, lexer, name, case, opt):
    flags = case.get("flags", {})
    class_name = case.get("class") or (default_class_name(case["file"]) if "file" in case else "T")
    enabled = parse_opt_spec(opt)
    files, _, errors = compile_jvm(text, lexer, enabled, class_name,
                                   flags.get("runtime_asserts", False), flags.get("record_returns", False))
    if errors:
        return [f"{opt}: ошибка компиляции: {errors[0]}"]
    problems = []
    with tempfile.TemporaryDirectory(prefix="funny_t_") as out:
        write_classes(files, out)
        for need in case.get("expect_classes", []):
            if need not in files:
                problems.append(f"{opt}: не сгенерирован класс {need}")
        calls = case["calls"]
        outcomes = run_batch_on_jvm(out, class_name, [(c["func"], c["args"]) for c in calls])
        _, program, _ = compile_text(text, lexer, enabled, flags.get("runtime_asserts", False))
        for c, (kind, value) in zip(calls, outcomes):
            label = f"{c['func']}({', '.join(json.dumps(a) for a in c['args'])})"
            if "exception" in c:
                exp_kind, exp = "exception", c["exception"]
                ok = kind == "exception" and value.split(":")[0] == exp
            else:
                exp_kind, exp = "result", c["expect"]
                ok = kind == "result" and value == exp
            if not ok:
                problems.append(f"{opt}: {label}: ожидалось {exp_kind} {exp!r}, JVM дала {kind} {value!r}")
            ikind, ivalue = interp_outcome(program, c["func"], c["args"])
            jvm_cmp = value.split(":")[0] if kind == "exception" else value
            if (ikind, ivalue) != (kind, jvm_cmp):
                problems.append(f"{opt}: {label}: JVM ({kind} {jvm_cmp!r}) расходится с интерпретатором IR ({ikind} {ivalue!r})")
    return problems


def run_jvm_tests(lexer) -> int:
    tests = json.loads((TESTS / "jvm_tests.json").read_text(encoding="utf-8"))["tests"]
    passed = 0
    for case in tests:
        name = case["name"]
        problems = []
        if "compile_error" in case:
            files, _, errors = compile_jvm(case["source"], lexer, parse_opt_spec("all"), "T")
            if files is not None:
                problems.append("ожидалась ошибка компиляции, но .class сгенерирован")
            elif not any(case["compile_error"] in e for e in errors):
                problems.append(f"ни одна ошибка не содержит {case['compile_error']!r}: {errors}")
        else:
            text = (TESTS / case["file"]).read_text(encoding="utf-8") if "file" in case else case["source"]
            for opt in case.get("opts", ["all", "none"]):     
                problems += _run_case(text, lexer, name, case, opt)
        print(f"[{'PASS' if not problems else 'FAIL'}] {name}")
        for p in problems:
            print("       " + p)
        passed += not problems
    print(f"\n{passed}/{len(tests)} jvm tests passed.")
    return 0 if passed == len(tests) else 1


def run_desugar_tests(lexer) -> int:
    from pipeline import front_end
    tests = json.loads((TESTS / "desugar_tests.json").read_text(encoding="utf-8"))["tests"]
    passed = 0
    for case in tests:
        module, errors = front_end(case["input"], lexer)
        actual = unparse_module(desugar_module(module)).strip() if not errors else "; ".join(errors)
        ok = actual == case["expected"].strip()
        print(f"[{'PASS' if ok else 'FAIL'}] {case['name']}")
        if not ok:
            print("       actual:   " + repr(actual))
            print("       expected: " + repr(case["expected"]))
        passed += ok
    print(f"\n{passed}/{len(tests)} desugar tests passed.")
    return 0 if passed == len(tests) else 1
