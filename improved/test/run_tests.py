"""Tests of the chain on made-up files (test/make_fake.py). No number here is a result of the study.

  python3 -I test/run_tests.py <fake dir> <code dir> <work dir> [--full]

Runs <code dir>/run_all.py on <fake dir>/inputs, then checks each step against the truth folder with code of its own
(it does not import the chain), against R synthdid (test/oracle.R), and, with --full, the bootstrap, the staggered
and "as printed" variants and the recovery of a planted effect. Prints one line a check, PASS or FAIL; exit 1 on a FAIL.
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
QS = [f"{y}Q{k}" for y in range(2018, 2026) for k in range(1, 5)]
results = []


def check(name, ok, ours, target):
    results.append(("PASS" if ok else "FAIL", name, ours, target))
    print(f"{'PASS' if ok else 'FAIL'}\t{name}\tours {ours}\ttarget {target}", flush=True)


def run_chain(code, inputs, out, settings=None, reps=0):
    cmd = [sys.executable, "-I", os.path.join(code, "run_all.py"), inputs, out, "--reps", str(reps)]
    if settings:
        cmd += ["--settings", settings]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r


def oracle(matrix_csv, N0, T0, out, reps=None):
    cmd = ["Rscript", os.path.join(HERE, "oracle.R"), matrix_csv, str(N0), str(T0), out] + ([str(reps)] if reps else [])
    subprocess.run(cmd, check=True, capture_output=True)
    d = dict(l.split("\t", 1) for l in open(out).read().splitlines())
    return {"tau": float(d["tau"]), "omega": np.array([float(x) for x in d["omega"].split(",")]),
            "se": float(d["se_bootstrap"]) if "se_bootstrap" in d else None}


def truth_design(fake):
    """The groups, the winsorized panel and the matrix that the frozen rules give, computed from the truth files."""
    b = pd.read_csv(os.path.join(fake, "truth", "banks.tsv"), sep="\t", dtype={"first_quarter": str}).fillna({"first_quarter": ""})
    bq = pd.read_csv(os.path.join(fake, "truth", "bank_quarter.tsv"), sep="\t")
    uni = b[(b["sic_ok"] == 1) & (b["linked"] == 1)]
    bq = bq[bq["rssd"].isin(uni["rssd"])]
    lo, hi = np.percentile(bq["roe"].dropna().to_numpy(), [1, 99])
    s = bq[bq["key_ok"] == 1].copy()
    n = s.groupby("rssd").size()
    s = s[s["rssd"].isin(n[n >= 4].index)]
    s["roe_w"] = s["roe"].clip(lo, hi)
    first = uni.set_index("rssd")["first_quarter"]
    sample = sorted(s["rssd"].unique())
    adopters = [r for r in sample if first[r]]
    controls = [r for r in sample if not first[r]]
    full = set(n[n == len(QS)].index)
    treated = sorted(r for r in adopters if first[r].startswith("2023") and r in full)
    ctrl = sorted(r for r in controls if r in full)
    wide = s.pivot(index="rssd", columns="quarter", values="roe_w").reindex(columns=QS)
    return {"bounds": (lo, hi), "sample": sample, "adopters": adopters, "controls_all": controls,
            "treated": treated, "controls": ctrl, "first": first, "panel": s, "Y": wide.loc[ctrl + treated],
            "n_eligible": int((b["sic_ok"] == 1).sum()), "n_linked": len(uni)}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("fake")
    a.add_argument("code")
    a.add_argument("work")
    a.add_argument("--full", action="store_true")
    o = a.parse_args()
    os.makedirs(o.work, exist_ok=True)
    out = os.path.join(o.work, "run")
    r = run_chain(o.code, os.path.join(o.fake, "inputs"), out)
    check("the chain runs on the made-up files", r.returncode == 0, r.returncode, 0)
    chain_failed = r.returncode != 0
    if chain_failed:
        print(r.stderr[-2000:])
    # edge cases the made-up files do not hold (added at the second check): test/test_edges.py
    e = subprocess.run([sys.executable, "-I", os.path.join(HERE, "test_edges.py"),
                        os.path.join(o.fake, "inputs", "paper", "paper.txt"), o.code], capture_output=True, text=True)
    lines = [l.split("\t") for l in e.stdout.splitlines() if l.startswith(("PASS", "FAIL"))]
    for l in lines:
        check("edge: " + l[1], l[0] == "PASS", l[2].replace("ours ", ""), l[3].replace("target ", ""))
    if e.returncode != 0 and not any(l[0] == "FAIL" for l in lines):
        check("edge tests run", False, e.returncode, 0)
    if chain_failed:
        return finish(o)
    steps = dict(pd.read_csv(os.path.join(out, "steps.tsv"), sep="\t").values)
    T = truth_design(o.fake)
    sys.path.insert(0, o.code)
    # 1. keyword dictionary (spot terms typed here, in test/ only, from Section 4.2 of the paper)
    import keywords as kw
    terms = kw.read_terms(os.path.join(o.fake, "inputs", "paper", "paper.txt"), "Our keyword dictionary", "For each filing")
    spot = ["generative AI", "large language model", "ChatGPT", "artificial intelligence initiative", "robo-advisor", "AI implementation"]
    check("keyword terms read from Section 4.2", len(terms) == 20 and all(t in terms for t in spot), len(terms), 20)
    pats = kw.patterns(terms, "word_plural")
    traps = "enrollment fulfillment Claudette machine learning models AI-related generative capacity"
    check("trap words are not counted", kw.count_mentions(kw.clean_text(traps), pats) == 0,
          kw.count_mentions(kw.clean_text(traps), pats), 0)
    hits = "Large&nbsp;Language <b>Models</b>, LLMs, chatgpt and Generative\nAI"
    check("disguised terms are counted", kw.count_mentions(kw.clean_text(hits), pats) == 4,
          kw.count_mentions(kw.clean_text(hits), pats), 4)
    # 2. counts at each step
    check("filers with an eligible SIC code", int(steps["filers with an eligible SIC code and a filing in the window"]) == T["n_eligible"],
          steps["filers with an eligible SIC code and a filing in the window"], T["n_eligible"])
    check("filers linked to an RSSD id", int(steps["filers linked to an RSSD id"]) == T["n_linked"], steps["filers linked to an RSSD id"], T["n_linked"])
    lo, hi = (float(x) for x in steps["winsorization bounds of roe"].split())
    check("winsorization bounds, pooled 1st and 99th percentiles", abs(lo - T["bounds"][0]) < 1e-6 and abs(hi - T["bounds"][1]) < 1e-6,
          f"{lo:.6f} {hi:.6f}", f"{T['bounds'][0]:.6f} {T['bounds'][1]:.6f}")
    check("banks with at least four complete quarters", int(steps["banks in the sample of Section 4.5"]) == len(T["sample"]),
          steps["banks in the sample of Section 4.5"], len(T["sample"]))
    check("adopters", int(steps["adopters"]) == len(T["adopters"]), steps["adopters"], len(T["adopters"]))
    check("controls", int(steps["controls"]) == len(T["controls_all"]), steps["controls"], len(T["controls_all"]))
    # 3. groups, bank by bank
    g = pd.read_csv(os.path.join(out, "groups.tsv"), sep="\t", dtype={"first_quarter": str}).fillna("")
    gt = g[g["group"] == "treated"]
    check("treated banks are the true 2023 first adopters", sorted(gt["rssd"]) == T["treated"], len(gt), len(T["treated"]))
    check("first quarter of each treated bank", all(T["first"][r] == q for r, q in zip(gt["rssd"], gt["first_quarter"])),
          "same" if all(T["first"][r] == q for r, q in zip(gt["rssd"], gt["first_quarter"])) else "differs", "same")
    gc = sorted(g.loc[g["group"] == "control", "rssd"])
    check("control banks never mention a term", gc == T["controls"], len(gc), len(T["controls"]))
    # 4. ROE of every bank-quarter of the sample, before winsorization
    p = pd.read_csv(os.path.join(out, "panel.tsv"), sep="\t")
    m = p[["rssd", "quarter", "roe"]].merge(T["panel"][["rssd", "quarter", "roe"]], on=["rssd", "quarter"], how="outer",
                                             suffixes=("_ours", "_true"), indicator=True)
    same_rows = (m["_merge"] == "both").all()
    gap = float(np.nanmax(np.abs(m["roe_ours"] - m["roe_true"]))) if same_rows else float("inf")
    check("sample bank-quarters are the true ones", bool(same_rows), int((m["_merge"] != "both").sum()), 0)
    check("ROE of each bank-quarter against the drawn value", gap < 1e-9, f"{gap:.2e}", "< 1e-9")
    # 5. estimator against R synthdid on our own matrix, and end to end against R on the true matrix
    res = pd.read_csv(os.path.join(out, "result.tsv"), sep="\t").iloc[0]
    N0, T0 = int(res["n_control"]), int(res["T0_column"])
    check("T0 is 2023Q1 (column 20 of 2018Q1 to 2025Q4)", T0 == 20, T0, 20)
    R = oracle(os.path.join(out, "matrix.csv"), N0, T0, os.path.join(o.work, "oracle_ours.tsv"))
    om = pd.read_csv(os.path.join(out, "omega.tsv"), sep="\t")["omega"].to_numpy()
    check("our ATT against R synthdid on the same matrix", abs(res["att"] - R["tau"]) < 5e-6, f"{res['att']:.8f}", f"{R['tau']:.8f}")
    check("our unit weights against R synthdid", len(om) == len(R["omega"]) and np.max(np.abs(om - R["omega"])) < 5e-6,
          f"{np.max(np.abs(om - R['omega'])):.2e}" if len(om) == len(R["omega"]) else len(om), "< 5e-6")
    tm = os.path.join(o.work, "true_matrix.csv")
    T["Y"].to_csv(tm)
    RT = oracle(tm, len(T["controls"]), 20, os.path.join(o.work, "oracle_true.tsv"))
    check("end to end: our ATT against R synthdid on the true panel and groups", abs(res["att"] - RT["tau"]) < 5e-6,
          f"{res['att']:.8f}", f"{RT['tau']:.8f}")
    if o.full:
        full_checks(o, out, T, N0, T0)
    return finish(o)


def full_checks(o, out, T, N0, T0):
    sys.path.insert(0, o.code)
    import sdid
    from scipy.optimize import minimize
    Y = pd.read_csv(os.path.join(out, "matrix.csv"), index_col=0).to_numpy(float)
    # bootstrap SE against R (different random draws: agreement within 20 percent)
    se, _ = sdid.bootstrap_se(Y, N0, T0, sdid.sdid_estimate(Y, N0, T0)[1], reps=400, seed=20230101)
    R = oracle(os.path.join(out, "matrix.csv"), N0, T0, os.path.join(o.work, "oracle_boot.tsv"), reps=400)
    check("bootstrap SE (400 draws) against R synthdid (400 draws), within 20 percent", abs(se / R["se"] - 1) < 0.2, f"{se:.4f}", f"{R['se']:.4f}")
    # "as printed": our unit weights minimize eq. 18 as well as a general solver does
    tau, om, lam = sdid.sdid_estimate(Y, N0, T0, form="as_printed")
    noise = np.std(np.diff(Y[:N0, :T0], axis=1), ddof=1)
    zeta = (Y.shape[0] - N0) ** 0.25 * (Y.shape[1] - T0) ** 0.25 * noise
    y1 = Y[N0:, :T0].mean(axis=0)
    A = Y[:N0, :T0].T
    f = lambda w: float(np.sum((y1 - A @ w) ** 2) + zeta * w @ w)
    sol = minimize(f, np.full(N0, 1 / N0), method="SLSQP", bounds=[(0, 1)] * N0,
                   constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}], options={"maxiter": 500, "ftol": 1e-12})
    check("as printed: eq. 18 objective at our weights within 1 percent of a general solver's minimum",
          (f(om) - sol.fun) / sol.fun < 1e-2, f"{f(om):.6f}", f"{sol.fun:.6f}")
    # staggered: each cohort against R
    S = json.load(open(os.path.join(o.code, "settings.json")))
    S["timing"]["value"] = "staggered"
    sp = os.path.join(o.work, "settings_staggered.json")
    json.dump(S, open(sp, "w"))
    so = os.path.join(o.work, "run_staggered")
    r = run_chain(o.code, os.path.join(o.fake, "inputs"), so, settings=sp)
    g = pd.read_csv(os.path.join(so, "groups.tsv"), sep="\t", dtype={"first_quarter": str}).fillna("")
    M = pd.read_csv(os.path.join(so, "matrix.csv"), index_col=0)
    ctr = g.loc[g["group"] == "control", "rssd"].tolist()
    num = den = 0.0
    for q, gg in g[g["group"] == "treated"].groupby("first_quarter"):
        t0 = QS.index(q)
        cm = os.path.join(o.work, f"coh_{q}.csv")
        M.loc[ctr + gg["rssd"].tolist()].to_csv(cm)
        rr = oracle(cm, len(ctr), t0, os.path.join(o.work, f"oracle_{q}.tsv"))
        num += rr["tau"] * len(gg) * (len(QS) - t0)
        den += len(gg) * (len(QS) - t0)
    stag = float(pd.read_csv(os.path.join(so, "result.tsv"), sep="\t").iloc[0]["att"]) if r.returncode == 0 else float("nan")
    check("staggered ATT against R synthdid by cohort, weighted", abs(stag - num / den) < 5e-6, f"{stag:.8f}", f"{num / den:.8f}")
    # recovery of a planted effect on a large made-up matrix with a factor the treated load on more
    rng = np.random.default_rng(3)
    n0, n1, TT, t0, eff = 120, 30, 32, 20, -2.5
    fac = np.cumsum(rng.normal(0, 1, TT))
    load = np.r_[rng.normal(1, 0.5, n0), rng.normal(1.8, 0.5, n1)]
    YY = rng.normal(10, 3, (n0 + n1, 1)) + np.outer(load, fac) + rng.normal(0, 0.5, (n0 + n1, TT))
    YY[n0:, t0:] += eff
    est = sdid.sdid_estimate(YY, n0, t0)[0]
    did = (YY[n0:, t0:].mean() - YY[n0:, :t0].mean()) - (YY[:n0, t0:].mean() - YY[:n0, :t0].mean())
    check("planted effect recovered on a large matrix (within 0.3; plain DiD shown beside)", abs(est - eff) < 0.3,
          f"{est:.4f} (DiD {did:.4f})", eff)


def finish(o):
    n_fail = sum(1 for r in results if r[0] == "FAIL")
    pd.DataFrame(results, columns=["result", "check", "ours", "target"]).to_csv(os.path.join(o.work, "checks.tsv"), sep="\t", index=False)
    print(f"{len(results) - n_fail} passed, {n_fail} failed")
    sys.exit(1 if n_fail else 0)


if __name__ == "__main__":
    main()
