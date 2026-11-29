# HW5. Темпоральные спецификации и проверка моделей

Модель: «запрос - ответ» (s0{idle}→s1; s1{req}→s1,s2; s2{ack}→s0; s3{error}→s3), без fairness.
Вариант `modified` - без перехода s1→s1. Проверено тремя способами: Spin 6.5.2, NuSMV 2.6.0 и собственный проверщик на Python.

## Файлы
| Файл | Назначение |
|---|---|
| `REPORT.md` | итоговый отчёт (собирается `build_report.py` из логов) |
| `reqack.pml` | модель и LTL-свойства P1–P4 для Spin |
| `reqack.smv`, `reqack_modified.smv` | модель и свойства P1–P6 (LTL + CTL) для NuSMV |
| `model.py`, `checker.py`, `run_checks.py` | проверщик на Python: CTL (неподвижные точки), LTL-шаблоны, контрпримеры, таблицы итераций |
| `test_all.py` | автотесты проверщика |
| `ab_measure.py` | замер времени/памяти для A/B (Spin POR и bitstate, NuSMV BDD и BMC) |
| `build_report.py` | сборка `REPORT.md` из `logs/` |
| `run_all.sh` | полный прогон одной командой |
| `logs/` | выводы Spin (`spin_run.txt`, `spin_trace_p4.txt`), NuSMV (`nusmv_base.txt`, `nusmv_modified.txt`), Python (`results.txt`), замеры (`ab_measure.json`) |

## Команды
Всё сразу (Python, Spin, NuSMV, замеры, отчёт, очистка):

    NUSMV=~/Downloads/NuSMV-2.6.0-Darwin/bin/NuSMV ./run_all.sh

По отдельности:

    python3 run_checks.py && python3 -m unittest -v      # Python-проверщик и тесты
    spin -a reqack.pml && gcc -DNXT -o pan pan.c
    for p in p1 p2 p3 p4; do ./pan -a -N $p; done       # Spin 
    spin -t -p reqack.pml                                # трасса контрпримера P4
    NuSMV reqack.smv                                     # NuSMV, исходная модель
    NuSMV reqack_modified.smv                            # NuSMV, модель без s1→s1
    python3 ab_measure.py && python3 build_report.py     # замеры для A/B и пересборка отчёта

## Ожидаемые результаты
Исходная модель: P1, P2, P3, P6 истинны; P4 и P5 ложны (контрпример: s0, затем цикл на s1). Модель без s1→s1: все свойства истинны.


