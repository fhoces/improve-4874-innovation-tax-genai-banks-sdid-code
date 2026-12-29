# Improvement of "The Innovation Tax: Generative AI Adoption, Productivity Paradox, and Systemic Risk in the U.S. Banking Sector" (Kikuchi, 2026)

arXiv 2602.02607, version 1 (2 February 2026).

**What was improved, and how it was checked: see the report, [IMPROVEMENT-REPORT.md](IMPROVEMENT-REPORT.md).**

This repository holds one improvement made by the census of quantitative analyses of AI and the US economy: Python code, written from the paper
by the census project, for the chain from public bank filings to the synthetic difference-in-differences estimate of Table 6 (the effect of
generative AI adoption on return on equity), with tests on made-up files. The code has never run on real filings and gives no number of the
study. Everything is in `improved/`. It holds none of the author's materials and no input data.

## Where to get the original materials

- **The paper**: https://arxiv.org/abs/2602.02607v1. The author published no code, no data and no list of banks. Section 2 of the report lists
  the places searched. The code reads the keyword dictionary of Section 4.2 from a plain-text copy of the paper (for example made with
  `pdftotext`), saved as `paper/paper.txt` in the inputs folder.
- **SEC EDGAR** (public): 10-Q and 10-K full submission files (`.txt`, with the SEC header) of filers with SIC codes 6020, 6022, 6029, 6035,
  6036, 6141, 6159 and 6712, 2018 to 2026, from https://www.sec.gov/Archives/edgar/, one folder per CIK under `edgar/`. The SEC asks automated
  clients to declare themselves in the User-Agent header.
- **FR Y-9C** (public): the FFIEC National Information Center bulk files `BHCFyyyymmdd.txt`, 2018Q1 to 2025Q4, from
  https://www.ffiec.gov/npw/FinancialReport/FinancialDataDownload, under `y9c/`.
- **CIK to RSSD table** (`link.tsv`, columns cik, rssd, dt_start, dt_end): built by the user. The New York Fed CRSP-FRB link file
  (https://www.newyorkfed.org/research/banking_research/crsp-frb) links CRSP PERMCO to RSSD; the CRSP table from PERMCO to CIK is licensed. The
  paper adds name matching that it does not describe.

## Running

Python 3 with numpy, pandas and scipy; R with the package synthdid for the tests. From `improved/`:

    python3 code/run_all.py <inputs folder> <out folder>                  # the chain on real files
    python3 test/make_fake.py <paper text> code <fake folder>             # made-up files in the layout of the real ones
    python3 test/run_tests.py <fake folder> code <work folder> --full     # tests, about two minutes
    python3 test/plant.py <fake folder> code <work folder>                # 21 planted errors, each must be caught

The synthetic difference-in-differences estimator in `code/sdid.py` is taken from the census project's improvement of "Displacement or
Complementarity" (https://github.com/fhoces/improve-344-displacement-or-complementarity) and extended.
