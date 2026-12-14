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
  const title=kind==="one"?"Mean minus "+r.null+" "+r.nullUnit:r.contrast.map(reviewText).join(" minus ");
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
