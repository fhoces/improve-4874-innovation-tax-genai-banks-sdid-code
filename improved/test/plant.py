"""Planted errors: each is put into a fresh copy of code/, the tests run on the made-up files, and at least one
check must FAIL. Writes test/PLANTED.txt.

  python3 -I test/plant.py <fake dir> <code dir> <work dir>
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLANTS = [
    ("wrong adoption date: quarter from the date filed",
     "chain.py", 'date = r["period"] if S["filing_quarter"]["value"] == "period_of_report" else r["filed"]', 'date = r["filed"]'),
    ("a control bank that adopted: mentions in a 10-K not counted",
     "chain.py", '"mentions": kw.count_mentions(kw.clean_text(r["text"]), pats)})',
     '"mentions": kw.count_mentions(kw.clean_text(r["text"]), pats) if r["form"] == "10-Q" else 0})'),
    ("a control bank that adopted: status from sample quarters only",
     "chain.py", 'fw = fl[fl["rssd"].isin(set(p["rssd"])) & fl["quarter"].isin(qs)]',
     'fw = fl.merge(p[["rssd", "quarter"]], on=["rssd", "quarter"])'),
    ("wrong filter: substring matching of terms",
     "keywords.py", 'p = r"(?<![A-Za-z0-9])" + body + r"(?:s|es)?(?![A-Za-z0-9])"', 'p = body'),
    ("wrong filter: SIC codes not checked",
     "chain.py", 'if r["form"] not in forms or r["sic"] not in sics', 'if r["form"] not in forms'),
    ("wrong filter: amendments counted",
     "chain.py", 'if r["form"] not in forms or', 'if r["form"].replace("/A", "") not in forms or'),
    ("wrong filter: at least three quarters",
     "chain.py", 'p = p[nq >= S["min_quarters"]["value"]].copy()', 'p = p[nq >= S["min_quarters"]["value"] - 1].copy()'),
    ("quarters misaligned by one in the FR Y-9C merge",
     "chain.py", 'y["quarter"] = y["date"].astype("int64").map(quarter_of)',
     'y["quarter"] = y["date"].astype("int64").map(quarter_of).map(lambda q: f"{(qindex(q) + 1) // 4}Q{(qindex(q) + 1) % 4 + 1}")'),
    ("wrong aggregation: year-to-date net income not differenced",
     "chain.py", 'y["ni_q"] = np.where(y["qn"] == 1, y["net_income_ytd"], y["net_income_ytd"] - y["ytd_prev"])',
     'y["ni_q"] = y["net_income_ytd"]'),
    ("wrong aggregation: winsorization within each bank",
     "chain.py", 'if S["winsorize"]["scope"] == "pooled_linked_panel":\n        b = winsor_bounds(p[out], lo, hi)\n        p[out + "_w"] = p[out].clip(*b)',
     'if S["winsorize"]["scope"] == "pooled_linked_panel":\n        b = winsor_bounds(p[out], lo, hi)\n        p[out + "_w"] = p.groupby("rssd")[out].transform(lambda s: s.clip(s.quantile(.01), s.quantile(.99)))'),
    ("wrong merge: link used outside its dates",
     "chain.py", 'm = m[(m["dt_start"] <= m["qend"]) & (m["qend"] <= m["dt_end"])]', 'm = m'),
    ("wrong unit weight: no intercept in the unit weights",
     "sdid.py", 'om = sc_weight_fw(Yc[:, :T0].T, zeta_omega, icpt, om0,', 'om = sc_weight_fw(Yc[:, :T0].T, zeta_omega, False, om0,'),
    ("wrong unit weight: equal weights on all controls",
     "sdid.py", 'u = np.concatenate([-om, np.full(N1, 1.0 / N1)])', 'u = np.concatenate([-np.full(N0, 1.0 / N0), np.full(N1, 1.0 / N1)])'),
    ("wrong unit weight: a treated bank in the donor pool",
     "run_all.py", '    tr = sorted(treated)\n', '    tr = sorted(treated)\n    controls, tr = controls + tr[:1], tr[1:]\n'),
    ("wrong regularization: zeta with power 1/2",
     "sdid.py", 'eta_omega = (N1 * T1) ** 0.25', 'eta_omega = (N1 * T1) ** 0.5'),
    ("wrong treated group: first mention in 2023 or later",
     "chain.py", 'treated = {b: first[b] for b in adopters if first[b].startswith("2023")}',
     'treated = {b: first[b] for b in adopters if qindex(first[b]) >= qindex("2023Q1")}'),
    ("wrong time window: T0 one quarter late",
     "run_all.py", 'T0 = chain.qindex(S["timing"]["T0"]) - chain.qindex(qs[0])', 'T0 = chain.qindex(S["timing"]["T0"]) - chain.qindex(qs[0]) + 1'),
    # added at the second check (2026-12-29)
    ("wrong filter: line-end hyphens of the paper's text kept in the terms",
     "keywords.py", 'text = re.sub(r"\\s+", " ", re.sub(r"-\\n", "", text))', 'text = re.sub(r"\\s+", " ", re.sub(r"-\\n", "-", text))'),
    ("wrong filter: total assets not required among the key variables",
     "chain.py", 'ok = p[["ni_used", "assets", "equity", out]].notna().all(axis=1)', 'ok = p[["ni_used", "equity", out]].notna().all(axis=1)'),
    ("wrong filter: filings outside the window kept",
     "chain.py", '        if not (qindex(q0) <= qindex(q) <= qindex(q1)):\n            continue\n', ''),
    ("wrong merge key: link looked up one year before the quarter's end",
     "chain.py", '    f["qend"] = f["quarter"].map(quarter_end)\n', '    f["qend"] = f["quarter"].map(quarter_end) - 10000\n'),
]


def main():
    fake, code, work = sys.argv[1:4]
    os.makedirs(work, exist_ok=True)
    lines, bad = [], 0
    for desc, fname, old, new in PLANTS:
        tmp = tempfile.mkdtemp(dir=work)
        c = os.path.join(tmp, "code")
        shutil.copytree(code, c, ignore=shutil.ignore_patterns("__pycache__"))
        src = open(os.path.join(c, fname)).read()
        if src.count(old) != 1:
            lines.append(f"NOT PLANTED\t{desc}\t(text not found once in {fname})")
            bad += 1
            continue
        open(os.path.join(c, fname), "w").write(src.replace(old, new))
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "run_tests.py"), fake, c, os.path.join(tmp, "w")],
                           capture_output=True, text=True)
        fails = [l.split("\t")[1] for l in r.stdout.splitlines() if l.startswith("FAIL")]
        status = "CAUGHT" if r.returncode != 0 and fails else "MISSED"
        bad += status != "CAUGHT"
        lines.append(f"{status}\t{desc}\t{len(fails)} failing: {'; '.join(fails[:4])}")
        print(lines[-1], flush=True)
        shutil.rmtree(tmp)
    open(os.path.join(HERE, "PLANTED.txt"), "w").write(
        "Planted errors, each in a fresh copy of code/, tests run on the made-up files (test/run_tests.py).\n" + "\n".join(lines) + "\n")
    print(f"{len(PLANTS) - bad} of {len(PLANTS)} caught")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
