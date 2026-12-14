# SPDX-License-Identifier: Apache-2.0
# Closed forms and leading factors for very small arguments. The decimal
# script checks the omitted terms by integrating the original densities.
stopifnot(as.character(getRversion())=="4.6.2")
options(warn=2)
emit <- function(key,x) {
    stopifnot(all(is.finite(x)))
    cat(key,paste(sprintf("%.17g",x),collapse="\t"),sep="\t")
    cat("\n")
}
small <- 2^c(-1074,-1073,-1060,-1030,-1023,-1022,-1018,-1000,-700,-511,-255)
large <- c(2^c(255,511,700,1000,1018,1022,1023),.Machine$double.xmax)
emit("small", small)
emit("large", large)
pairs <- rbind(c(.25,2),c(2,.25),c(2,2),c(1,1),c(8,4),c(7.5,13.5),c(250,512))
for (i in seq_len(nrow(pairs))) {
    a <- pairs[i,1]/2
    b <- pairs[i,2]/2
    left <- a*(log(small)+log(a/b))-lbeta(a,b)
    right <- b*(log(b/a)-log(large))-lbeta(a,b)
    emit(paste0("Fleft",i), left-log(a))
    emit(paste0("Fright",i),right-log(b))
    emit(paste0("Fpdf",i), c(left-log(small), right-log(large)))
}
for (df in c(.25,1,2,4.5,16,64)) {
    a <- df/2
    ell <- a*(log(small)-log(2))-lgamma(a)
    emit(paste0("Cleft",4*df), ell-log(a))
    emit(paste0("Cpdf",4*df),ell-log(small))
}
# With df2=2 the CDF equals (a*x/(1+a*x))^a, a=df1/2.
for (df in c(4,16,64,256)) {
    a <- df/2
    v <- exp(log(small)/a)
    emit(paste0("Fcut",df),v/((1-v)*a))
}
# In this example both input and result are finite but the unscaled
# observation difference and the quantile product can overflow.
size <- 2^1023
z <- c(-1,-.5,0,.5,1) - 1
emit("normalCdf", pnorm(z))
emit("normalSf", pnorm(z,lower.tail=FALSE))
emit("normalPdf", dnorm(z,log=TRUE)-log(size))
p <- c(.005,.01,.02,.1,.5,.68)
emit("normalP",p)
emit("normalCut",(1+qnorm(p))*size)
