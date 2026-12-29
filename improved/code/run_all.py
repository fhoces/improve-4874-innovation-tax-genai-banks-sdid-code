"""One command for the whole chain of Table 6, Panel B, column 1 (arXiv 2602.02607 v1).

  python3 code/run_all.py <inputs folder> [<out folder>] [--settings <file>] [--reps N]

The inputs folder holds: paper/paper.txt (the paper's text, for the keyword dictionary of Section 4.2),
edgar/ (SEC full submission files, any depth), y9c/ (FFIEC NIC bulk files BHCFyyyymmdd.txt), link.tsv (cik, rssd,
dt_start, dt_end). Writes result.tsv, steps.tsv, panel.tsv, groups.tsv, matrix.csv and choices.tsv to the out folder.
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import chain  # noqa: E402
import keywords as kw  # noqa: E402
import sdid  # noqa: E402


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("inputs")
    a.add_argument("out", nargs="?", default=os.path.join(HERE, "..", "out", "run"))
    a.add_argument("--settings", default=os.path.join(HERE, "settings.json"))
    a.add_argument("--reps", type=int, default=None)
    o = a.parse_args(argv)
    S = json.load(open(o.settings))
    need = {"paper": os.path.join(o.inputs, "paper", "paper.txt"), "edgar": os.path.join(o.inputs, "edgar"),
            "y9c": os.path.join(o.inputs, "y9c"), "link": os.path.join(o.inputs, "link.tsv")}
    miss = [f"{k}: {v}" for k, v in need.items() if not os.path.exists(v)]
    if miss:
        raise SystemExit("missing inputs (see inputs/SOURCES.tsv for where each comes from):\n  " + "\n  ".join(miss))
    os.makedirs(o.out, exist_ok=True)
    terms = kw.read_terms(need["paper"], S["keyword_section_start"]["value"], S["keyword_section_end"]["value"])
    log = [("keyword terms read from the paper", len(terms))]
    p, wide, treated, controls, qs = chain.build_panel(need["edgar"], need["y9c"], need["link"], terms, S, log)
    if not treated or not controls:
        raise SystemExit("no treated or no control bank left: " + repr(log))
    tr = sorted(treated)
    Y = wide.loc[controls + tr, qs].to_numpy(float)
    N0 = len(controls)
    form = S["estimator"]["value"]
    T0 = chain.qindex(S["timing"]["T0"]) - chain.qindex(qs[0])
    reps = S["bootstrap_reps"]["value"] if o.reps is None else o.reps
    if S["timing"]["value"] == "common":
        tau, om, lam = sdid.sdid_estimate(Y, N0, T0, form=form)
        se = sdid.bootstrap_se(Y, N0, T0, om, reps=reps, seed=S["bootstrap_seed"]["value"], form=form)[0] if reps else float("nan")
    else:
        Yc = Y[:N0]
        coh = {}
        for b in tr:
            coh.setdefault(chain.qindex(treated[b]) - chain.qindex(qs[0]), []).append(wide.loc[b, qs].to_numpy(float))
        tau, parts = sdid.staggered_estimate(Yc, {k: np.vstack(v) for k, v in coh.items()}, form=form)
        se, om = float("nan"), np.array([])
        log += [(f"cohort starting at column {k}", "%.6f weight %d" % (t, w)) for k, t, w in parts]
    pd.DataFrame(log, columns=["step", "value"]).to_csv(os.path.join(o.out, "steps.tsv"), sep="\t", index=False)
    p.to_csv(os.path.join(o.out, "panel.tsv"), sep="\t", index=False)
    pd.DataFrame([{"rssd": b, "group": "control", "first_quarter": ""} for b in controls] +
                 [{"rssd": b, "group": "treated", "first_quarter": treated[b]} for b in tr]).to_csv(
        os.path.join(o.out, "groups.tsv"), sep="\t", index=False)
    pd.DataFrame(Y, index=controls + tr, columns=qs).to_csv(os.path.join(o.out, "matrix.csv"))
    if len(om):
        pd.DataFrame({"rssd": controls, "omega": om}).to_csv(os.path.join(o.out, "omega.tsv"), sep="\t", index=False)
    pd.DataFrame([{"choice": k, "value": json.dumps(v.get("value")), "place": v.get("place", "")}
                  for k, v in S.items() if isinstance(v, dict)]).to_csv(os.path.join(o.out, "choices.tsv"), sep="\t", index=False)
    res = {"outcome": S["outcome"]["value"], "att": tau, "se_bootstrap": se, "n_treated": len(tr), "n_control": N0,
           "T0_column": T0, "estimator": form, "timing": S["timing"]["value"], "reps": reps}
    pd.DataFrame([res]).to_csv(os.path.join(o.out, "result.tsv"), sep="\t", index=False)
    for k, v in log:
        print(f"{k}\t{v}")
    print(f"ATT ({res['outcome']})\t{tau:.6f}\tSE {se:.6f}\ttreated {len(tr)} controls {N0}")
    return res


if __name__ == "__main__":
    main()
