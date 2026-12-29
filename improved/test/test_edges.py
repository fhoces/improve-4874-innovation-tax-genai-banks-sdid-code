"""Edge tests added at the second check (2026-12-29): cases the made-up files of make_fake.py do not hold.
  python3 -I test/test_edges.py <paper.txt> <code dir>
1. Filings whose period of report lies outside 2018Q1 to 2025Q4 (a 10-K for 2017 filed in 2018, a 10-Q for 2026Q1)
   carry a term and must not be counted.
2. A CIK whose link moves from one RSSD id to another inside the window (a reorganization): each filing goes to the
   RSSD id valid on the last day of its quarter.
3. The switch y9c_outside_link: "kept" keeps FR Y-9C quarters of a linked company outside its link dates, "dropped"
   drops them.
Prints PASS or FAIL a check; exit 1 on a FAIL. No number here is a result of the study.
"""
import json
import os
import sys
import tempfile

paper, code = sys.argv[1], sys.argv[2]
sys.path.insert(0, code)
import pandas as pd  # noqa: E402
import chain  # noqa: E402
import keywords as kw  # noqa: E402

S = json.load(open(os.path.join(code, "settings.json")))
terms = kw.read_terms(paper, S["keyword_section_start"]["value"], S["keyword_section_end"]["value"])
term = terms[0]
fails = 0


def check(name, ok, got, want):
    global fails
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}\t{name}\tours {got}\ttarget {want}")


def sub(acc, form, period, cik, text):
    return (f"<SEC-DOCUMENT>{acc}.txt : {period}\n<SEC-HEADER>{acc}.hdr.sgml\nACCESSION NUMBER:\t\t{acc}\n"
            f"CONFORMED SUBMISSION TYPE:\t{form}\nPUBLIC DOCUMENT COUNT:\t\t1\nCONFORMED PERIOD OF REPORT:\t{period}\n"
            f"FILED AS OF DATE:\t\t{period}\n\nFILER:\n\n\tCOMPANY DATA:\t\n\t\tCOMPANY CONFORMED NAME:\t\t\tTEST BANCORP\n"
            f"\t\tCENTRAL INDEX KEY:\t\t\t{cik:010d}\n\t\tSTANDARD INDUSTRIAL CLASSIFICATION:\tSTATE COMMERCIAL BANKS [6022]\n"
            f"</SEC-HEADER>\n<DOCUMENT>\n<TYPE>{form}\n<SEQUENCE>1\n<FILENAME>d.htm\n<TEXT>\n<p>{text}</p>\n</TEXT>\n</DOCUMENT>\n"
            f"</SEC-DOCUMENT>\n")


d = tempfile.mkdtemp()
files = [  # (cik, form, period, mentions a term)
    (111, "10-K", "20171231", True), (111, "10-Q", "20180331", False), (111, "10-Q", "20260331", True),
    (222, "10-Q", "20221231", True), (222, "10-Q", "20230331", True),
]
for i, (cik, form, period, m) in enumerate(files):
    os.makedirs(os.path.join(d, str(cik)), exist_ok=True)
    open(os.path.join(d, str(cik), f"{i}.txt"), "w").write(sub(f"000{cik}-{i}", form, period, cik,
                                                               f"We use {term} in operations." if m else "Deposits rose."))
f = chain.filings_panel(d, terms, S)
f111 = f[f["cik"] == 111]
check("window: filings outside 2018Q1 to 2025Q4 left out", list(f111["quarter"]) == ["2018Q1"], list(f111["quarter"]), ["2018Q1"])
check("window: the bank with only out-of-window mentions has none", int(f111["mentions"].sum()) == 0, int(f111["mentions"].sum()), 0)
lk = pd.DataFrame({"cik": [111, 222, 222], "rssd": [9, 1, 2], "dt_start": [19900101, 19900101, 20230101],
                   "dt_end": [99991231, 20221231, 99991231]})
fl = chain.link_filings(f, lk)
got = sorted((int(r), q) for r, q in zip(fl["rssd"], fl["quarter"]) if r in (1, 2))
check("link moves inside the window: each filing to the RSSD id of its quarter", got == [(1, "2022Q4"), (2, "2023Q1")], got,
      [(1, "2022Q4"), (2, "2023Q1")])

# switch y9c_outside_link on a one-company panel whose link starts in its second quarter
y = pd.DataFrame({"rssd": [9] * 5, "quarter": ["2018Q1", "2018Q2", "2018Q3", "2018Q4", "2019Q1"], "assets": [100.0] * 5,
                  "equity": [10.0] * 5, "net_income_ytd": [1.0, 2.0, 3.0, 4.0, 1.0]})
lk2 = pd.DataFrame({"cik": [111], "rssd": [9], "dt_start": [20180401], "dt_end": [99991231]})
for val, want in [("kept", 5), ("dropped", 4)]:
    S2 = json.loads(json.dumps(S))
    S2["y9c_outside_link"] = {"value": val}
    yy = y.copy()
    orig = (chain.read_y9c, chain.read_link, chain.filings_panel)
    chain.read_y9c = lambda _d, _S: yy.copy()
    chain.read_link = lambda _p: lk2
    chain.filings_panel = lambda _e, _t, _S: pd.DataFrame({"cik": [111] * 5, "quarter": list(y["quarter"]),
                                                           "mentions": [0] * 5, "n_filings": [1] * 5})
    S2["window"] = {"value": ["2018Q1", "2019Q1"]}
    p, *_ = chain.build_panel("x", "x", "x", terms, S2, [])
    chain.read_y9c, chain.read_link, chain.filings_panel = orig
    check(f"y9c_outside_link = {val}: FR Y-9C quarters kept", len(p) == want, len(p), want)
sys.exit(1 if fails else 0)
