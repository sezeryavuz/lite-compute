# SPDX-License-Identifier: Apache-2.0
# Evaluate the base problem directly. Changing either measurement unit
# multiplies the original estimates and intervals by known binary powers.
stopifnot(as.character(getRversion()) == "4.6.2")
options(warn=2)
observed <- data.frame(x=rep(c(-1,1), each=4), y=c(-2,0,-2,0,4,6,4,6))
model <- lm(y ~ x, data=observed)
beta <- coef(model)
# The sum of squared leave-one-out changes about the full-sample
# estimate gives the diagonal of the HC3 sandwich covariance.
removed <- vapply(1:8, function(i) coef(lm(y ~ x, data=observed[-i,])), beta)
jack <- sqrt(rowSums((removed - beta)^2))
ordinary <- coef(summary(model))
emit <- function(name, values) {
    stopifnot(all(is.finite(values)))
    cat(name, paste(sprintf("%.17g", values),collapse="\t"), sep="\t")
    cat("\n")
}
emit("model", c(beta, deviance(model), sum((observed$y - mean(observed$y))^2),
                summary(model)$r.squared, summary(model)$adj.r.squared, df.residual(model)))
emit("fitted", fitted(model))
emit("residual", residuals(model))
emit("leverage", hatvalues(model))
emit("influence", cooks.distance(model))
for (i in 1:2) {
    emit(paste0("linear", i), c(ordinary[i,], confint(model)[i,]))
    z <- beta[i] / jack[i]
    emit(paste0("hc3", i), c(beta[i], jack[i], z, 2*pnorm(-abs(z)),
                            beta[i] + qnorm(c(0.025, 0.975))*jack[i]))
}
