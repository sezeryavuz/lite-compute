# SPDX-License-Identifier: Apache-2.0
# Diagnostic only. Compare R's quantile with an accurate root of the
# same CDF to separate the contributions of integration and inversion.
stopifnot(as.character(getRversion()) == "4.6.2")
options(warn=2)
k <- c(2:10, 5,5,5, 10,10,10,10, 4,10)
df <- c(2,15,5.125,8.5,21,32.25,51,58.75,72,24999,25000,25001,
        99999,100000,100001,149990,500,500)
q <- c(3,4,3.25,6,4,2,6,4,5,rep(4,7),11,14)
stopifnot(length(k)==length(df),length(k)==length(q))
for (j in seq_along(k)) {
    p <- ptukey(q[j], k[j], df[j],lower.tail=FALSE)
    direct <- qtukey(.95,k[j],df[j])
    f <- function(x) ptukey(x,k[j],df[j]) - .95
    root <- uniroot(f,c(0,16),tol=5e-14,check.conv=TRUE)
    stopifnot(abs(root$f.root) < 1e-13)
    values <- c(k[j],df[j],q[j],p,direct,root$root,
                ptukey(q[j],k[j],Inf,lower.tail=FALSE),qtukey(.95,k[j],Inf))
    stopifnot(all(is.finite(values)))
    cat(paste0("point",j),paste(sprintf("%.17g",values),collapse="\t"),sep="\t")
    cat("\n")
}
