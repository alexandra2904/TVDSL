# Funny → JVM

Компилятор языка Funny в байт-код JVM (Python 3.10+, без внешних библиотек для компиляции).
Конвейер: лексер (ДКА из regex) → парсер → семантика/вывод типов → IR (TAC) + CFG → оптимизации → **JVM `.class`**.
Бонус: **верификация** (wp → SMT-LIB → Z3), **runtime assert/assume по флагу**, **record для многозначного возврата**.

## Требования
* Python 3.10+; Java 8+ (запуск `.class`); для бонуса верификации — Z3 (`pip install z3-solver` или бинарник `z3` в PATH).
* `runtime/funny-runtime.jar` — предоставленный `ImmutableIntArray`; `runtime/FunnyRun.class` — готовый драйвер запуска
  (исходник `FunnyRun.java`, при отсутствии `.class` собирается через `javac`).

## Команды (из каталога `src/`)
```python
### сборка и фронтенд 
python3 main.py build                                   # собрать автомат лексера (output/)
python3 main.py check --file F.funny                    # лексика + синтаксис + типы/семантика
python3 main.py ast --file F.funny                      # AST
python3 main.py desugar --file ../samples/arrays.funny  # a[i] = v  ->  a = set(a, i, v)
python3 main.py ir --file F.funny [--opt none|all|constprop,algebra,dce] [--dot DIR]   # IR/CFG/оптимизации

### компиляция в JVM 
python3 main.py compile --file ../samples/arith.funny --out out      # -> out/Arith.class + funny-runtime.jar
python3 main.py compile --file F.funny --out out --class-name MyMod  # свое имя класса
python3 main.py compile --file F.funny --out out --opt none          # без оптимизаций

### запуск на JVM 
python3 main.py exec --file ../samples/arith.funny --func divmod --args=17,5      # результат: (3, 2)
python3 main.py exec --file ../samples/arith.funny --func divmod --args=1,0       # исключение: ArithmeticException
python3 main.py exec --file ../samples/arrays.funny --func growarray              # результат: [42, 0, 0, 17]
python3 main.py exec --file ../samples/arrays.funny --func get --args="[5,6,7],3" # исключение: ArrayIndexOutOfBounds
python3 main.py exec --file ../samples/arrays.funny --func put --args=-1          # исключение: запись по отриц. индексу
python3 main.py exec --file ../samples/arrays.funny --func sumarr --args="[1,2,3]" # результат: 6

### бонус: runtime assert/assume по флагу 
python3 main.py exec --file ../samples/asserts.funny --func chk --args=-1                      # без флага: результат: -2
python3 main.py exec --file ../samples/asserts.funny --func chk --args=-1 --runtime-asserts    # с флагом: IllegalStateException

### бонус: record вместо int[] для многозначного возврата 
python3 main.py compile --file ../samples/arith.funny --out out --record-returns   # + out/Arith$divmodResult.class
python3 main.py exec --file ../samples/arith.funny --func divmod --args=17,5 --record-returns

### бонус: верификация (wp -> SMT-LIB -> Z3) 
python3 main.py verify ../tests/vc/reverse.funny        # unsat = доказано
python3 main.py verify ../tests/vc/bad_post.funny       # sat = контрпример (модель Z3)
python3 main.py verifyall                               # массовая проверка tests/vc/*.funny

### тесты 
python3 main.py desugartest                             # обессахаривание
python3 main.py jvmtest                                 # .funny -> .class -> JVM (+ сверка с интерпретатором IR)
python3 main.py all                                     # все: лексер, парсер, семантика, IR, desugar, JVM, верификация
```

## Структура `src/`
`lexer/automaton/regex_engine` (HW1) · `parser/ast_nodes` (HW2) · `checker/symbols/typesys` (HW3) ·
`irgen/ir/cfg/optimize/regalloc/interp/validate` (HW4) · **новые:** `desugar` · `jvm_classfile` (эмиттер .class) · `jvmgen` (IR → JVM) ·
`jvmrun` (сборка и запуск) · `jvmtests` · `vc` (wp, SMT) · `vc_cli`.
