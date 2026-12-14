# SPDX-License-Identifier: Apache-2.0
# Independently specified quantitative checks. No LiteCompute packages.
stopifnot(getRversion()=="4.6.2")
options(digits=17)
emit <- function(key, x) cat(key, "\t", paste(sprintf("%.17g", x), collapse=" "), "\n", sep="")
y <- c(5,4,4,6,8,9)
m <- lm(y ~ I(1:6))
emit("sandwichHC3",sqrt(diag(sandwich::vcovHC(m,type="HC3"))))
x <- rep(-2:2,4)
g <- factor(rep(c("A","B","A","B"),each=5),levels=c("A","B"))
y <- c(5,2,3,7,10,9,4,7,12,18,3,1,4,6,11,7,5,9,11,16)
fit <- lm(y~x+g+I(x^2)+x:g)
emit("expanded",c(coef(fit),summary(fit)$coefficients[,2],summary(fit)$r.squared,deviance(fit)))
emit("expandedHC3",sqrt(diag(sandwich::vcovHC(fit,type="HC3"))))
values <- data.frame(y=c(-500,2:10,50,8,0:10,11.5,80,900),
                     g=rep(c("A","B"),c(12,14)))
a <- WRS2::yuen(y ~ g, data=values, tr=.20)
emit("yuen20",c(a$diff,a$test,a$df,a$p.value,a$conf.int))
chi <- chisq.test(matrix(c(11,22,33,14),2,byrow=TRUE),correct=FALSE)
emit("chiDetails",c(chi$p.value,chi$parameter,t(chi$expected),t(chi$residuals),t(chi$stdres)))

# Invert the conditional hypergeometric family in log odds. Explicit
# root tolerance avoids the coarse default inverse in older R versions.
conditional <- function(key, a,b,c,d) {
    k <- max(0,a-d):min(a+b,a+c)
    logBase <- dhyper(k,a+c,b+d,a+b,log=TRUE)
    pk <- function(t) {
        z <- logBase+k*t
        mass <- exp(z-max(z))
        mass/sum(mass)
    }
    root <- function(f) exp(uniroot(f,c(-60,60),tol=1e-14,check.conv=TRUE)$root)
    odds <- if(a==min(k)) 0 else if(a==max(k)) Inf else root(function(t) sum(pk(t)*(k-a)))
    lo <- if(a==min(k)) 0 else root(function(t) sum(pk(t)[k>=a])-.025)
    hi <- if(a==max(k)) Inf else root(function(t) sum(pk(t)[k<=a])-.025)
    p <- fisher.test(matrix(c(a,b,c,d),2,byrow=TRUE))$p.value
    emit(key,c(p,odds,lo,hi))
}
conditional("conditional",1,9,11,3)
conditional("zeroOdds",0,8,5,3)
conditional("unboundedOdds",8,0,3,5)
conditional("balanced",5,5,5,5)
emit("extremeT",pt(-100,df=100,log.p=TRUE)+log(2))
emit("tailNormal",pnorm(40,lower.tail=FALSE,log.p=TRUE))
emit("tailPoisson",ppois(200,lambda=1,lower.tail=FALSE,log.p=TRUE))
emit("tailBinomial",pbinom(899,1000,.01,lower.tail=FALSE,log.p=TRUE))
emit("tailF",pf(10000,12,400,lower.tail=FALSE,log.p=TRUE))
emit("tailChi",pchisq(2000,12,lower.tail=FALSE,log.p=TRUE))
