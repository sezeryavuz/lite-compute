# SPDX-License-Identifier: Apache-2.0
# R 4.6.2. Inputs are deliberately independent of the application parser.
stopifnot(getRversion() == "4.6.2")
options(digits=17)
emit <- function(key, x) cat(key, "\t", paste(sprintf("%.17g", x), collapse=" "), "\n", sep="")
a <- c(10,11,12)
b <- c(12,12,13,15)
for (kind in c("welch","student","paired","one")) {
  z <- switch(kind, welch=t.test(b,a), student=t.test(b,a,var.equal=TRUE),
              paired=t.test(1:3, rep(0,3), paired=TRUE), one=t.test(a,mu=10))
  emit(kind,c(z$statistic,z$parameter,z$stderr,z$p.value,z$conf.int))
}
tab <- matrix(c(1,9,11,3),2,byrow=TRUE)
emit("fisher",fisher.test(tab)$p.value)
emit("wilson",prop.test(3,8,correct=FALSE)$conf.int)
emit("holm",p.adjust(c(.01,.03,.04),"holm"))
emit("bh",p.adjust(c(.01,.03,.04),"BH"))
x <- c(1,2,3,4,5,6)
y <- c(5,4,4,6,8,9)
emit("summary",c(mean(y),var(y),sd(y),quantile(y),mad(y,constant=1)))
emit("association",c(cov(x,y),cor(x,y),cor(x,y,method="spearman"),cor.test(x,y)$conf.int))
emit("u",wilcox.test(1:3,4:6,exact=TRUE)$p.value)
emit("signed",wilcox.test(1:3,exact=TRUE)$p.value)
m <- lm(y ~ x)
q <- qr.Q(m$qr)
r <- qr.R(m$qr)
meat <- crossprod(q * (residuals(m)/(1-hatvalues(m))))
emit("hc3",sqrt(diag(solve(r) %*% meat %*% t(solve(r)))))
g <- factor(rep(c("A","B","C"),each=6))
v <- c(1:6,4:9,10,11,12,13,14,16)
for (eq in c(TRUE,FALSE)) {
  z <- oneway.test(v ~ g,var.equal=eq)
  emit(if (eq) "anova" else "welch_anova", c(z$statistic,z$parameter,z$p.value))
}
emit("tukey",as.vector(TukeyHSD(aov(v~g))$g))
se <- sqrt((var(v[1:6])+var(v[13:18]))/6)
df <- 5*(var(v[1:6])+var(v[13:18]))^2/(var(v[1:6])^2+var(v[13:18])^2)
emit("games",ptukey(sqrt(2)*abs(mean(v[1:6])-mean(v[13:18]))/se,3,df,lower.tail=FALSE))
emit("kruskal",kruskal.test(v,g)$statistic)
emit("chi",chisq.test(matrix(c(11,22,33,14),2),correct=FALSE)$statistic)
for (family in c("norm","t","chisq","f","binom","pois")) {
  args <- switch(family,norm=list(1,2),t=list(5),chisq=list(3),f=list(3,5),binom=list(10,.2),pois=list(2))
  calc <- function(prefix,value,...) do.call(paste0(prefix,family),c(list(value),args,list(...)))
  emit(family,c(calc("d",2),calc("p",2),calc("p",2,lower.tail=FALSE),calc("q",.75)))
}
n <- 120000L
idx <- 0:(n-1)
x <- (-1)^(1+idx%/%4)
z <- (-1)^(1+idx%/%2)
y <- 10+2*x-3*z+(-1)^(idx+1)
for (delta in c(0,8)) {
  y[n] <- y[n]+delta
  m <- lm(y~x+z,na.action=na.fail)
  emit(paste0("factorial",delta),c(coef(m),summary(m)$coefficients[,2],summary(m)$r.squared))
}

# Fractional input, asymmetrically spaced. The median and MAD need more
# places than their inputs. Include both divisor conventions.
for (i in 1:3) {
  v <- list(c(.1,.2,.4,.8),c(-3.5,1,1,7.5,13),c(.1,.2))[[i]]
  n <- length(v)
  emit(paste0("reduction", i),c(n,sum(v),mean(v),min(v),max(v),median(v),
      quantile(v,.1,type=7),IQR(v,type=7),mad(v,constant=1),var(v),sd(v),
      var(v)*(n-1)/n,sd(v)*sqrt((n-1)/n)))
}
level <- c("cold","mild","hot","burning")
ord <- function(x) as.integer(ordered(x,levels=level))
a <- ord(c("cold","hot","hot","burning","burning"))
b <- ord(c("cold","cold","mild","mild","hot"))
cgroup <- ord(c("mild","mild","hot","hot","hot"))
emit("ordinalU",wilcox.test(a,b,correct=FALSE,exact=FALSE)$statistic)
emit("ordinalRho",cor(c(a,b),1:10,method="spearman"))
kw <- kruskal.test(list(a,b,cgroup))
emit("ordinalKW",c(kw$statistic,kw$p.value))
# Missing group and missing outcome are separate from a literal "None".
id <- c("a","a","b","b",NA,"d","e","f")
arm <- factor(c("L","L","L","R","R",NA,"None","R"),levels=c("R","L","None","unused"))
flag <- factor(c("yes","no",NA,"yes","yes","yes","no",NA),levels=c("no","yes","other"))
observed <- table(arm,flag)
emit("missingMargins",c(length(id),length(unique(na.omit(id))),sum(duplicated(na.omit(id))),
  sum(is.na(id)),sum(complete.cases(arm,flag)),sum(complete.cases(id,arm,flag)),as.vector(t(observed))))
emit("byArm",as.vector(t(sapply(split(seq_along(arm),arm),function(i)
  c(length(i),length(unique(na.omit(id[i]))),sum(is.na(id[i])),sum(is.na(flag[i])))))))
for (x in c(0L,8L)) {
  out <- suppressWarnings(prop.test(x,8L,correct=FALSE))
  emit(paste0("wilson",x),out$conf.int)
}
# Tiny lower tails and finite mass with exactly representable binary input.
emit("lowerChi",pchisq(.125,400,log.p=TRUE))
emit("lowerT",pt(-1e5,100,log.p=TRUE))
emit("lowerF",pf(.00001,400,12,log.p=TRUE))
emit("lowerPoisson",ppois(5,1000,log.p=TRUE))
emit("lowerBinomial",pbinom(10,1000,.9,log.p=TRUE))
emit("densityPoisson",dpois(200,1,log=TRUE))
emit("densityBinomial",dbinom(900,1000,.01,log=TRUE))
emit("pBeyond",pnorm(38.5,lower.tail=FALSE,log.p=TRUE))

# Subtract the exact common datum before fitting. The observation-level
# challenge adds 2^52 to these integers. The contrasts below are invariant.
z <- c(0,1,2,5,2,5,7,8)
x <- 0:7
k <- cor.test(x,z)
emit("shiftAssoc",c(cov(x,z),k$estimate,k$p.value,k$conf.int))
emit("shiftOrder",c(IQR(z),mad(z,constant=1),var(z),sd(z)))
a <- c(0,1,2,3,5,8,13,19,20,30)
b <- c(5,6,8,9,13,14,17,18,19,21,22,29)
for (kind in c("Welch","Student","One")) {
  t <- switch(kind, Welch=t.test(b,a), Student=t.test(b,a,var.equal=TRUE),
              One=t.test(z-.5,mu=0))
  emit(paste0("shift",kind),c(if(kind=="One")mean(z)-.5 else mean(b)-mean(a),
      t$statistic,t$parameter,t$stderr,t$p.value,t$conf.int))
}
s <- c(a,b)
g <- factor(rep(c("A","B"),c(length(a),length(b))))
for (common in c(TRUE,FALSE)) {
  fit <- oneway.test(s~g,var.equal=common)
  emit(if(common)"shiftF" else "shiftWelchF",c(fit$statistic,fit$parameter,fit$p.value))
}
fit <- lm(z~x)
hc3 <- sum(((x-mean(x))/sum((x-mean(x))^2)*residuals(fit)/(1-hatvalues(fit)))^2)
emit("shiftLinear",c(coef(fit)[2],deviance(fit),summary(fit)$r.squared,
     summary(fit)$coefficients[2,2],sqrt(hc3),residuals(fit)))

shiftGroups <- lm(s~g)
emit("shiftWithin",c(var(a),var(b),summary(shiftGroups)$r.squared,residuals(shiftGroups)))

# One three-measurement matrix with a common mask and tied ranks.
i <- 1:51
tab <- data.frame(x=i%%9,y=(52-i)%%7,z=i*(1+i%%2))
tab$x[5] <- tab$y[6] <- tab$z[7] <- NA_integer_
v <- na.omit(tab)
for (method in c("covariance","pearson","spearman")) {
  m <- if (method=="covariance") cov(v) else cor(v,method=method)
  emit(paste0("matrix",method),m[lower.tri(m)])
}
emit("matrixRanks",as.vector(t(sapply(v,rank,ties.method="average"))))
# A family with equal p-values, a boundary at one and input out of order.
mixed <- c(.3,.06,.06,.01,.002,1)
emit("mixedHolm",p.adjust(mixed,method="holm"))
emit("mixedBH",p.adjust(mixed,method="BH"))

# Unequal group sizes. Preserve construction order, including the null
# contrast between the first and last groups.
arms <- list(A=c(2,3,3,4,5,7), B=c(4,5,7,8,9,10,11,14), C=c(-2,0,1,2,3,4,5,6,7,8,10))
n <- lengths(arms)
g <- factor(rep(names(arms),n),levels=names(arms))
v <- unlist(arms,use.names=FALSE)
m <- vapply(arms,mean,0)
stopifnot(identical(as.numeric(m),c(4,8.5,4)))
kramer <- TukeyHSD(aov(v~g),ordered=FALSE,conf.level=.95)$g
stopifnot(identical(rownames(kramer),c("B-A","C-A","C-B")))
emit("kramer",as.vector(kramer))
terms <- vapply(arms,var,0)/n
games <- t(combn(3,2,function(ij) {
  difference <- diff(m[ij])
  d <- terms[ij]
  df <- sum(d)^2/sum(d^2/(n[ij]-1))
  scale <- sqrt(sum(d)/2)
  radius <- qtukey(.95,3,df)*scale
  c(difference,difference-radius,difference+radius,
    ptukey(abs(difference)/scale,3,df,lower.tail=FALSE),df)
}))
emit("gamesUnequal",as.vector(games))

# With only two groups the simultaneous family is a single contrast.
for (eq in c(TRUE,FALSE)) {
  pair <- t.test(arms$B,arms$A,var.equal=eq)
  emit(if (eq) "twoCommon" else "twoWelch",
       c(-diff(pair$estimate),pair$conf.int,pair$p.value,pair$parameter))
}

# Tail references. Randomly allocate the pooled ranks without replacement.
# Under paired sign permutations each nonzero rank receives an independent sign.
logTwo <- function(z) log(2)+pnorm(abs(z),lower.tail=FALSE,log.p=TRUE)
rankSum <- function(n, tied=FALSE) {
  v <- if(tied) rep(0:1,each=n) else seq_len(2*n)
  r <- rank(v)
  z <- sum(r[seq_len(n)]-mean(r))/sqrt(n*var(r)/2)
  c(z,logTwo(z))
}
signedSum <- function(d) {
  v <- d[d!=0]
  r <- rank(abs(v))
  z <- sum(sign(v)*r)/sqrt(sum(r*r))
  c(z,logTwo(z))
}
for(n in c(300,980,1200)) emit(paste0("rankU",n),rankSum(n))
emit("rankUTied",rankSum(800,TRUE))
for(n in c(500,1950,2048)) emit(paste0("rankSigned",n),signedSum(seq_len(n)))
emit("rankSignedTied",signedSum(c(0,0,rep(1:2,1000))))

# Compare log masses over the entire hypergeometric support. In the
# balanced endpoint cases the two contributing tables are equally likely.
tableLog <- function(a,b,c,d) {
  draws <- a+b
  support <- max(0,draws-b-d):min(draws,a+c)
  logs <- dhyper(support,a+c,b+d,draws,log=TRUE)
  left <- logs[support==a]
  include <- logs<=left+1e-10
  limit <- max(logs[include])
  c(sum(include),limit+log(sum(exp(logs[include]-limit))))
}
for(n in c(250,525,600,50000)) {
  ref <- tableLog(0,n,n,0)
  stopifnot(ref[1]==2,abs(log(2)-lchoose(2*n,n)-ref[2])<1e-9)
  emit(paste0("fixed",n),ref)
}
emit("fixedInterior",tableLog(1,599,599,1))
emit("fixedUnequal",tableLog(3,930,589,11))

# At this scale a rounded two-sided probability has only a few hundred
# representable steps from zero. Take logs directly in each distribution.
edgeT <- function(label,t,v) {
  emit(label,c(t,v,log(2)+pt(-abs(t),v,log.p=TRUE)))
}
u <- 1789 + c(0,rep(c(-1000,1000),512))
r <- t.test(u)
edgeT("edgeMean",r$statistic,r$parameter)
r <- t.test(rep(c(-1000,1000),256)+3585, rep(c(-1000,1000),256))
edgeT("edgeTwo",r$statistic,r$parameter)
# 850 per arm, trim 170 observations from both ends. Winsorization
# leaves the data unchanged. Both effective sizes are 510.
edgeT("edgeTrim",4646/sqrt(2*850*1000^2/(510*509)),1018)
x <- rep(c(-1,-1,1,1),256)
e <- rep(c(-1000,1000),512)
y <- 1793*x + e
r <- summary(lm(y~x))
edgeT("edgeSlope",r$coefficients[2,3],r$df[2])
r <- cor.test(x,y)
edgeT("edgeCorrelation",r$statistic,r$parameter)
r <- lm((1200*x+e)~x)
v <- sum((x*resid(r)/(1-hatvalues(r)))^2)/sum(x*x)^2
z <- coef(r)[2]/sqrt(v)
emit("edgeHC3",c(z,0,logTwo(z)))
g <- factor(rep(1:3,each=512))
for(equal in c(TRUE,FALSE)) {
  response <- (if(equal) 1560 else 1802)*(as.numeric(g)-2)+rep(c(-1000,1000),768)
  r <- oneway.test(response~g,var.equal=equal)
  emit(if(equal) "edgeF" else "edgeWelchF",
       c(r$statistic,r$parameter[2],pf(r$statistic,2,r$parameter[2],lower.tail=FALSE,log.p=TRUE)))
}
r <- chisq.test(diag(c(736,736)),correct=FALSE)
emit("edgeTable",c(r$statistic,1,pchisq(r$statistic,1,lower.tail=FALSE,log.p=TRUE)))
h <- rep(1:3,each=493)
r <- kruskal.test(h~factor(h))
emit("edgeK",c(r$statistic,2,pchisq(r$statistic,2,lower.tail=FALSE,log.p=TRUE)))

# Same tail region, this time with 22 degrees of freedom. Use centered
# sums of squares directly. t.test rejects nearly constant observations.
edgeT("edgeSmallMean",334e12*sqrt(23),22)
edgeT("edgeSmallTwo",683e12*sqrt(11/2),22)
edgeT("edgeSmallTrim",837e12*sqrt(12*11/36),22)

# Quantiles away from jumps. The binary neighbours of discrete jumps
# are checked separately against exact sums and decimal series.
p <- c(2^-32,0.001,0.05,0.25,0.5,0.75,0.975,0.999,1-2^-32)
emit("probGrid",p)
emit("qNormal",qnorm(p,mean=-3,sd=2))
emit("qStudent",qt(p,df=2))
emit("qChi",qchisq(p,df=2))
emit("qRatio",qf(p,df1=2,df2=2))
emit("qBinomial",qbinom(p,19,0.25))
emit("qPoisson",qpois(p,2.5))

# Large interior probabilities. Fixed modes and exact half-mass splits
# for equal chances provide additional hand checks independent of R.
emit("qPoissonLarge",qpois(p,1e6))
emit("qBinomialLarge",qbinom(p,1e9,0.5))

# Symmetric, dimensionless values for scale checks. Multiplication by
# 2^m changes location and spread but leaves a variance ratio unchanged.
a <- c(-4:-1,0,0,1:4)
b <- 3 + 2*a
for (method in c("one", "paired", "welch", "student")) {
  t <- switch(method,one=t.test(b-1),paired=t.test(b,a,paired=TRUE),
              welch=t.test(b,a), student=t.test(b,a,var.equal=TRUE))
  emit(paste0("ratio",method),c(if(method=="one")mean(b)-1 else mean(b)-mean(a),
       t$stderr,t$statistic,t$parameter,t$p.value,t$conf.int))
}
# For 20% trimming six central observations remain in each arm. Four
# extreme observations are winsorized before estimating sampling variance.
u <- sapply(list(b,a),function(z) sum((pmin(z[8],pmax(z[3],z))-mean(z))^2)/30)
df <- sum(u)^2/sum(u^2/5)
delta <- mean(b,trim=0.2)-mean(a,trim=0.2)
se <- sqrt(sum(u))
emit("ratioyuen",c(delta,se,delta/se,df,2*pt(-abs(delta/se),df),
     delta+c(-1,1)*qt(.975,df)*se))
v <- c(a,b)
g <- factor(rep(c("A","B"),each=10))
for (common in c(FALSE,TRUE)) {
  f <- oneway.test(v~g,var.equal=common)
  emit(if (common) "ratioanova" else "ratiowelch_anova",c(f$statistic,f$parameter,f$p.value))
}
x <- rep(c(-1,1),4)
y <- 10+2*x+rep(c(-1,-1,1,1),2)
r <- cor.test(x,y)
emit("ratiopair",c(cov(x,y),r$estimate,r$statistic,r$p.value,r$conf.int))
f <- lm(y~x)
emit("ratiomodel",c(coef(f),deviance(f),summary(f)$r.squared,coef(summary(f))[2,2:4],confint(f)[2,]))

# Equal-sized arms with variances 60/9 and 240/9. The contrast is the
# shifted arm mean. Compute the F statistic without subtracting two sums.
for (power in c(18,26,32,40)) {
  delta <- 2^power+3
  f <- delta^2*3/10
  emit(paste0("split",power),c(delta,f,f/(f+18),
      pf(f,1,18,lower.tail=FALSE,log.p=TRUE),
      pf(f,1,225/17,lower.tail=FALSE,log.p=TRUE)))
}

# Eight balanced values. Both columns have zero mean. The noise is
# orthogonal to x and has the same squared norm. asinh(a) = atanh(r).
for (power in c(10,15,20,24,25,26)) {
  a <- 2^power
  score <- asinh(a)
  stat <- a*sqrt(6)
  emit(paste0("near",power),c(tanh(score),stat,
       log(2)+pt(-stat,6,log.p=TRUE),
       tanh(score+c(-1,1)*qnorm(.975)/sqrt(5))))
}

# Invert binary64 tails directly. For p below 2^-53, forming 1-p
# would round to 1. The complementary grid stops at the last interior
# probability and retains the exactly represented median.
small <- 2^(-c(1000,950,700,500,350,200,100,64,54,53,52,40,20,10,3))
extreme <- c(small, 0.5, 1-rev(small[small >= 2^-53]))
emit("invertGrid",extreme)
emit("invertNorm",qnorm(extreme))
emit("invertCauchy",qt(extreme,1))
emit("invertStudent",qt(extreme,2))
emit("invertChi",qchisq(extreme,2))
emit("invertF",qf(extreme,2,2))
emit("invertRatio",qf(extreme,12,2))
emit("invertReverse",qf(extreme,2,12))
emit("invertFinite",qf(extreme,7.5,13.5))
emit("invertShape",qchisq(extreme,5.5))
emit("invertT",qt(extreme,4.5))
# The ordinary density used by the final qt refinement is unavailable
# at these first two outputs, while the log density remains finite.
student.edge <- qt(extreme[1:3],4.5)
stopifnot(identical(dt(student.edge,4.5)==0,c(TRUE,TRUE,FALSE)),
          all(is.finite(dt(student.edge,4.5,log=TRUE))))

# Keep the qf result alongside a lower- or upper-tail beta inverse.
# For the four fixed shapes, verify the exact arithmetic sequence
# causing cancellation in the R 4.6.2 F quantile on tiny lower tails.
for (key in c("F","Ratio","Reverse","Finite")) {
  shape <- switch(key,F=c(2,2),Ratio=c(12,2),Reverse=c(2,12),Finite=c(7.5,13.5))
  a <- shape[1]/2
  b <- shape[2]/2
  orig <- (1/qbeta(extreme,b,a,lower.tail=FALSE)-1)*(b/a)
  stopifnot(identical(qf(extreme,2*a,2*b),orig))
  q <- vapply(extreme, function(p) {
    if (p <= 0.5) {
      u <- qbeta(p,a,b)
      return(u/(1-u)*(b/a))
    }
    v <- qbeta(1-p,b,a)
    (1-v)/v*(b/a)
  }, numeric(1))
  emit(paste0("beta",key), q)
}

# The inverse of I_x(df/2, 1/2) at twice the smaller tail
# determines the magnitude of the Student cutoff. Retain qt above.
u <- qbeta(2*pmin(extreme,1-extreme),4.5/2,0.5)
emit("betaT",sign(extreme-0.5)*sqrt(4.5*(1-u)/u))

# Smallest positive subnormal, two further subnormals and the
# smallest normal value.
tiny.p <- c(2^-1074, 2^-1050, 2^-1023, 2^-1022)
emit("tinyP",tiny.p)
emit("tinyNormal",qnorm(tiny.p))

# Powers of two on both sides of the largest possible squared input.
# All sampled observations are finite, including those with no finite square.
magnitude <- 2^c(100,300,500,511,512,513,550,700,900,1000)
emit("wideMagnitude", magnitude)
for (df in c(0.5,1,2,4.5,16)) {
  emit(paste0("wideTail",2*df),pt(-magnitude,df,log.p=TRUE))
  emit(paste0("wideDensity",2*df),dt(magnitude,df,log=TRUE))
}

# Fractional Student lower tail for the historical review case.
# At df=.5 the argument of the beta integral is smaller than 1e-350.
# At that scale all subsequent factors round to one.
p <- c(1e-100,1e-90)
a <- 0.25
z <- (log(2*p)+log(a)+lbeta(a,0.5))/a
emit("cutoffHalf", -exp((log(0.5)-z)/2))

# Independent inverse-beta path for positive subnormal probabilities.
for (df in c(4.5,16,100,1024)) {
  b <- qbeta(2*tiny.p, df/2,0.5)
  emit(paste0("tinyT",df*2),-sqrt(df*(1-b)/b))
}

# Two orthogonal centred vectors of equal length. Let the ratio of
# their weights be 2^k. Then r/sqrt(1-r^2) = 2^k exactly. Use pt whenever
# t is representable. For k > 1023 bound the log correction in I_z
# by -log(1-z)/2 with z < 2^-2046.
powers <- c(31,255,500,510,511,512,600,900,1020,1022,1023,1024,1074,1574,2097)
emit("rightAnglePowers", powers)
for (df in c(2,3,6)) {
  lp <- vapply(powers, function(k) {
    if (k <= 1023) {
      t <- sqrt(df)*2^k
      if (is.finite(t)) return(log(2)+pt(-t,df,log.p=TRUE))
    }
    -df*k*log(2)-log(df/2)-lbeta(df/2,0.5)
  },numeric(1))
  emit(paste0("rightAngle",df),lp)
}
