"""From SEC filings and FR Y-9C files to the bank-by-quarter matrix of Table 6 (paper arXiv 2602.02607 v1).

Steps, each with its place in the paper (choices in settings.json, reasons in the frozen note):
  1. filings: CIK, form, period of report and SIC from the SEC header of each full submission file; mentions of the
     Section 4.2 keywords in the main document (eq. 22); bank-quarter mentions = sum over its filings.
  2. FR Y-9C: total assets, equity, net income (year to date) for each holding company and quarter; ROE (eq. 25).
  3. link: CIK to RSSD on the quarter's last day; merge filings and FR Y-9C on RSSD and quarter.
  4. ROE winsorized at the 1st and 99th percentiles (Section 4.3); sample of Section 4.5 (non-missing key variables,
     at least four quarters); adopters and controls (Section 4.5); treated and controls of Table 6; balanced panel.
"""
import glob
import os
import re

import numpy as np
import pandas as pd

import keywords as kw

HEAD = {
    "form": re.compile(r"CONFORMED SUBMISSION TYPE:\s*(\S+)"),
    "period": re.compile(r"CONFORMED PERIOD OF REPORT:\s*(\d{8})"),
    "filed": re.compile(r"FILED AS OF DATE:\s*(\d{8})"),
    "cik": re.compile(r"CENTRAL INDEX KEY:\s*(\d+)"),
    "sic": re.compile(r"STANDARD INDUSTRIAL CLASSIFICATION:[^\n]*\[(\d{4})\]"),
}
DOC = re.compile(r"<DOCUMENT>(.*?)</DOCUMENT>", re.S)
DTYPE = re.compile(r"<TYPE>([^\s<]+)")
TEXT = re.compile(r"<TEXT>(.*?)</TEXT>", re.S)


def quarter_of(yyyymmdd):
    s = str(yyyymmdd)
    y, m = int(s[:4]), int(s[4:6])
    return f"{y}Q{(m - 1) // 3 + 1}"


def qindex(q):
    return int(q[:4]) * 4 + int(q[-1]) - 1


def quarters(first, last):
    return [f"{i // 4}Q{i % 4 + 1}" for i in range(qindex(first), qindex(last) + 1)]


def quarter_end(q):
    y, k = int(q[:4]), int(q[-1])
    return int(f"{y}{['0331', '0630', '0930', '1231'][k - 1]}")


def parse_submission(path, text_scope):
    raw = open(path, encoding="utf-8", errors="replace").read()
    head = raw.split("</SEC-HEADER>")[0]
    rec = {}
    for k, rx in HEAD.items():
        m = rx.search(head)
        rec[k] = m.group(1) if m else None
    if text_scope == "whole_submission":
        body = " ".join(TEXT.findall(raw))
    else:
        body = ""
        for d in DOC.findall(raw):
            t = DTYPE.search(d)
            if t and t.group(1) == rec["form"]:
                m = TEXT.search(d)
                body = m.group(1) if m else ""
                break
    rec["text"] = body
    return rec


def filings_panel(edgar_dir, terms, S):
    pats = kw.patterns(terms, S["match_mode"]["value"])
    forms = set(S["forms"]["value"])
    sics = set(S["sic_set"]["value"])
    q0, q1 = S["window"]["value"]
    rows, n_files = [], 0
    for path in sorted(glob.glob(os.path.join(edgar_dir, "**", "*.txt"), recursive=True)):
        n_files += 1
        r = parse_submission(path, S["text_scope"]["value"])
        if r["form"] not in forms or r["sic"] not in sics or not r["cik"]:
            continue
        date = r["period"] if S["filing_quarter"]["value"] == "period_of_report" else r["filed"]
        if not date:
            continue
        q = quarter_of(date)
        if not (qindex(q0) <= qindex(q) <= qindex(q1)):
            continue
        rows.append({"cik": int(r["cik"]), "quarter": q, "form": r["form"],
                     "mentions": kw.count_mentions(kw.clean_text(r["text"]), pats)})
    if n_files == 0:
        raise SystemExit(f"no SEC submission files (*.txt) under {edgar_dir}")
    f = pd.DataFrame(rows, columns=["cik", "quarter", "form", "mentions"])
    return f.groupby(["cik", "quarter"], as_index=False).agg(mentions=("mentions", "sum"), n_filings=("form", "size"))


def read_y9c(y9c_dir, S):
    c = S["y9c_columns"]["value"]
    files = sorted(glob.glob(os.path.join(y9c_dir, "BHCF*.txt")))
    if not files:
        raise SystemExit(f"no FR Y-9C files BHCF*.txt under {y9c_dir}")
    parts = []
    for p in files:
        d = pd.read_csv(p, sep=S["y9c_delimiter"]["value"], dtype=str, keep_default_na=False, engine="python")
        d.columns = [x.strip().upper() for x in d.columns]
        if len(d) and not d[c["rssd"]].iloc[0].strip().isdigit():
            d = d.iloc[1:]  # a row of item descriptions under the header
        missing = [v for v in c.values() if v not in d.columns]
        if missing:
            raise SystemExit(f"{os.path.basename(p)} lacks columns {missing}")
        out = pd.DataFrame({k: pd.to_numeric(d[v].str.strip().replace("", np.nan), errors="coerce") for k, v in c.items()})
        parts.append(out)
    y = pd.concat(parts, ignore_index=True)
    y["rssd"] = y["rssd"].astype("int64")
    y["quarter"] = y["date"].astype("int64").map(quarter_of)
    return y.drop(columns="date")


def add_roe(y, S):
    """Quarterly net income from year-to-date figures, then ROE = net income / equity x 100 (eq. 25)."""
    y = y.sort_values(["rssd", "quarter"]).copy()
    y["year"] = y["quarter"].str[:4].astype(int)
    y["qn"] = y["quarter"].str[-1].astype(int)
    prev = y[["rssd", "year", "qn", "net_income_ytd"]].copy()
    prev["qn"] = prev["qn"] + 1
    prev = prev.rename(columns={"net_income_ytd": "ytd_prev"})
    y = y.merge(prev, on=["rssd", "year", "qn"], how="left")
    y["ni_q"] = np.where(y["qn"] == 1, y["net_income_ytd"], y["net_income_ytd"] - y["ytd_prev"])
    basis = S["net_income_basis"]["value"]
    if basis == "quarterly_annualized":
        ni = y["ni_q"] * 4
    elif basis == "quarterly_raw":
        ni = y["ni_q"]
    elif basis == "ytd_annualized":
        ni = y["net_income_ytd"] * 4 / y["qn"]
    elif basis == "ytd_raw":
        ni = y["net_income_ytd"]
    else:
        raise SystemExit(f"unknown net_income_basis {basis}")
    eq = y["equity"].where(y["equity"] > 0)
    y["roe"] = ni / eq * 100
    y["roa"] = ni / y["assets"].where(y["assets"] > 0) * 100
    y["ni_used"] = ni
    return y.drop(columns=["ytd_prev"])


def read_link(path):
    if not os.path.exists(path):
        raise SystemExit(f"missing CIK to RSSD table {path}")
    lk = pd.read_csv(path, sep="\t", dtype={"cik": "int64", "rssd": "int64", "dt_start": "int64", "dt_end": "int64"})
    return lk[["cik", "rssd", "dt_start", "dt_end"]]


def link_filings(f, lk):
    f = f.copy()
    f["qend"] = f["quarter"].map(quarter_end)
    m = f.merge(lk, on="cik", how="inner")
    m = m[(m["dt_start"] <= m["qend"]) & (m["qend"] <= m["dt_end"])]
    dup = m.duplicated(["cik", "quarter"], keep=False)
    if dup.any():
        raise SystemExit(f"a CIK links to two RSSD ids on one date: {m.loc[dup, ['cik', 'quarter', 'rssd']].head().to_dict('records')}")
    m = m.groupby(["rssd", "quarter"], as_index=False).agg(mentions=("mentions", "sum"), n_filings=("n_filings", "sum"))
    return m


def winsor_bounds(x, lo, hi):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    return float(np.percentile(x, lo)), float(np.percentile(x, hi))


def build_panel(edgar_dir, y9c_dir, link_path, terms, S, log):
    q0, q1 = S["window"]["value"]
    qs = quarters(q0, q1)
    f = filings_panel(edgar_dir, terms, S)
    log.append(("filers with an eligible SIC code and a filing in the window", f["cik"].nunique()))
    lk = read_link(link_path)
    fl = link_filings(f, lk)
    log.append(("filers linked to an RSSD id", fl["rssd"].nunique()))
    y = add_roe(read_y9c(y9c_dir, S), S)
    y = y[y["quarter"].isin(qs)]
    banks = set(fl["rssd"])
    p = y[y["rssd"].isin(banks)].merge(fl, on=["rssd", "quarter"], how="left")
    if S.get("y9c_outside_link", {}).get("value", "kept") == "dropped":
        # FR Y-9C rows only in quarters where a link of the bank is valid on the quarter's last day
        lq = p[["rssd", "quarter"]].drop_duplicates().assign(qend=lambda d: d["quarter"].map(quarter_end)).merge(lk, on="rssd")
        lq = lq[(lq["dt_start"] <= lq["qend"]) & (lq["qend"] <= lq["dt_end"])][["rssd", "quarter"]].drop_duplicates()
        p = p.merge(lq, on=["rssd", "quarter"])
    log.append(("linked holding companies with FR Y-9C rows", p["rssd"].nunique()))
    out = S["outcome"]["value"]
    lo, hi = S["winsorize"]["value"]
    if S["winsorize"]["scope"] == "pooled_linked_panel":
        b = winsor_bounds(p[out], lo, hi)
        p[out + "_w"] = p[out].clip(*b)
    # key variables of Section 4.5
    ok = p[["ni_used", "assets", "equity", out]].notna().all(axis=1)
    p = p[ok].copy()
    nq = p.groupby("rssd")["quarter"].transform("size")
    p = p[nq >= S["min_quarters"]["value"]].copy()
    if S["winsorize"]["scope"] == "estimation_sample":
        b = winsor_bounds(p[out], lo, hi)
        p[out + "_w"] = p[out].clip(*b)
    log.append(("winsorization bounds of " + out, "%.6f %.6f" % b))
    # adopter and control status from every linked filing of the bank in the window (Section 4.5), also in quarters
    # that the data filter above left out
    fw = fl[fl["rssd"].isin(set(p["rssd"])) & fl["quarter"].isin(qs)]
    any_mention = fw.groupby("rssd")["mentions"].apply(lambda s: (s > 0).any())
    first = fw[fw["mentions"] > 0].groupby("rssd")["quarter"].agg(lambda s: min(s, key=qindex))
    adopters = set(any_mention[any_mention].index)
    controls = set(any_mention[~any_mention].index)
    log.append(("banks in the sample of Section 4.5", p["rssd"].nunique()))
    log.append(("adopters", len(adopters)))
    log.append(("controls", len(controls)))
    rule = S["treated_rule"]["value"]
    if rule == "first_in_2023":
        treated = {b: first[b] for b in adopters if first[b].startswith("2023")}
    elif rule == "any_2023":
        m23 = fw[(fw["mentions"] > 0) & fw["quarter"].str.startswith("2023")]
        treated = m23.groupby("rssd")["quarter"].agg(lambda s: min(s, key=qindex)).to_dict()
    elif rule == "first_from_2023":
        treated = {b: first[b] for b in adopters if qindex(first[b]) >= qindex("2023Q1")}
    else:
        raise SystemExit(f"unknown treated_rule {rule}")
    wide = p.pivot(index="rssd", columns="quarter", values=out + "_w").reindex(columns=qs)
    log.append(("treated banks before the balanced-panel rule", len(treated)))
    log.append(("control banks before the balanced-panel rule", len(controls)))
    if S["balanced"]["value"]:
        full = set(wide.index[wide.notna().all(axis=1)])
        treated = {b: q for b, q in treated.items() if b in full}
        controls = controls & full
    log.append(("treated banks in the estimate", len(treated)))
    log.append(("control banks in the estimate", len(controls)))
    return p, wide, treated, sorted(controls), qs
