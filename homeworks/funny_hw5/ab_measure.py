import json, os, statistics, subprocess, sys, time

NUSMV = os.environ.get("NUSMV", "NuSMV")
RSS_BYTES = 1 if sys.platform == "darwin" else 1024     
REPEAT = 5


def measure(cmd):
    walls, rss, code = [], 0.0, None
    for _ in range(REPEAT):
        t = time.perf_counter()
        with open(os.devnull, "w") as dn:
            p = subprocess.Popen(cmd, stdout=dn, stderr=dn)
            _, status, ru = os.wait4(p.pid, 0)
        walls.append(time.perf_counter() - t)
        rss = max(rss, ru.ru_maxrss * RSS_BYTES / 1048576)
        code = os.waitstatus_to_exitcode(status)
    return {"cmd": " ".join(cmd), "wall_ms": round(statistics.median(walls) * 1000, 1),
            "peak_rss_mb": round(rss, 1), "exit": code, "repeats": REPEAT}


def safe(name, cmd, out):
    try:
        out[name] = measure(cmd)
    except Exception as e:                                
        out[name] = {"cmd": " ".join(cmd), "error": str(e)}
    print(name, out[name])


def main():
    out = {}
    subprocess.run(["spin", "-a", "reqack.pml"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["gcc", "-w", "-DNXT", "-o", "pan", "pan.c"], check=True)
    subprocess.run(["gcc", "-w", "-DNXT", "-DBITSTATE", "-o", "pan_bs", "pan.c"], check=True)
    for p in ("p1", "p2", "p3", "p4"):
        safe(f"spin_por_{p}", ["./pan", "-a", "-N", p], out)
    safe("spin_bitstate_p4", ["./pan_bs", "-a", "-N", "p4"], out)
    safe("nusmv_bdd", [NUSMV, "reqack.smv"], out)
    safe("nusmv_bmc", [NUSMV, "-bmc", "-bmc_length", "10", "reqack.smv"], out)
    os.makedirs("logs", exist_ok=True)
    json.dump(out, open("logs/ab_measure.json", "w"), indent=1)


if __name__ == "__main__":
    main()
