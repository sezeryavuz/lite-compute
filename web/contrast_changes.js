// SPDX-License-Identifier: Apache-2.0
"use strict";

// The reason for withholding a rank test belongs to the same run as
// the effect. Never substitute the other run's calculation or p-value.
const contrastMethods=["one@1.0.3","paired@1.0.2","yuen@1.0.2","mann_whitney@1.0.1","signed_rank@1.0.1"];
const hasContrastStudy=id=>contrastMethods.some(m=>m.split("@")[0]===id.split("@")[0]);
const testProbability=e=>e.p===null?
  e.tail==="Below normal binary64 range"&&Number.isFinite(e.logP)&&e.logP<0:
  Number.isFinite(e.p)&&e.p>0&&e.p<=1;
const reportContrast=(title,both,fields)=>countPair(title,fields.map(([label,key])=>
  [label,...both.map(e=>typeof key==="function"?key(e):e[key])]));

function contrastStudy(diff){
  if(!comparableSummaries(diff,contrastMethods))return "";
  const r=diff.recipes[0],kind=r.method.split("@")[0],both=[diff.before,diff.after];
  const paired=["paired","signed_rank"].includes(kind);
  const rank=["mann_whitney","signed_rank"].includes(kind);
  const labels=r.contrast;
  if(kind!=="one"&&(!Array.isArray(labels)||labels.length!==2||labels[0]===labels[1]))return "";
  const groups=paired||kind==="one"?["difference"]:labels;
  for(const [i,e] of both.entries()){
    const {total,selected,used}=diff.counts[i];
    if(![total,selected,used].every(naturalCount)||used>selected||selected>total||
       e.unit!==both[0].unit||e.locationUnit!==both[0].locationUnit||!Number.isFinite(e.estimate)||
       e.alternative!=="two-sided"||!Number.isFinite(e.statistic)||!e.groups||
       Object.keys(e.groups).length!==groups.length||e.direction!==both[0].direction)return "";
    let n=0;
    for(const name of groups){
      const g=e.groups[name];
      if(!Object.hasOwn(e.groups,name)||!g||!naturalCount(g.n)||g.n<2)return "";
      n+=g.n;
    }
    if(paired?2*n!==used||n!==e.independentUnits:n!==used)return "";
  }
  if(rank)return rankChange(both,r,paired);
  return meanChange(both,r,kind);
}

function rankChange(both,r,paired){
  const [a,b]=r.contrast;
  for(const e of both){
    if(e.interval!==null||e.unit!=="1"||!naturalCount(e.ties)||e.continuityCorrection!==false)return "";
    let rule;
    if(paired){
      const n=e.independentUnits-e.zeros,total=n*(n+1)/2;
      if(e.convention!=="Wilcox"||!r.symmetry||e.rounding!=="half-even"||e.precision!==r.precision||
         !naturalCount(e.zeros)||n<2||e.ties>n-2||e.null!==0||e.direction!==a+" minus "+b||
         ![e.positiveRank,e.negativeRank].every(x=>naturalCount(2*x)&&Number.isFinite(x))||
         e.positiveRank+e.negativeRank!==total||Math.min(e.positiveRank,e.negativeRank)!==e.statistic||
         (e.positiveRank-e.negativeRank)/total!==e.estimate)return "";
      rule=n<=20&&!e.ties&&!e.zeros?"exact":n>=20?"asymptotic":null;
    }else{
      const x=e.groups[a].n,y=e.groups[b].n;
      if(e.ties>x+y-2||e.null!==0.5||e.statistic>x*y||!naturalCount(e.statistic*2)||
         e.estimate!==e.statistic/(x*y))return "";
      rule=x+y<=24&&!e.ties?"exact":Math.min(x,y)>=20?"asymptotic":null;
    }
    if(e.calculation!==rule||(rule?!testProbability(e):e.p!==null||"logP" in e||!e.reason))return "";
  }
  const fields=paired?[
    ["Complete pairs","independentUnits"],["Zero differences","zeros"],["Ranked pairs",e=>e.independentUnits-e.zeros],
    ["Tied magnitudes","ties"],["Positive rank sum","positiveRank"],["Negative rank sum","negativeRank"],
    ["Smaller rank sum","statistic"],["Rank-biserial correlation","estimate"]
  ]:[
    ["First group n",e=>e.groups[a].n],["Second group n",e=>e.groups[b].n],
    ["Tied observations","ties"],["Mann–Whitney U","statistic"],["Estimated probability","estimate"]
  ];
  fields.push(["Calculation",e=>e.calculation||"Withheld"],["Two-sided p",e=>e.calculation?probabilityText(e):"Withheld"]);
  const order=r.contrast.map(x=>esc(reviewText(x)));
  const notes=paired?
    "Subtract "+order[1]+" from "+order[0]+". Round differences to "+esc(r.precision)+" decimal places with half-even rounding. Zero differences leave the ranking.":
    "First group · "+order[0]+". Second group · "+order[1]+". The probability gives half credit for a tie and full credit when the first exceeds the second.";
  let html='<h3>'+(paired?"Signed differences":"Probability of superiority")+'</h3>'+whitespaceNote([r.contrast])+
    '<p>'+notes+'</p>'+reportContrast("Rank calculations",both,fields);
  if(both.some(e=>!e.calculation))
    html+='<p class="notice">A withheld test requires a reviewed permutation procedure. '+
      (paired?"The exact calculation needs at most 20 nonzero pairs, without ties or zeros. The approximation needs at least 20 nonzero pairs.":
        "The exact calculation needs at most 24 observations and no ties. The approximation needs at least 20 per group.")+'</p>';
  return html+'<p>Ties count repetitions beyond the first. The effects are point estimates. Neither test establishes a difference in medians without additional shape assumptions.</p>';
}

function meanChange(both,r,kind){
  const trimmed=kind==="yuen",paired=kind==="paired";
  for(const e of both){
    if(e.confidence!==0.95||e.null!==0||!testProbability(e)||![e.se,e.df].every(x=>Number.isFinite(x)&&x>0)||
       !validCountInterval(e,Number.isFinite)||e.interval[0]>e.interval[1]||!e.unit)return "";
    if(kind==="one"?e.reference!==r.null:e.direction!==r.contrast.join(" minus "))return "";
    if(trimmed){
      if(e.trim!==0.2||!Array.isArray(e.trimmedMeans)||e.trimmedMeans.length!==2||!e.trimmedMeans.every(Number.isFinite)||
         !Array.isArray(e.effectiveSizes)||e.effectiveSizes.length!==2)return "";
      for(const [j,label] of r.contrast.entries()){
        const n=e.groups[label].n;
        if(n<10||e.effectiveSizes[j]!==n-2*Math.floor(n/5))return "";
      }
    }else if(e.df!==e.groups.difference.n-1||paired&&!Number.isFinite(e.dz))return "";
  }
  const unit=" · "+both[0].unit;
  const fields=[[(trimmed?"Trimmed mean difference":"Mean difference")+unit,"estimate"],
    ["95% interval"+unit,countInterval],["Standard error"+unit,"se"],["t statistic","statistic"],
    ["Degrees of freedom","df"],["Two-sided p",probabilityText]];
  if(!trimmed)fields.unshift([paired?"Complete pairs":"Measurements",e=>e.groups.difference.n]);
  if(paired)fields.push(["Paired standardized difference dz","dz"]);
  const title=kind==="one"?"Mean minus "+r.null+" "+r.nullUnit:r.contrast.map(operandText).join(" minus ");
  let html='<h3>'+esc(title)+'</h3>'+reportContrast("Mean differences",both,fields);
  if(paired)html+='<p>Each interval describes the mean paired difference. The standardized difference dz is a point estimate.</p>';
  if(trimmed){
    const rows=r.contrast.map((key,i)=>[reviewText(key),...both.map(e=>e.groups[key].n),
      ...both.map(e=>e.effectiveSizes[i]),...both.map(e=>e.trimmedMeans[i])]);
    html+='<p>Trim 20% from each end of each group, rounding the count down. The intervals concern trimmed means. Effective n counts the observations between the cuts.</p>'+
      responsiveTable("Trimmed means in "+both[0].locationUnit,["Group",...countHeaders("n"),
        ...countHeaders("effective n"),...countHeaders("trimmed mean")],rows);
  }
  return html+'<p>These intervals describe the two runs separately. Neither estimates the effect of editing the data.</p>';
}

// Compare a one-way analysis after an edit, or two variance choices
// on the same version. Do not align means across renamed groups.
function omnibusComparison(diff,variance=false){
  const names=["anova@1.0.3","welch_anova@1.0.3","kruskal@1.0.1"];
  const both=[diff.before,diff.after],groups=both.map(e=>new Map(Object.entries(e.groups||{})));
  const rank=diff.methods[0]===names[2];
  if(variance){
    if(rank||!names.slice(0,2).every(name=>diff.methods.includes(name))||
       canonicalJSON(both[0].groups)!==canonicalJSON(both[1].groups)||
       both[0].workingOrigin!==both[1].workingOrigin)return "";
  }else if(!comparableSummaries(diff,names))return "";
  for(const [i,e] of both.entries()){
    const {used,total,selected}=diff.counts[i],k=groups[i].size;
    if(![used,total,selected].every(naturalCount)||selected>total||used>selected||k>20||k<(rank?3:2)||
       e.unit!==both[0].unit||e.locationUnit!==both[0].locationUnit||!testProbability(e)||
       !Number.isFinite(e.statistic)||e.statistic<0)return "";
    let count=0;
    for(const g of groups[i].values()){
      const n=rank?g:g?.n;
      if(!naturalCount(n)||n<(rank?5:2))return "";
      count+=n;
      if(rank)continue;
      if(!Number.isFinite(g.mean)||!Number.isFinite(g.variance)||g.variance<=0||
         !validCountInterval(g,Number.isFinite)||g.interval[0]>g.interval[1])return "";
      if(e.workingOrigin==null&&(g.meanFromOrigin!=null||g.intervalFromOrigin!=null))return "";
      if(e.workingOrigin!=null&&(!Number.isFinite(e.workingOrigin)||!Number.isFinite(g.meanFromOrigin)||
         !validCountInterval({interval:g.intervalFromOrigin},Number.isFinite)||g.intervalFromOrigin[0]>g.intervalFromOrigin[1]))return "";
    }
    if(count!==used)return "";
    if(rank){
      if(e.unit!=="1"||e.df!==k-1||!Number.isFinite(e.tieCorrection)||e.tieCorrection<=0||e.tieCorrection>1||
         e.null!=="same distributions"||e.alternative!=="distributions differ")return "";
    }else{
      const pooled=diff.methods[i]===names[0];
      if(!e.unit||Boolean(diff.recipes[i].commonVariance)!==pooled||e.intervalType!=="Marginal group mean t intervals, 95%"||
         e.null!=="equal means"||e.df1!==k-1||!Number.isFinite(e.df2)||e.df2<=0||
         (pooled?e.df2!==used-k||!Number.isFinite(e.etaSquared)||e.etaSquared<0||e.etaSquared>1:"etaSquared" in e))return "";
    }
  }
  const keys=[...new Set(groups.flatMap(m=>[...m.keys()]))],labels=whitespaceNote([keys]);
  const sizes=keys.map(key=>[reviewText(key),...groups.map(m=>m.has(key)?(rank?m.get(key):m.get(key).n):"Absent")]);
  const population=countPair("Group membership",sizes);
  if(groups.some(m=>m.size!==keys.length))return '<p class="notice">The set of groups changed. Check which observations and labels belong to each test before comparing results.</p>'+labels+population;
  if(rank)return '<h3>Kruskal–Wallis</h3>'+labels+population+
    reportContrast("Kruskal–Wallis tests",both,[["H","statistic"],["Tie correction","tieCorrection"],
      ["Degrees of freedom","df"],["p-value",probabilityText]])+
    '<p>Each test compares distributions. Neither identifies a particular pair or establishes a change in medians.</p>';
  const pooled=diff.methods.map(m=>m===names[0]);
  const tests=diff.methods.map((_,i)=>changeLabels[i]+" · "+(pooled[i]?"Classical":"Welch"));
  const stats=[["F","statistic"],["Numerator df","df1"],["Denominator df","df2"]].map(([k,v])=>countField(both,k,v));
  stats.push(["p-value",...both.map(probabilityText)]);
  if(pooled.some(Boolean))stats.push(["η²",...both.map(e=>e.etaSquared??"Classical only")]);
  const shifted=both.some(e=>e.workingOrigin!=null);
  const profiles=keys.map(key=>{
    const members=groups.map(m=>m.get(key));
    const offset=(i,x)=>both[i].workingOrigin+(x<0?" − ":" + ")+Math.abs(x);
    return [reviewText(key),...members.map(g=>g.n),
      ...members.map((g,i)=>both[i].workingOrigin==null?g.mean:offset(i,g.meanFromOrigin)),
      ...members.map((g,i)=>both[i].workingOrigin==null?countInterval(g):g.intervalFromOrigin.map(x=>offset(i,x)).join(" to "))];
  });
  return '<h3>'+(variance?"Uncertainty on the same observations":"One-way analysis of variance")+'</h3>'+
    (variance?'<p>The group measurements are the same. A classical test assumes a common variance. Welch allows unequal variances. Choose from the design and prior evidence.</p>':"")+
    responsiveTable("One-way tests",["Quantity",...tests],stats)+
    '<p>Each test asks about the full set of means. These intervals cover individual group means. They cannot identify which pairs differ.</p>'+
    (shifted?'<p>Read each sum or difference as a working origin and an offset. The absolute positions can round together.</p>':"")+
    labels+responsiveTable("Group means in "+both[0].unit,["Group",...countHeaders("n"),...countHeaders("mean"),
      ...countHeaders("95% interval")],profiles);
}
