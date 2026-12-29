"""Made-up inputs for the chain, in the layout of the real files, and a truth folder the chain never reads.

  python3 -I test/make_fake.py <paper.txt> <code dir> <out dir> [--seed N] [--bhc N] [--sec N]

<out>/inputs/  paper/paper.txt, edgar/<cik>/<accession>.txt (SEC full submission files: header, main document,
               exhibits), y9c/BHCFyyyymmdd.txt (caret-delimited, one file a quarter), link.tsv (cik, rssd, dt_start, dt_end)
<out>/truth/   bank_quarter.tsv (true annualized ROE and ROA from the quarterly net income the generator drew, before any
               winsorization; key_ok), banks.tsv (eligible, linked, true first quarter of a counted mention), effect.txt
Nothing in this file comes from the paper's results: sizes, effect and outcome model are our own random draws.
The keyword dictionary is read from the paper's text with the chain's own reader (its output is checked apart).
"""
import argparse
import os
import random
import shutil
import sys

import numpy as np

QS = [f"{y}Q{k}" for y in range(2018, 2026) for k in range(1, 5)]
QEND = {1: "0331", 2: "0630", 3: "0930", 4: "1231"}
SIC_OK = ["6020", "6022", "6029", "6035", "6036", "6141", "6159", "6712"]
SIC_OTHER = ["6199", "6211", "6311", "6798"]
SIC_NAME = {"6022": "STATE COMMERCIAL BANKS", "6021": "NATIONAL COMMERCIAL BANKS", "6712": "BANK HOLDING COMPANIES",
            "6036": "SAVINGS INSTITUTIONS, NOT FEDERALLY CHARTERED", "6035": "SAVINGS INSTITUTION, FEDERALLY CHARTERED",
            "6020": "COMMERCIAL BANKS", "6029": "COMMERCIAL BANKS, NEC", "6141": "PERSONAL CREDIT INSTITUTIONS",
            "6159": "MISCELLANEOUS BUSINESS CREDIT INSTITUTION", "6199": "FINANCE SERVICES",
            "6211": "SECURITY BROKERS, DEALERS & FLOTATION COMPANIES", "6311": "LIFE INSURANCE", "6798": "REAL ESTATE INVESTMENT TRUSTS"}
BOILER = [
    "Net interest income increased primarily due to higher yields on loans and investment securities.",
    "The allowance for credit losses reflects management's estimate of expected credit losses over the life of the loan portfolio.",
    "Deposits decreased as customers moved balances into higher-yielding alternatives.",
    "The Company continues to monitor interest rate risk through its asset liability committee.",
    "Noninterest expense included salaries and employee benefits, occupancy and data processing costs.",
    "Regulatory capital ratios remained above the levels required to be considered well capitalized.",
    "Commercial real estate loans represent the largest portion of the loan portfolio.",
    "Liquidity is managed through cash, unpledged securities and borrowing capacity at the Federal Home Loan Bank.",
]
TRAPS = ["enrollment in the employee stock purchase plan", "fulfillment of customer orders",
         "Claudette Smith, a director", "machine learning models used in fraud screening", "AI-related vendor risk",
         "the generative capacity of the branch network", "a fulfillment center lease"]


def qi(q):
    return QS.index(q)


def disguise(term, rng):
    """A term as it might be typed in a filing: case, plural, a tag, a line break or a non-breaking space inside."""
    t = term
    r = rng.random()
    if r < 0.25:
        t = t.lower()
    elif r < 0.4:
        t = t.title() if not any(c.isupper() for c in t[1:]) else t
    if " " in t and rng.random() < 0.4:
        sep = rng.choice(["&nbsp;", "\n", " </span><span> ", "&#160;"])
        w = t.split(" ")
        k = rng.randrange(1, len(w))
        t = " ".join(w[:k]) + sep + " ".join(w[k:])
    if rng.random() < 0.25 and not t[-1].isdigit():
        t = t + "s"
    return t


def document(paragraphs):
    return "<html><body>\n" + "\n".join(f"<p style=\"font-size:10pt\">{p}</p>" for p in paragraphs) + "\n</body></html>"


def submission(acc, form, period, filed, cik, name, sic, main_html, exhibits):
    docs = [f"<DOCUMENT>\n<TYPE>{form}\n<SEQUENCE>1\n<FILENAME>d{acc[-6:]}.htm\n<TEXT>\n{main_html}\n</TEXT>\n</DOCUMENT>"]
    for i, (typ, txt) in enumerate(exhibits, start=2):
        docs.append(f"<DOCUMENT>\n<TYPE>{typ}\n<SEQUENCE>{i}\n<FILENAME>ex{i}.htm\n<TEXT>\n{txt}\n</TEXT>\n</DOCUMENT>")
    head = (f"<SEC-DOCUMENT>{acc}.txt : {filed}\n<SEC-HEADER>{acc}.hdr.sgml : {filed}\n"
            f"ACCESSION NUMBER:\t\t{acc}\nCONFORMED SUBMISSION TYPE:\t{form}\nPUBLIC DOCUMENT COUNT:\t\t{len(docs)}\n"
            f"CONFORMED PERIOD OF REPORT:\t{period}\nFILED AS OF DATE:\t\t{filed}\nDATE AS OF CHANGE:\t\t{filed}\n\n"
            f"FILER:\n\n\tCOMPANY DATA:\t\n\t\tCOMPANY CONFORMED NAME:\t\t\t{name}\n\t\tCENTRAL INDEX KEY:\t\t\t{cik:010d}\n"
            f"\t\tSTANDARD INDUSTRIAL CLASSIFICATION:\t{SIC_NAME.get(sic, 'FINANCE')} [{sic}]\n"
            f"\t\tIRS NUMBER:\t\t\t\t{random.randint(10**8, 10**9 - 1)}\n\t\tSTATE OF INCORPORATION:\t\t\tDE\n"
            f"\t\tFISCAL YEAR END:\t\t\t1231\n</SEC-HEADER>\n")
    return head + "\n".join(docs) + "\n</SEC-DOCUMENT>\n"


def main():
    a = argparse.ArgumentParser()
    a.add_argument("paper")
    a.add_argument("code")
    a.add_argument("out")
    a.add_argument("--seed", type=int, default=7)
    a.add_argument("--bhc", type=int, default=420)
    a.add_argument("--sec", type=int, default=300)
    o = a.parse_args()
    sys.path.insert(0, o.code)
    import keywords as kw
    terms = kw.read_terms(o.paper, "Our keyword dictionary", "For each filing")
    rng = random.Random(o.seed)
    random.seed(o.seed)
    npr = np.random.default_rng(o.seed)
    inp, tru = os.path.join(o.out, "inputs"), os.path.join(o.out, "truth")
    if os.path.exists(o.out):
        shutil.rmtree(o.out)
    for d in ["paper", "edgar", "y9c"]:
        os.makedirs(os.path.join(inp, d))
    os.makedirs(tru)
    shutil.copy(o.paper, os.path.join(inp, "paper", "paper.txt"))

    rssds = rng.sample(range(1_020_000, 5_600_000), o.bhc)
    ciks = rng.sample(range(700_000, 1_990_000), o.sec)
    effect = round(npr.uniform(-6, -1), 4)
    f = np.zeros(len(QS))
    f[qi("2020Q2"):qi("2020Q4") + 1] = [-5.0, -3.0, -1.5]
    f += np.linspace(0, 1.5, len(QS)) + npr.normal(0, 0.4, len(QS))
    banks, bq_rows = [], []
    y9c = {q: [] for q in QS}
    link_rows = []
    acc_n = 0
    for b, rssd in enumerate(rssds):
        sec = b < o.sec
        sic = (rng.choice(SIC_OTHER) if rng.random() < 0.08 else rng.choice(SIC_OK)) if sec else None
        kind = "none"
        if sec:
            r = rng.random()
            kind = "control" if r < 0.52 else "early" if r < 0.72 else "cohort2023" if r < 0.86 else "late"
        # presence in the FR Y-9C files
        start, end = 0, len(QS) - 1
        r = rng.random()
        if r < 0.08:
            start = rng.randrange(1, len(QS) - 1)
        elif r < 0.13:
            end = rng.randrange(1, len(QS) - 1)
        if rng.random() < 0.03:
            start = len(QS) - rng.randrange(1, 4)  # fewer than four quarters
        alpha = npr.normal(11, 3) + (1.5 if kind == "cohort2023" else 0)
        load = npr.normal(1, 0.4) + (0.6 if kind == "cohort2023" else 0)
        trend = npr.normal(0, 0.05) - (0.04 if kind == "cohort2023" else 0)
        E = float(np.exp(npr.normal(13.2, 1.1)))
        lev = npr.uniform(8, 12)
        name = f"{rng.choice(['FIRST', 'CITIZENS', 'PEOPLES', 'UNITED', 'HOME', 'VALLEY', 'COMMUNITY', 'SUMMIT'])} " \
               f"{rng.choice(['BANCORP', 'FINANCIAL CORP', 'BANCSHARES INC', 'HOLDING CO', 'FINANCIAL GROUP INC'])} {b}"
        # mention plan (a quarter index -> list of where a counted term goes)
        first_true = None
        mention_q = {}
        if kind == "early":
            first_true = rng.randrange(qi("2018Q1"), qi("2022Q4") + 1)
        elif kind == "cohort2023":
            first_true = rng.randrange(qi("2023Q1"), qi("2023Q4") + 1)
        elif kind == "late":
            first_true = rng.randrange(qi("2024Q1"), qi("2025Q4") + 1)
        if first_true is not None:
            for t in range(first_true, len(QS)):
                if t == first_true or rng.random() < 0.7:
                    mention_q[t] = rng.randrange(1, 4)
        # link dates: most from before the window; some start in 2022 with an unlinked early mention
        dt_start, special = 19900101, ""
        if sec and kind == "cohort2023" and rng.random() < 0.25:
            dt_start, special = 20220101, "mention_before_link"
        if sec and kind == "control" and rng.random() < 0.05:
            special = "only_in_exhibit"
        if sec and kind == "control" and 0.05 <= rng.random() < 0.10:
            special = "only_in_amendment"
        roe_true = {}
        ytd = 0
        ni_prev_ok = True
        for t, q in enumerate(QS):
            k = int(q[-1])
            Et = E * (1.01 ** t)
            roe = alpha + load * f[t] + trend * t + npr.normal(0, 1.5)
            if rng.random() < 0.006:
                roe += rng.choice([-1, 1]) * npr.uniform(25, 60)
            if kind == "cohort2023" and t >= first_true:
                roe += effect
            eq = int(round(Et))
            assets = int(round(Et * lev))
            ni_q = int(round(roe / 100 / 4 * eq))
            ytd = ni_q if k == 1 else ytd + ni_q
            if not (start <= t <= end):
                ni_prev_ok = False
                continue
            blank_eq = rng.random() < 0.01
            blank_ni = rng.random() < 0.01
            blank_as = rng.random() < 0.005
            ni_ok = (not blank_ni) and (k == 1 or ni_prev_ok)
            key_ok = ni_ok and not blank_eq and not blank_as
            roe_v = ni_q * 4 / eq * 100 if (ni_ok and not blank_eq) else np.nan
            roa_v = ni_q * 4 / assets * 100 if (ni_ok and not blank_as) else np.nan
            bq_rows.append((rssd, q, roe_v, roa_v, int(key_ok)))
            ni_prev_ok = not blank_ni
            y9c[q].append([str(rssd), f"{q[:4]}{QEND[k]}", name, "" if blank_as else str(assets),
                           "" if blank_eq else str(eq), "" if blank_eq else str(eq + rng.randrange(0, 2000)),
                           "" if blank_ni else str(ytd), str(rng.randrange(0, 90000))])
            roe_true[q] = roe_v
        if not sec:
            banks.append((rssd, "", "", 0, 0, "", kind, special))
            continue
        cik = ciks[b]
        linked = int(rng.random() >= 0.03)
        if linked:
            link_rows.append((cik, rssd, dt_start, 99991231))
        # filings: every quarter of presence, plus two quarters before presence for some
        first_counted = None
        n_filed = n_linked_filed = 0
        for t, q in enumerate(QS):
            if t < start - 2 or t > end:
                continue
            k, y = int(q[-1]), int(q[:4])
            form = "10-K" if k == 4 else "10-Q"
            period = f"{y}{QEND[k]}"
            if k == 4:
                filed = f"{y + 1}{rng.choice(['0226', '0301', '0310'])}"
            else:
                filed = f"{y}{['', '0508', '0807', '1106'][k]}"
            paras = rng.sample(BOILER, 5)
            if rng.random() < 0.3:
                paras.insert(rng.randrange(len(paras)), f"The Company noted {rng.choice(TRAPS)}.")
            exhibits = [("EX-31.1", "<p>Certification of the principal executive officer.</p>"),
                        ("EX-32.1", "<p>Certification pursuant to 18 U.S.C. Section 1350.</p>")]
            put = 0
            if t in mention_q:
                if special == "mention_before_link" and t == first_true:
                    pass
                put = mention_q[t]
                # a 2023 first mention that sits only in the 10-K of the year, filed the next year
                if kind == "cohort2023" and t == first_true and k == 4:
                    put = max(put, 1)
            if special == "mention_before_link" and t == qi("2021Q2"):
                put = 1
            for _ in range(put):
                paras.insert(rng.randrange(len(paras) + 1),
                             f"We continue to evaluate {disguise(rng.choice(terms), rng)} for internal use.")
            if special == "only_in_exhibit" and t == qi("2023Q2"):
                exhibits.append(("EX-99.1", f"<p>Press release: the bank explores {rng.choice(terms)}.</p>"))
            acc_n += 1
            acc = f"{cik:010d}-{str(y)[2:]}-{acc_n:06d}"
            txt = submission(acc, form, period, filed, cik, name, sic, document(paras), exhibits)
            d = os.path.join(inp, "edgar", str(cik))
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, acc + ".txt"), "w").write(txt)
            if special == "only_in_amendment" and t == qi("2023Q3"):
                acc_n += 1
                acc2 = f"{cik:010d}-{str(y)[2:]}-{acc_n:06d}"
                p2 = paras + [f"Amended to add {rng.choice(terms)}."]
                open(os.path.join(d, acc2 + ".txt"), "w").write(
                    submission(acc2, form + "/A", period, filed, cik, name, sic, document(p2), exhibits))
            n_filed += 1
            n_linked_filed += int(bool(linked) and int(period) >= dt_start)
            counted = put > 0 and sic in SIC_OK and linked and (int(period) >= dt_start)
            if counted and first_counted is None:
                first_counted = q
        banks.append((rssd, cik, sic, int(sic in SIC_OK and n_filed > 0), int(n_linked_filed > 0), first_counted or "", kind, special))
    # non-SEC bank holding companies of other SIC codes are not linked; a few filers are left out of the link table
    hdr = ["RSSD9001", "RSSD9999", "RSSD9017", "BHCK2170", "BHCK3210", "BHCKG105", "BHCK4340", "BHCK4074"]
    for q, rows in y9c.items():
        k = int(q[-1])
        with open(os.path.join(inp, "y9c", f"BHCF{q[:4]}{QEND[k]}.txt"), "w") as fh:
            fh.write("^".join(hdr) + "\n")
            rng.shuffle(rows)
            for r in rows:
                fh.write("^".join(r) + "\n")
    with open(os.path.join(inp, "link.tsv"), "w") as fh:
        fh.write("cik\trssd\tdt_start\tdt_end\n")
        for r in link_rows:
            fh.write("\t".join(map(str, r)) + "\n")
    with open(os.path.join(tru, "bank_quarter.tsv"), "w") as fh:
        fh.write("rssd\tquarter\troe\troa\tkey_ok\n")
        for r in bq_rows:
            fh.write(f"{r[0]}\t{r[1]}\t{r[2]!r}\t{r[3]!r}\t{r[4]}\n")
    with open(os.path.join(tru, "banks.tsv"), "w") as fh:
        # sic_ok: an eligible SIC code and at least one filing; linked: at least one filing inside the link's dates
        fh.write("rssd\tcik\tsic\tsic_ok\tlinked\tfirst_quarter\tkind\tspecial\n")
        for r in banks:
            fh.write("\t".join(map(str, r)) + "\n")
    open(os.path.join(tru, "effect.txt"), "w").write(f"planted effect on annualized ROE for the 2023 cohort\t{effect}\n")
    print(f"made {o.bhc} holding companies, {o.sec} SEC filers, {acc_n} filings in {o.out}")


if __name__ == "__main__":
    main()
