# SPDX-License-Identifier: Apache-2.0
# The 120,000-row balanced design has X'X = nI and SSE = n.
stopifnot(as.character(getRversion()) == "4.6.2")
options(warn=2)
df <- 120000 - 3
s <- 1/sqrt(df)
critical <- qt(0.975, df)
for (b in c(10, 2, -3)) {
    t <- b/s
    lp <- log(2) + pt(abs(t), df, lower.tail=FALSE, log.p=TRUE)
    fields <- c(b, s, t, lp, b-critical*s, b+critical*s)
    stopifnot(all(is.finite(fields)), lp < log(.Machine$double.xmin))
    cat(paste(sprintf("%.17g", fields), collapse="\t"), "\n", sep="")
}
