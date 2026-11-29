set -u
cd "$(dirname "$0")"
NUSMV="${NUSMV:-NuSMV}"
mkdir -p logs

python3 run_checks.py > /dev/null

spin -a reqack.pml > /dev/null
gcc -w -DNXT -o pan pan.c
: > logs/spin_run.txt
for p in p1 p2 p3 p4; do ./pan -a -N "$p" >> logs/spin_run.txt 2>&1; done
spin -t -p reqack.pml > logs/spin_trace_p4.txt 2>&1

"$NUSMV" reqack.smv          > logs/nusmv_base.txt     2>&1
"$NUSMV" reqack_modified.smv > logs/nusmv_modified.txt 2>&1

NUSMV="$NUSMV" python3 ab_measure.py > logs/ab_measure.log 2>&1 || echo "ab_measure.py не отработал, см. logs/ab_measure.log"
python3 build_report.py

rm -f pan pan_bs pan.b pan.c pan.h pan.m pan.p pan.t _spin_nvr.tmp reqack.pml.trail
rm -rf __pycache__
echo "Готово: REPORT.md, logs/"
