import json, os, re
from run_checks import collect, PROPS, EXTRA

L = "logs/"
read = lambda p: open(L + p, encoding="utf-8", errors="replace").read()
IDS = ["P1", "P2", "P3", "P4", "P5", "P6"]
FORM = {p[0]: p[3].replace("|", "\\|") for p in PROPS}
NU_KEY = {"G!err": "P1", "G(idle->Xreq)": "P2", "G(req->X(req|ack))": "P3",
          "G(req->Fack)": "P4", "AG(req->AFack)": "P5", "EFack": "P6"}


def parse_spin(t):
    parts = re.split(r"pan: ltl formula (\w+)", t)
    out = {"version": (re.search(r"Spin Version ([\d.]+)", t) or [0, "?"])[1]}
    for name, body in zip(parts[1::2], parts[2::2]):
        g = lambda rx, d="?": (re.search(rx, body) or [0, d])[1]
        out[name.upper()] = dict(errors=int(g(r"errors: (\d+)", -1)), stored=g(r"(\d+) states, stored"),
                                 trans=g(r"(\d+) transitions"), mem=g(r"([\d.]+)\s+total actual memory"),
                                 hashmem=g(r"([\d.]+)\s+memory used for hash"), states_mem=g(r"([\d.]+)\s+actual memory usage for states"),
                                 elapsed=g(r"elapsed time ([\d.]+) seconds"))
    return out


def parse_nusmv(t):
    out = {"version": (re.search(r"This is NuSMV ([\d.]+)", t) or [0, "?"])[1]}
    for f, v in re.findall(r"-- specification\s+(.+?)\s+is (true|false)", t):
        k = NU_KEY.get(re.sub(r"\s+", "", f))
        if k: out[k] = (v == "true")
    return out


def yn(b): return "истинна" if b else "ложна"


def ab_cell(ab, key):
    d = ab.get(key) if ab else None
    if not d or "wall_ms" not in d: return "не замерялось"
    return f"{d['wall_ms']} мс / {d['peak_rss_mb']} МБ"


def main():
    spin, nb, nm = parse_spin(read("spin_run.txt")), parse_nusmv(read("nusmv_base.txt")), parse_nusmv(read("nusmv_modified.txt"))
    ab = json.load(open(L + "ab_measure.json")) if os.path.exists(L + "ab_measure.json") else None
    py_body, py = collect()
    py_body = py_body.replace("\n## ", "\n#### ").replace("\n### ", "\n##### ")
    sp = {k: (spin[k]["errors"] == 0) for k in ("P1", "P2", "P3", "P4") if k in spin}
    R = []; w = R.append

    w("# Отчёт HW5. Темпоральные спецификации и проверка моделей\n")
    w("## 1. Модель и допущения\n")
    w("Модель - структура Крипке «запрос - ответ» из практики 9 (часть Б), fairness не вводится.\n")
    w("| Состояние | Атом | Следующие |\n|---|---|---|\n| s0 | idle | s1 |\n| s1 | req | s1, s2 |\n| s2 | ack | s0 |\n| s3 | error | s3 |\n")
    w("Начальное состояние - s0. Достижимы s0, s1, s2; s3 недостижим (в него нет переходов из достижимых состояний), поэтому в Promela он опущен. "
      "Размер модели - 4 состояния, что соответствует требованию «проверка на небольших размерах». "
      "Вариант `modified` - та же модель без перехода s1→s1 (упражнение 6 практики 9).\n")

    w("## 2. Свойства\n")
    w("| № | Вид | Описание | Формула | Где проверено |\n|---|---|---|---|---|")
    where = {"P1": "Python, Spin, NuSMV", "P2": "Python, Spin, NuSMV", "P3": "Python, Spin, NuSMV", "P4": "Python, Spin, NuSMV",
             "P5": "Python, NuSMV (CTL)", "P6": "Python, NuSMV (CTL)"}
    for p in PROPS:
        w(f"| {p[0]} | {p[1]} | {p[2]} | `{FORM[p[0]]}` | {where[p[0]]} |")
    w("\nКроме них в Python-проверщике есть два дополнительных пункта: E1 `G (req -> X ack)` (намеренно слишком сильная формула, "
      "контрпример s0,s1,s1) и E2 `EF error` (ложная ∃-формула, обоснование отсутствия пути - через множество истинности). "
      "Безопасность (G): P1–P3, живость: P4 (LTL, response) и P5 (CTL). В NuSMV проверены обе CTL-формулы (P5, P6).\n")

    w("## 3. Инструменты, опции, воспроизводимость\n")
    w("| Инструмент | Версия | Файл модели | Как запускалось |\n|---|---|---|---|")
    w(f"| Spin | {spin['version']} | `reqack.pml` | `spin -a reqack.pml; gcc -DNXT -o pan pan.c; ./pan -a -N p1..p4` (флаг `-DNXT` нужен из-за оператора X; поиск acceptance cycles; редукция частичных порядков (POR) по умолчанию; fairness выключен; хеш-таблица по умолчанию `-w24`) |")
    w(f"| NuSMV | {nb['version']} | `reqack.smv`, `reqack_modified.smv` | `NuSMV reqack.smv` (BDD-режим по умолчанию; fairness-ограничений нет) |")
    w("| Python | 3.x | `model.py`, `checker.py`, `run_checks.py` | `python3 run_checks.py`, тесты `python3 -m unittest -v` |\n")
    w("Полный прогон одной командой: `NUSMV=/путь/к/NuSMV ./run_all.sh` (Python, Spin, NuSMV, замеры, сборка этого отчёта, очистка служебных файлов). "
      "Параметров у модели нет (фиксированный граф из 4 состояний), поэтому результаты воспроизводимы дословно. "
      "Логи: `logs/results.txt` (Python), `logs/spin_run.txt`, `logs/spin_trace_p4.txt`, `logs/nusmv_base.txt`, `logs/nusmv_modified.txt`.\n")

    w("## 4. Сводка результатов (формула истинна / ложна)\n")
    w("Исходная модель:\n")
    w("| № | Python | Spin | NuSMV |\n|---|---|---|---|")
    for k in IDS:
        w(f"| {k} | {yn(py['base'][k])} | {yn(sp[k]) if k in sp else 'нет CTL в Spin'} | {yn(nb[k]) if k in nb else '?'} |")
    w("\nМодель без перехода s1→s1 (в Spin не запускалась - его модель только исходная):\n")
    w("| № | Python | NuSMV |\n|---|---|---|")
    for k in IDS:
        w(f"| {k} | {yn(py['modified'][k])} | {yn(nm[k]) if k in nm else '?'} |")
    agree = all(py["base"][k] == nb.get(k) for k in IDS) and all(py["modified"][k] == nm.get(k) for k in IDS) \
        and all(py["base"][k] == sp[k] for k in sp)
    w(f"\nТри независимые проверки {'полностью согласуются' if agree else 'РАСХОДЯТСЯ - см. таблицы'}. "
      "Причина нарушения P4 и P5 в исходной модели: петля s1→s1 позволяет повторять запрос бесконечно, не получая ответ; "
      "ответ при этом достижим (P6 истинна). Нарушение - настоящее, а не ошибка формулы, потому что fairness в модели не вводился. "
      "Без перехода s1→s1 все шесть свойств выполняются.\n")

    w("## 5. Контрпримеры и свидетельства\n")
    w("**P4 `G (req -> F ack)`, исходная модель** - бесконечная трасса: префикс s0, s1 и цикл s1→s1 (повторяется бесконечно). "
      "Это кратчайший контрпример (поиск в ширину в Python); три инструмента нашли одну и ту же трассу.\n")
    w("- Spin (`logs/spin_trace_p4.txt`): 6 шагов, цикл помечен `<<<<<START OF CYCLE>>>>>`, в цикле выполняется `st==1 -> st=1` (строки 13–14 `reqack.pml`).")
    w("- NuSMV (`logs/nusmv_base.txt`): состояния 2.1–2.4: `s0`, затем цикл на `s1` (маркер `Loop starts here`).")
    w("- **P5 `AG (req -> AF ack)`**: NuSMV выдаёт CTL-контрпример s0, затем цикл на s1 (состояния 1.1–1.3). Python показывает то же и объясняет: "
      "AG φ = ¬EF ¬φ, ¬φ = req ∧ EG ¬ack, Sat(¬φ) = {s1}, и s1 достижим из s0.")
    w("- **Свидетельство для ∃-формулы P6 `EF ack`**: путь s0, s1, s2 (Python). NuSMV для истинной ∃-формулы свидетельство не печатает, только `is true`.")
    w("- **Ложная ∃-формула E2 `EF error`** (Python): Sat(EF error) = {s3}, s0 в нём нет. Множество строится обратным замыканием от s3; "
      "ни одно достижимое состояние не имеет пути к s3, поэтому пути нет. Обоснование основано на всём множестве состояний, а не на одной неудачной попытке.")
    w("- **Таблицы итераций** (`EF ack`, `AF ack`, `EF error`, `AG !error`) приведены ниже в результатах Python; для исходной модели `AF ack = {s2}`, "
      "для модели без s1→s1 `AF ack = {s0, s1, s2}` - совпадает с ручным разбором практики 9.\n")

    w("## 6. Результаты Spin\n")
    w("| Свойство | Формула | Результат | Состояний сохранено | Переходов | Память всего, МБ | Память под состояния, МБ | Время (pan) |\n|---|---|---|---|---|---|---|---|")
    for k in ("P1", "P2", "P3", "P4"):
        s = spin[k]
        w(f"| {k} | `{FORM[k]}` | {'нет ошибок' if s['errors']==0 else 'нарушена: acceptance cycle'} | {s['stored']} | {s['trans']} | {s['mem']} | {s['states_mem']} | {s['elapsed']} с |")
    w("\nСообщение `Warning: Search not completed` у P4 - обычное: поиск остановлен после первой найденной ошибки. "
      f"Почти вся «общая память» ({spin['P1']['hashmem']} МБ) - заранее выделенная хеш-таблица по умолчанию, реальные состояния занимают около {spin['P1']['states_mem']} МБ.\n")

    w("## 7. Результаты NuSMV\n")
    w("Исходная модель: P1, P2, P3, P6 истинны; P4 и P5 ложны, для обоих выданы контрпримеры. "
      "Модель без s1→s1: все шесть спецификаций истинны (`logs/nusmv_modified.txt`). "
      "Это закрывает требование «при работе в NuSMV хотя бы одна формула в CTL» (P5 и P6).\n")

    w("## 8. A/B-сравнение Spin и NuSMV\n")
    w("Условия: одинаковые LTL-свойства P1–P4 в обоих инструментах (`reqack.pml` и `reqack.smv`), CTL (P5, P6) - только в NuSMV. Зафиксированные опции:\n")
    w("| | Spin | NuSMV |\n|---|---|---|")
    w(f"| Версия | {spin['version']} | {nb['version']} |")
    w("| Метод | явный перебор состояний, поиск acceptance cycles (вложенный DFS) | символьный, BDD (режим по умолчанию) |")
    w("| Редукция/опции | POR (по умолчанию), `-DNXT`, fairness выключен, `-w24` | BDD по умолчанию, без fairness |")
    w("| Языки спецификаций | LTL | LTL и CTL |\n")
    w("Одна таблица наблюдений:\n")
    w("| Свойство | Spin: результат | Spin: время / память | NuSMV: результат | NuSMV: время / память | Понятность трассы |\n|---|---|---|---|---|---|")
    trace = {"P4": "Spin: 6 шагов, строки Promela и переходы never claim, цикл помечен `START OF CYCLE`; NuSMV: значения переменных по состояниям, `Loop starts here`"}
    for k in ("P1", "P2", "P3", "P4"):
        s = spin[k]
        mem = f"{s['elapsed']} с / {s['mem']} МБ (pan)"
        if ab and f"spin_por_{k.lower()}" in ab: mem += f"; замер: {ab_cell(ab, 'spin_por_' + k.lower())}"
        w(f"| {k} | {yn(sp[k])} | {mem} | {yn(nb[k])} | {'файл целиком: ' + ab_cell(ab, 'nusmv_bdd') if (ab and k == 'P1') else ('(тот же запуск)' if ab else 'не замерялось')} | {trace.get(k, 'контрпример не нужен')} |")
    w(f"| P5 (CTL) | не поддерживается | - | {yn(nb['P5'])} | {'(тот же запуск)' if ab else 'не замерялось'} | CTL-контрпример: s0, цикл на s1 |")
    w(f"| P6 (CTL) | не поддерживается | - | {yn(nb['P6'])} | {'(тот же запуск)' if ab else 'не замерялось'} | для истинной ∃-формулы свидетельство не печатается |\n")
    if ab:
        w("Замеры (`ab_measure.py`, медиана времени и максимум пиковой памяти за несколько запусков; время включает запуск процесса):\n")
        w("| Режим | Команда | Время / пик памяти |\n|---|---|---|")
        for key, title in (("spin_por_p4", "Spin, POR, P4"), ("spin_bitstate_p4", "Spin, bitstate (`-DBITSTATE`), P4"),
                           ("nusmv_bdd", "NuSMV, BDD, все 6 спецификаций"), ("nusmv_bmc", "NuSMV, SAT/BMC (`-bmc -bmc_length 10`)")):
            d = ab.get(key, {})
            w(f"| {title} | `{d.get('cmd', '-')}` | {ab_cell(ab, key)}{' (ошибка: ' + d['error'] + ')' if 'error' in d else ''} |")
        w("")
    else:
        w("Точные замеры времени и пиковой памяти NuSMV и режимов bitstate/BMC в этот прогон не входили; их собирает `ab_measure.py` (входит в `run_all.sh`), "
          "после чего `python3 build_report.py` добавит их в эту таблицу. Для Spin использованы значения, которые печатает сам `pan`.\n")
    w("Наблюдения:\n")
    w("- Вердикты Spin и NuSMV по P1–P4 совпадают с Python-проверщиком, трассы нарушения P4 совпадают по сути (s0, цикл на s1).")
    w("- На модели из 4 состояний время обоих инструментов ничтожно, разницу в производительности такая модель не показывает. "
      "Память Spin определяется размером хеш-таблицы по умолчанию, а не числом состояний.")
    w("- Трасса NuSMV читается проще: печатаются значения переменных модели, и сразу видно, что `st` остаётся `s1` в цикле (неизменившиеся переменные не повторяются). "
      "Трасса Spin ближе к исходному коду, но содержит служебные шаги never claim; в ней нужно сопоставлять строки Promela с состояниями.")
    w("- NuSMV проверяет и LTL, и CTL одним запуском и даёт CTL-контрпример; Spin работает только с LTL, зато трасса привязана к строкам модели.\n")

    w("## 9. Соответствие требованиям задания\n")
    w("| Требование | Выполнено |\n|---|---|\n"
      "| Модель из P08/P09, воспроизводимость, параметры/ограничения указаны | да: раздел 1, 3 |\n"
      "| 4–6 свойств: ≥3 безопасности (G), 1–2 живости; в NuSMV ≥1 CTL | да: P1–P3, P4–P5; CTL P5–P6 в NuSMV |\n"
      "| Модель в Promela или NuSMV | да: оба (`reqack.pml`, `reqack.smv`, `reqack_modified.smv`) |\n"
      "| Свойства подписаны (текст + формула) | да: раздел 2 |\n"
      "| Логи/трассы сохранены | да: `logs/` |\n"
      "| Контрпримеры, сокращение, обоснование ∃-формул | да: раздел 5 (кратчайшие контрпримеры; ложная `EF error` обоснована множеством истинности) |\n"
      "| Опции уменьшения состояния описаны | да: использован POR (по умолчанию); bitstate и SAT/BMC - необязательные эксперименты, запускаются через `ab_measure.py`, раздел 8 |\n"
      "| A/B: те же LTL в обоих, CTL только в NuSMV, одна таблица, флаги | да: раздел 8 |\n"
      "| Файлы модели, команды запуска, отчёт | да: `README.md`, `run_all.sh`, `REPORT.md` |\n")

    w("## 10. Состав архива и служебные файлы\n")
    w("Spin при запуске генерирует `pan`, `pan.c`, `pan.h`, `pan.b`, `pan.m`, `pan.p`, `pan.t`, `_spin_nvr.tmp`, `reqack.pml.trail`; "
      "это служебные файлы верификатора, они воспроизводятся командой `spin -a reqack.pml` и компиляцией, поэтому из сдаваемого архива удалены "
      "(текст трассы сохранён в `logs/spin_trace_p4.txt`). Также удалены `__pycache__` и служебная папка macOS `__MACOSX`. "
      "`run_all.sh` после прогона сам удаляет эти файлы.\n")

    w("---\n# Приложение. Подробные результаты Python-проверщика\n")
    w("Таблицы итераций, множества истинности, контрпримеры и свидетельства по обеим моделям (то же содержимое в `logs/results.txt`).\n")
    w(py_body)
    open("REPORT.md", "w", encoding="utf-8").write("\n".join(R) + "\n")
    print("REPORT.md собран; согласованность инструментов:", agree)


if __name__ == "__main__":
    main()
