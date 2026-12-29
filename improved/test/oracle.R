# Test oracle only (not part of the chain): R synthdid on a matrix written by the test.
# Rscript oracle.R <matrix.csv> <N0> <T0> <out.tsv> [bootstrap reps]
suppressMessages(library(synthdid))
a = commandArgs(trailingOnly = TRUE)
Y = as.matrix(read.csv(a[1], row.names = 1, check.names = FALSE))
N0 = as.integer(a[2]); T0 = as.integer(a[3])
est = synthdid_estimate(Y, N0, T0)
w = attr(est, "weights")
out = sprintf("tau\t%.12f", as.numeric(est))
out = c(out, sprintf("omega\t%s", paste(sprintf("%.12f", w$omega), collapse = ",")))
out = c(out, sprintf("lambda\t%s", paste(sprintf("%.12f", w$lambda), collapse = ",")))
if (length(a) >= 5) {
  set.seed(1)
  out = c(out, sprintf("se_bootstrap\t%.12f", sqrt(vcov(est, method = "bootstrap", replications = as.integer(a[5])))))
}
out = c(out, sprintf("synthdid_version\t%s", as.character(packageVersion("synthdid"))))
writeLines(out, a[4])
