# The Innovation Tax (Kikuchi, 2026): code written from the paper

The report is [../IMPROVEMENT-REPORT.md](../IMPROVEMENT-REPORT.md). Every open choice is a named switch in `code/settings.json`, with its place
in the paper; `out/choices.tsv` lists them. `out/checks.txt` holds the checks on made-up files and the planted errors. No number in this folder
is a result of the study.

- `code/keywords.py`: reads the 20 terms of Section 4.2 from the paper's text at run time and counts them in a filing (eq. 22).
- `code/chain.py`: SEC filings to mentions by bank and quarter; CIK to RSSD link by date; FR Y-9C to return on equity (eq. 25); winsorizing;
  the sample of Section 4.5; adopters, controls and the treated banks of Table 6; the balanced panel.
- `code/sdid.py`: synthetic difference-in-differences (Arkhangelsky and co-authors, 2021) as in the R package synthdid, with the bootstrap.
- `code/run_all.py`: one command for the whole chain.
- `test/`: the generator of made-up files, the tests (against the generator's truth and against R synthdid), the edge tests, the planted
  errors, and the printed targets (`targets.tsv`) for whoever runs the chain on the real files.
