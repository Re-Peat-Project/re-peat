"""Rerun repeat-pump from stage 7 (sekat placement) for the KHG whose sekat terhitung fell outside their own KHG, with
sekat.outside_khg: separate, so each KHG's own result (and its zip) agrees with the 20261206 recap.

Per KHG (list: sekat_outside_khg_per_khg.csv):
  zip runs (src drive): unpack the canonical zip (without cache/) to _data/run337_drive/rerun_outside/<folder>/, rewrite the
    container paths (/khg/<folder>) to that copy;
  reprice runs: copy the repriced folder (reprice/<folder>, current prices) to rerun_outside/<folder>/;
  local runs (src local): rerun in place through khg_pipeline (run separately; see the run log).
  Then `repeat-pump run --config run_config_outside.yaml --resume-from 7` and compare the designed sekat and the budget with
  recap337_final.pkl. Results: rerun_outside/rerun_outside.json. The canonical zips and reprice/ copies are not modified.
Usage: python rerun_outside_khg.py [CODE ...]
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS  # noqa: E402
import json, os, shutil, subprocess, sys, time, zipfile
import pandas as pd, yaml

R = WS + "_data/run337_drive/"
OUTD = R + "rerun_outside/"
PY = WS + "repeat-pump/.venv/Scripts/python.exe"
SEKAT_ITEMS = ("sekat_standard", "sekat_tertiary", "sekat_primary", "sekat_reinforced")


def main():
    lst = pd.read_csv(R + "sekat_outside_khg_per_khg.csv", dtype={"code": str})
    d = pd.read_pickle(R + "recap337_final.pkl").set_index("code")
    codes = sys.argv[1:] or list(lst.code)
    os.makedirs(OUTD, exist_ok=True)
    logf = OUTD + "rerun_outside.json"
    done = json.load(open(logf)) if os.path.exists(logf) else []
    have = {x["code"] for x in done if x.get("ok")}
    for code in codes:
        r = d.loc[code]
        if code in have or r.src == "local":
            continue
        t0 = time.time()
        dem = r.pump_dem
        rec = {"code": code, "src": r.src, "dem": dem, "ok": False,
               "recap_sekat": float(r.sekat_terhitung), "recap_bn": round(float(r.anggaran_miliar), 3)}
        try:
            src = str(r.src_path)
            if r.src == "reprice":
                folder = os.path.basename(src.replace("\\", "/"))
                dst = OUTD + folder
                if not os.path.exists(dst):
                    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("cache"))
                base = "run_config_reprice.yaml"
            else:
                z = zipfile.ZipFile(src)
                folder = z.namelist()[0].split("/")[0]
                dst = OUTD + folder
                if not os.path.exists(f"{dst}/05_pump/{dem}/run_config.yaml"):
                    for n in z.namelist():
                        if not (n.startswith(folder + "/cache/") or n.endswith("/")):
                            z.extract(n, OUTD)
                base = "run_config.yaml"
            pd_ = f"{dst}/05_pump/{dem}/"
            txt = open(pd_ + base, encoding="utf-8").read().replace(f"/khg/{folder}", dst)
            for k in (WS + "_khg/" + folder, (WS + "_khg/" + folder).replace("/", "\\"), (WS + "_khg\\" + folder)):
                txt = txt.replace(k.replace("\\", "\\\\"), dst).replace(k, dst)   # runs made on this laptop point at _khg/<folder>
            if r.src == "reprice":                     # its config points at reprice/<folder>: never write there
                txt = txt.replace(src.replace("\\", "/"), dst).replace(src, dst)
            cfg = yaml.safe_load(txt)
            cfg.setdefault("sekat", {})["outside_khg"] = "separate"
            if OUTD.rstrip("/") not in str(cfg.get("run", {}).get("output_gpkg", "")).replace("\\", "/"):
                raise RuntimeError(f"output_gpkg not inside {OUTD}: {cfg.get('run', {}).get('output_gpkg')}")
            # the review stages (QA gates) were accepted in the original run; accept them again
            cfg.setdefault("review", {})["auto_accept"] = sorted(set((cfg.get("review") or {}).get("auto_accept") or []) | set(range(7, 13)))
            out = pd_ + "run_config_outside.yaml"
            yaml.safe_dump(cfg, open(out, "w", encoding="utf-8"), sort_keys=False, allow_unicode=True)
            p = subprocess.run([PY, "-m", "repeat_pump.cli", "run", "--config", out, "--resume-from", "7"], capture_output=True,
                               text=True, cwd=pd_, timeout=3600)
            rec["log_tail"] = (p.stdout + p.stderr).strip().splitlines()[-3:]
            b = pd.read_csv(pd_ + "budget.csv")
            rec["new_sekat"] = float(b[b.item.isin(SEKAT_ITEMS)].quantity.sum())
            rec["new_bn"] = round(float(b.cost_idr.sum()) / 1e9, 3)
            rec["match"] = abs(rec["new_sekat"] - rec["recap_sekat"]) < 0.5 and abs(rec["new_bn"] - rec["recap_bn"]) < 0.01
            rec.update(ok=p.returncode == 0, folder=folder)
        except Exception as e:  # noqa: BLE001
            rec["err"] = str(e)[:300]
        rec["s"] = round(time.time() - t0)
        done = [x for x in done if x["code"] != code] + [rec]
        json.dump(done, open(logf, "w"), indent=1)
        print(code, rec["src"], "ok" if rec["ok"] else "FAIL", f"sekat {rec.get('new_sekat')} (recap {rec['recap_sekat']:g}),",
              f"Rp {rec.get('new_bn')} bn (recap {rec['recap_bn']})", "MATCH" if rec.get("match") else "DIFF",
              rec.get("err", ""), f"{rec['s']} s", flush=True)
    ok = [x for x in done if x.get("ok")]
    print("DONE", len(ok), "ok of", len(done), "| match", sum(bool(x.get("match")) for x in ok))


if __name__ == "__main__":
    main()
