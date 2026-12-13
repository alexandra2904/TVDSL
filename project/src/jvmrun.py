from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from jvmgen import generate_classes
from optimize import optimize_program
from pipeline import front_end, build_ir
from validate import validate_program

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_DIR = ROOT / "runtime"
RUNTIME_JAR = RUNTIME_DIR / "funny-runtime.jar"


def default_class_name(path) -> str:
    stem = re.sub(r"[^A-Za-z0-9]", "", Path(path).stem) or "Module"
    return stem[0].upper() + stem[1:] if stem[0].isalpha() else "M" + stem


def compile_jvm(text: str, lexer, enabled: set, class_name: str,
                runtime_asserts: bool = False, record_returns: bool = False):
    """-> (файлы {имя: байты}, предупреждения, ошибки)"""
    module, errors = front_end(text, lexer)
    if errors:
        return None, [], errors
    warnings = []
    before = build_ir(module, runtime_asserts, warnings, text)
    program = optimize_program(before, enabled)
    problems = validate_program(program)
    if problems:
        return None, warnings, ["INTERNAL IR ERROR: " + p for p in problems]
    return generate_classes(program, class_name, record_returns), warnings, []


def write_classes(files: dict, out_dir, copy_runtime: bool = True) -> list:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name, data in files.items():
        (out / name).write_bytes(data)
        written.append(out / name)
    if copy_runtime and RUNTIME_JAR.exists():
        shutil.copy(RUNTIME_JAR, out / RUNTIME_JAR.name)
    return written


def _driver_ready() -> bool:
    cls = RUNTIME_DIR / "FunnyRun.class"
    if cls.exists():
        return True
    javac = shutil.which("javac")
    if javac is None:
        return False
    subprocess.run([javac, "--release", "8", "-cp", str(RUNTIME_JAR), "-d", str(RUNTIME_DIR),
                    str(RUNTIME_DIR / "FunnyRun.java")], check=True, capture_output=True)
    return cls.exists()


def format_arg(value) -> str:
    return json.dumps(value).replace(" ", "")


def run_on_jvm(out_dir, class_name: str, func: str, args: list, timeout: int = 30):
    java = shutil.which("java")
    if java is None:
        raise RuntimeError("java не найдена в PATH")
    if not _driver_ready():
        raise RuntimeError("нет runtime/FunnyRun.class и javac для его сборки")
    sep = ";" if __import__("os").name == "nt" else ":"
    cp = sep.join([str(out_dir), str(RUNTIME_JAR), str(RUNTIME_DIR)])
    cmd = [java, "-cp", cp, "FunnyRun", class_name, func] + [format_arg(a) for a in args]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    line = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    return _decode(line, proc)


def _decode(line, proc=None):
    if line.startswith("RESULT "):
        return "result", line[len("RESULT "):]
    if line.startswith("EXCEPTION "):
        return "exception", line[len("EXCEPTION "):]
    detail = (proc.stderr.strip() or proc.stdout.strip()) if proc else line
    raise RuntimeError(f"сбой запуска JVM: {line or detail}\n{detail}")


def run_batch_on_jvm(out_dir, class_name: str, calls: list, timeout: int = 60):
    java = shutil.which("java")
    if java is None or not _driver_ready():
        raise RuntimeError("нужны java и runtime/FunnyRun.class")
    sep = ";" if __import__("os").name == "nt" else ":"
    cp = sep.join([str(out_dir), str(RUNTIME_JAR), str(RUNTIME_DIR)])
    stdin = "".join(f"{f} {' '.join(format_arg(a) for a in args)}\n" for f, args in calls)
    proc = subprocess.run([java, "-cp", cp, "FunnyRun", class_name, "-"], input=stdin,
                          capture_output=True, text=True, timeout=timeout)
    lines = proc.stdout.strip().splitlines()
    if len(lines) != len(calls):
        raise RuntimeError(f"JVM вернула {len(lines)} строк вместо {len(calls)}: {proc.stderr.strip() or proc.stdout}")
    return [_decode(l) for l in lines]
