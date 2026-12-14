# SPDX-License-Identifier: Apache-2.0
# Compare base R distribution calls with the independent decimal integrals.
# Retain discrepancies and any warning as evidence for review.
stopifnot(as.character(getRversion())=="4.6.2")
emit <- function(label, values) {
  cat(label,paste(sprintf("%.17g",values),collapse="\t"),sep="\t")
  cat("\n")
}
powers <- c(25,38,55,67,97)
other <- c(.5,1,2,7.125)
e <- c(-1023,-512,-201,-200,-150,-96,-54,-30,-12,0,1,7,14)
for(k in powers){
  df <- 2^(1-k)
  xs <- 2^c(e,k-3)
  for(b in other){
    key <- paste0("F",k,"_",b)
    emit(paste0(key,"_survival"),pf(xs,df,2*b,lower.tail=FALSE))
    emit(paste0(key,"_cdf"),pf(1/xs,2*b,df))
  }
  emit(paste0("Chi",k,"_survival"),pchisq(2^e[e<=1],df,lower.tail=FALSE))
}

# At the first input, integrate the log-gamma derivative on the real axis
# for log(a B(a,b)). z=a*x/(a*x+b) is below 2^-1046. Replacing log(z)
# by log(a)+log(x)-log(b) and (1-t)^(b-1) by 1 changes log(F) by less
# than 2^-1041. No small ratio or 1 - probability is formed in binary64.
for(k in powers){
  a <- 2^-k
  for(b in other){
    area <- integrate(function(t) digamma(1+a*t)-digamma(b+a*t),0,1,
        rel.tol=1e-12,abs.tol=1e-13,stop.on.error=TRUE)
    stopifnot(area$abs.error < 1e-12, area$message=="OK")
    logz <- log(a)-1023*log(2)-log(b)
    emit(paste0("F",k,"_",b,"_integral"),-expm1(a*(logz-area$value)))
  }
}
