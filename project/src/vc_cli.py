from __future__ import annotations

import re
from pathlib import Path

from parser import offset_to_line_col
from pipeline import front_end
from vc import verify_module

ROOT = Path(__file__).resolve().parents[1]
SMT_DIR = ROOT / "output" / "smt"


def _verify_file(path: Path, lexer, timeout: int, show_model: bool):
    text = path.read_text(encoding="utf-8")
    module, errors = front_end(text, lexer)
    if errors:
        kind = "semantic-error" if errors[0].startswith("SEMANTIC") else "syntax-error"
        return kind, ["  " + e for e in errors]
    lines, statuses = [], []
    for name, status, detail, _ in verify_module(module, text, SMT_DIR / path.stem, timeout):
        statuses.append(status)
        label = {"verified": "доказано (unsat)", "counterexample": "НЕ доказано, контрпример (sat)",
                 "unknown": "unknown", "unsupported": "не поддерживается"}[status]
        lines.append(f"  {name}: {label}")
        if status == "counterexample" and show_model:
            lines += ["    " + l for l in detail.splitlines()]
        elif status in ("unknown", "unsupported"):
            lines.append("    " + detail)
    if "unsupported" in statuses or "unknown" in statuses:
        return "unknown", lines
    return ("verified" if all(s == "verified" for s in statuses) else "counterexample"), lines


def verify_command(files, lexer, timeout, show_model=True) -> int:
    worst = 0
    for f in files:
        status, lines = _verify_file(Path(f), lexer, timeout, show_model)
        print(f"{f}: {status}")
        print("\n".join(lines))
        worst = max(worst, 0 if status == "verified" else 1)
    print(f"SMT-LIB файлы: {SMT_DIR}")
    return worst


def verifyall_command(directory, lexer, timeout) -> int:
    paths = sorted(Path(directory).glob("*.funny"))
    ok = 0
    print(f"{'файл':<34}{'ожидание':<18}{'результат':<18}")
    for p in paths:
        m = re.search(r"//\s*expect:\s*([\w-]+)", p.read_text(encoding="utf-8"))
        expected = m.group(1) if m else "verified"
        status, lines = _verify_file(p, lexer, timeout, show_model=False)
        good = status == expected
        ok += good
        print(f"{p.name:<34}{expected:<18}{status:<18}{'PASS' if good else 'FAIL'}")
        if not good:
            print("\n".join(lines))
    print(f"\n{ok}/{len(paths)} verification checks as expected.")
    return 0 if ok == len(paths) else 1
