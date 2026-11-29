import io, os, time
from model import Graph, VARIANTS
from checker import *

PROPS = [
    ("P1", "безопасность", "Состояние ошибки никогда не достигается",
     "G !error", ("inv", lambda a: not a["error"])),
    ("P2", "безопасность", "Из состояния ожидания (idle) следующим шагом всегда отправляется запрос",
     "G (idle -> X req)", ("next", lambda a, b: not a["idle"] or b["req"])),
    ("P3", "безопасность", "После запроса следующим шагом либо запрос повторяется, либо приходит ответ (ack приходит только после req)",
     "G (req -> X (req | ack))", ("next", lambda a, b: not a["req"] or b["req"] or b["ack"])),
    ("P4", "живость (LTL)", "Каждый запрос когда-нибудь получает ответ (fairness не вводится)",
     "G (req -> F ack)", ("resp", lambda a: a["req"], lambda a: a["ack"])),
    ("P5", "живость (CTL, AG/AF)", "Из любого достижимого состояния запрос на всех путях приводит к ответу",
     "AG (req -> AF ack)", ("ctl", AG(IMP(AP("req"), AF(AP("ack")))))),
    ("P6", "CTL, ∃ (EF)", "Ответ достижим: существует путь, на котором наступает ack",
     "EF ack", ("ctl", EF(AP("ack")))),
]
EXTRA = [
    ("E1", "эксперимент: слишком сильная формула", "Ответ приходит СРАЗУ на следующем шаге после запроса",
     "G (req -> X ack)", ("next", lambda a, b: not a["req"] or b["ack"])),
    ("E2", "CTL, ∃ (ложная формула)", "Состояние ошибки достижимо (двойственно P1: AG !error ≡ ¬EF error)",
     "EF error", ("ctl", EF(AP("error")))),
]


def tr(g, path, mark_loop=False):
    return [f"    {k}: {g.fmt(u)}" for k, u in enumerate(path)]


def table(g, title, kind, target, w):
    it = lfp_table(g, kind, target)
    w(f"- {title}")
    for k, z in enumerate(it):
        w(f"  - Z{k} = {g.names_of(z)}")
    w(f"  - итог: {g.names_of(it[-1])}")
    return it[-1]


def run(variant, w):
    g = Graph(variant); c = CTL(g)
    w(f"\n## Модель: {variant}\n")
    w("Переходы: " + "; ".join(f"{g.names[u]}→{','.join(g.names[v] for v,_ in g.succ[u])}" for u in range(len(g))))
    w(f"\nДостижимые из s0: {g.names_of(g.reach)}. "
      f"Недостижимые: {g.names_of(set(range(len(g))) - g.reach) or '{}'} "
      "(s3 с атомом error изолирован: в него нет переходов из достижимых состояний, поэтому он не влияет на проверку из s0).\n")
    w("### Множества истинности (таблицы итераций)\n")
    ef_ack = table(g, "EF ack (добавляем состояния хотя бы с одним преемником в Z)", "EF", c.sat(AP("ack")), w)
    af_ack = table(g, "AF ack (добавляем состояния, все преемники которых в Z)", "AF", c.sat(AP("ack")), w)
    ef_err = table(g, "EF error", "EF", c.sat(AP("error")), w)
    w(f"- AG !error = дополнение EF error = {g.names_of(set(range(len(g))) - ef_err)}")
    assert af_ack == c.sat(AF(AP("ack"))) and ef_ack == c.sat(EF(AP("ack")))  
    w("\n### Свойства\n")
    res = {}
    for pid, kind, desc, f, spec in PROPS + EXTRA:
        t = time.perf_counter(); lines = []
        if spec[0] == "inv": ce = check_invariant(g, spec[1]); ok = ce is None
        elif spec[0] == "next": ce = check_next(g, spec[1]); ok = ce is None
        elif spec[0] == "resp": ce = check_response(g, spec[1], spec[2]); ok = ce is None
        else: ok = c.holds(spec[1]); ce = None
        t = time.perf_counter() - t
        res[pid] = ok
        w(f"- **{pid}** [{kind}] {desc}\n  - формула: `{f}`\n  - результат: **{('ИСТИННА' if ok else 'ЛОЖНА') if '∃' in kind else ('ВЫПОЛНЯЕТСЯ' if ok else 'НАРУШАЕТСЯ')}** ({t*1000:.2f} мс)")
        if spec[0] in ("inv", "next") and ce:
            w(f"  - контрпример (кратчайший, BFS), конечный префикс:"); [w(x) for x in tr(g, ce)]
        if spec[0] == "resp" and ce:
            pre, cyc = ce
            w("  - контрпример - бесконечная трасса: префикс + повторяемый цикл")
            w("    префикс:"); [w(x) for x in tr(g, pre)]
            w("    цикл (после последнего состояния возврат в первое состояние цикла):"); [w(x) for x in tr(g, cyc)]
        if spec[0] == "ctl":
            form = spec[1]; s = c.sat(form)
            w(f"  - Sat(φ) = {g.names_of(s)}; s0 {'∈' if ok else '∉'} Sat(φ)")
            if form == AG(IMP(AP("req"), AF(AP("ack")))):
                bad = c.sat(AND(AP("req"), EG(NOT(AP("ack")))))
                w(f"  - AG φ = ¬EF ¬φ; ¬φ = req ∧ EG ¬ack, Sat(¬φ) = {g.names_of(bad)}"
                  + ("" if bad else " (пусто, нарушений нет)"))
                if bad:
                    p = c.path_eu(0, ("true",), AND(AP("req"), EG(NOT(AP("ack")))))
                    pre, cyc = lasso_in(g, p[-1], c.sat(EG(NOT(AP("ack")))))
                    w("  - контрпример: достижимое req-состояние, из которого есть путь без ack:")
                    w("    префикс:"); [w(x) for x in tr(g, p + pre[1:])]
                    w("    цикл:"); [w(x) for x in tr(g, cyc)]
            if form[0] == "EU" and form[1] == ("true",):
                if ok:
                    p = c.path_eu(0, form[1], form[2])
                    w("  - свидетельство (кратчайший путь):"); [w(x) for x in tr(g, p)]
                else:
                    w("  - обоснование отсутствия пути: Sat(цель) = " + g.names_of(c.sat(form[2])) +
                      f"; обратное замыкание (EF) = {g.names_of(s)}; s0 в нём нет. Так как EF φ = множество состояний, "
                      "из которых цель достижима, ни одно достижимое состояние не имеет пути к цели "
                      "(рассмотрен весь граф, а не один неудачный путь).")
    return res


def collect():
    buf = io.StringIO(); w = lambda s="": buf.write(s + "\n")
    res = {v: run(v, w) for v in VARIANTS}
    return buf.getvalue(), res


def main():
    body, res = collect()
    b, m = res["base"], res["modified"]
    out = ["# Результаты Python-проверщика (model.py + checker.py)\n",
           "Модель: «запрос - ответ» из P09-Б (fairness не вводится). CTL - неподвижные точки, "
           "LTL-шаблоны G p, G(p→X q), G(p→F q) - поиск лассо.\n", body, "\n## Выводы\n",
           f"- Исходная модель: P1–P3 {'выполняются' if all(b[k] for k in ('P1','P2','P3')) else 'нарушены'}; "
           f"P4/P5 {'выполняются' if b['P4'] and b['P5'] else 'НАРУШАЮТСЯ'} (петля s1→s1: запрос можно повторять бесконечно); "
           f"P6 {'истинна' if b['P6'] else 'ложна'}.",
           "- E1 (`G (req → X ack)`) нарушается на префиксе s0,s1,s1: формула сильнее требования.",
           f"- Модель без s1→s1: P4 {'выполняется' if m['P4'] else 'нарушается'}, P5 {'выполняется' if m['P5'] else 'нарушается'}."]
    text = "\n".join(out) + "\n"
    print(text)
    os.makedirs("logs", exist_ok=True)
    open("logs/results.txt", "w", encoding="utf-8").write(text)  
    return res


if __name__ == "__main__":
    main()
