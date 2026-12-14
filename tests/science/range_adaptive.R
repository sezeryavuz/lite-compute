# SPDX-License-Identifier: Apache-2.0
# Independent finite-df reference. Uses neither ptukey nor qtukey.
# Integrate the probability that the minimum is too small given the
# maximum, then average over the scale of an independent chi variate.
options(warn = 2)
stopifnot(as.character(getRversion()) == "4.6.2")

area <- function(f, lo, hi) {
    out <- integrate(f, lo, hi, rel.tol=2e-13, abs.tol=2e-26,
                     subdivisions=300L, stop.on.error=TRUE)
    stopifnot(is.finite(out$value), out$message == "OK")
    out$value
}

# The finite limits below are checked against the excluded probability.
# The bound for the maximum uses a union bound for either tail.
survive <- function(q, k, df) {
    stopifnot(q >= 0, q <= 16, k >= 2, k <= 10, df >= 2, df <= 150000)
    if (q == 0) return(1)
    scale <- sqrt(2 * df)
    lo <- max(-scale, -14)
    hi <- 18
    x2 <- function(t) df * (1 + t/scale)^2
    omitted <- pchisq(x2(lo), df) + pchisq(x2(hi), df, lower.tail=FALSE)
    stopifnot(omitted + 2*k*pnorm(-13) < 1e-32)
    conditional <- function(s) {
        density <- function(x) {
            a <- pnorm(x)
            ratio <- pmin(1, pnorm(x - q*s) / a)
            outside <- -expm1((k-1) * log1p(-ratio))
            k * dnorm(x) * a^(k-1) * outside
        }
        area(density, -13, 13)
    }
    integrand <- function(t) {
        s <- 1 + t / scale
        (2*df/scale) * s * dchisq(x2(t), df) * vapply(s, conditional, 0.0)
    }
    # Keep the mode of the scale density near the origin even for large df.
    area(integrand, lo, 0) + area(integrand, 0, hi)
}

critical <- local({
    cache <- new.env(parent=emptyenv())
    function(k, df) {
        key <- sprintf("%d %.17g", k, df)
        if (!is.null(cache[[key]])) return(cache[[key]])
        root <- uniroot(function(q) survive(q,k,df) - .05, c(0,16),
                        tol=5e-14, check.conv=TRUE)
        stopifnot(abs(root$f.root) < 1e-13)
        cache[[key]] <- root$root
        root$root
    }
})

emit <- function(name, values) {
    stopifnot(all(is.finite(values)))
    cat(name, paste(sprintf("%.17g", values), collapse="\t"), sep="\t")
    cat("\n")
}

# A one-pair comparison also has a direct t identity.
for (df in c(2, 5.5, 15, 500, 149990)) {
    target <- 2*pt(-3/sqrt(2), df)
    stopifnot(abs(survive(3,2,df)-target) < 5e-14)
    stopifnot(abs(critical(2,df)-sqrt(2)*qt(.975, df)) < 5e-12)
}

grid <- rbind(
  c(2,  2,    3), c(3,  15,    4), c(4,  5.125, 3.25),
  c(5,  8.5,  6), c(6,  21,    4), c(7,  32.25, 2),
  c(8,  51,   6), c(9,  58.75, 4), c(10, 72,    5),
  c(5,  24999,  4), c(5,  25000, 4), c(5,  25001, 4),
  c(10, 99999,  4), c(10, 100000,4), c(10, 100001,4),
  c(10, 149990, 4), c(4,  500,  11), c(10, 500,  14)
)
for (i in seq_len(nrow(grid))) {
    k <- grid[i,1]
    df <- grid[i,2]
    q <- grid[i,3]
    emit(paste0("point", i), c(k, df, q, survive(q,k,df), critical(k,df)))
}

compare <- function(name, groups) {
    k <- length(groups)
    n <- lengths(groups)
    means <- vapply(groups, mean, 0.0)
    variances <- vapply(groups, var, 0.0)
    pooled <- sum((n-1)*variances)/sum(n-1)
    for (j in 2:k) for(i in 1:(j-1)) for (kind in c("pooled","welch")) {
        diff <- means[j] - means[i]
        if (kind == "pooled") {
            df <- sum(n-1)
            se <- sqrt(pooled*(1/n[i] + 1/n[j])/2)
        } else {
            a <- variances[i]/n[i]
            b <- variances[j]/n[j]
            df <- (a+b)^2/(a^2/(n[i]-1) + b^2/(n[j]-1))
            se <- sqrt((a+b)/2)
        }
        half <- se*critical(k, df)
        emit(paste0(name,".",kind,j,"-",i),
             c(diff, df, diff-half, diff+half, survive(abs(diff)/se, k, df)))
    }
}
balanced <- list(1:6, 4:9, c(10:14,16))
unequal <- list(c(2,3,3,4,5,7), c(4,5,7:11,14), c(-2,0:8,10))
compare("balanced", balanced)
compare("unequal", unequal)
compare("four", c(unequal, list(c(-4,-1,1,2,5,7,9))))
