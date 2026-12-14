// SPDX-License-Identifier: Apache-2.0
"use strict";

// All values in text and tables are escaped, including labels imported from data.
// Keep untouched numerical values in the full-precision result underneath.
const estimateNumber=v=>v==="infinite"?"∞":fmt(v);
function rangeText(v){
  if(!v)return "unavailable";
  return (v.every(Number.isFinite)?axisRange(v[0],v[1]):v.map(estimateNumber)).join(" to ");
}
// Keep p-values at round-trip precision, including values adjacent to a decision threshold.
const probabilityText=e=>e.p!=null?String(e.p):e.logP!=null?"log p = "+String(e.logP):e.tail||e.reason||"unavailable";
const metric=(title,value)=>'<p class="measure">'+esc(title)+'</p><div class="big">'+esc(value)+'</div>';
function intervalUnit(unit){
  return unit==="K"?"deltaK":unit==="°C"?"deltaC":unit;
}
function varianceUnit(unit){
  const delta=intervalUnit(unit);
  return delta==="1"?"1":(/[*\/^()]/.test(delta)?"("+delta+")":delta)+"²";
}
function previousQuantityWarning(e,k){
  if((k==="summary"||k==="ols1")&&e.unit==="K"&&e.sum!=null)
    return "Historical sum of absolute temperatures. Do not interpret the sum. Use a general summary for temperature readings.";
  if(k!=="ols1")return "";
  const x=intervalUnit(e.xUnit),y=intervalUnit(e.unit);
  const unit=x===y?"1":x==="1"?y:y+"/"+(/[*\/]/.test(x)?"("+x+")":x);
  if(e.slope.unit!==unit)return "Historical slope label. The response change per predictor change is in "+unit+". Keep the original receipt and check a fresh run before reuse.";
  return "";
}
function earlierReplayWarning(r){
  if(r.reviewSampling&&r.recipe.method!=="profile@1.0.0"){
    return "Review sampling keys. An earlier calculation could count a blank ID as a participant. Inspect the original records and run a fresh check before using this result.";
  }
  if(r.verification?.state!=="within tolerance"||!r.recipe.method.startsWith("distribution@"))return "";
  const rule=r.environment?.tolerances;
  const discrete=["binom","pois"].includes(r.recipe.distribution),op=r.recipe.operation;
  if(op==="quantile"&&discrete&&rule?.countCutoffs!=="exact"){
    return "Review the original transfer. This earlier replay could accept different integer cutoffs. Compare the original reference again in Replay. Replaying this saved run only checks the local answer.";
  }
  if((op==="cdf"||op==="survival"||op==="density"&&discrete)&&rule?.distributionProbabilities!=="log tail"){
    return "Review the original transfer. This earlier replay could accept a change to a tiny probability. Compare the original reference again in Replay. Replaying this saved run only checks the local answer.";
  }
  return "";
}
function retiredMethod(id){
  if(id==="bh@1.0.0")return {replacement:"bh@1.0.1",
    reason:"Retired calculation. An extremely small adjusted probability could lose precision. Review the original family and dependence assumption before recalculating."};
  if(id==="describe@1.0.0"||id==="describe@1.0.1")return {replacement:"describe@1.0.2",
    reason:"Retired calculation. Rounding could change the interquartile range, raw median absolute deviation and which observations cross a fence. Review the source values before interpreting these flags."};
  if(id==="spearman@1.0.0")return {replacement:"spearman@1.0.1",
    reason:"Retired calculation. An imperfect ordering can round to a correlation of 1 or −1. Review the ranks before assuming a perfect relationship."};
  if(id==="kruskal@1.0.0")return {replacement:"kruskal@1.0.1",
    reason:"Retired calculation. Nearly balanced rank sums could hide a difference. Extensive ties could distort H and the p-value. Review a fresh calculation."};
  if(id==="profile@1.0.0")return {replacement:"profile@1.0.1",
    reason:"Retired calculation. Blank identifiers could count as distinct participants and mixed units could be combined. Check the sampling key and run a fresh profile."};
  if(id==="distribution@1.0.4")return {replacement:"distribution@1.0.5",
    reason:"Retired calculation. Very small degrees of freedom could change F and chi-square cutoffs or leave a tail unresolved. A large location and scale could change the sign of a normal cutoff. Check the parameters before a fresh run."};
  if(id==="distribution@1.0.3")return {replacement:"distribution@1.0.5",
    reason:"Retired calculation. Extreme F and chi-square inputs could lose a probability. A large normal location or scale could prevent a finite result. Review the inputs and calculate again."};
  if(id==="distribution@1.0.2")return {replacement:"distribution@1.0.5",
    reason:"Retired calculation. Extreme Student t cutoffs could coincide at different probabilities. Large inputs could lose a tail or density. Check a fresh calculation."};
  if(id==="distribution@1.0.1")return {replacement:"distribution@1.0.5",
    reason:"Retired calculation. Near a jump in the binomial or Poisson distribution, a cutoff can be off by a count. Review a new calculation."};
  if(id==="distribution@1.0.0")return {replacement:"distribution@1.0.5",
    reason:"Retired calculation. A tiny probability may have been displayed as zero or without a reliable log value."};
  const [key,version]=id.split("@");
  if(version==="1.0.0"&&["mann_whitney","signed_rank","fisher"].includes(key)){
    return {replacement:key+"@1.0.1",reason:key==="fisher"?
      "Retired calculation. A two-sided Fisher probability could lose a tail. Review a fresh calculation before interpreting it.":
      "Retired calculation. A small rank-test probability could lose its log value. Review a fresh calculation before interpreting it."};
  }
  const model=key==="linear"||key==="hc3";
  const tests=["pearson","anova","welch_anova"].includes(key);
  const centres=["one","welch","student","yuen","covariance"].includes(key);
  const replacement=key+(key==="pearson"||model?"@1.0.4":tests||key==="one"?"@1.0.3":centres||key==="paired"?"@1.0.2":"@1.0.1");
  if(model&&version==="1.0.3")return {replacement,
    reason:"Retired calculation. Extreme measurement units could change the residual spread, intervals or rank. Check the units and run a fresh analysis."};
  if(key==="pearson"&&version==="1.0.3")return {replacement,
    reason:"Retired calculation. For a nearly perfect association, a log probability could be missing. Review the measurements and calculate again."};
  if(key==="one"&&version==="1.0.2"||key==="paired"&&version==="1.0.1")
    return {replacement,reason:"Retired calculation. Rounding the individual differences could change their mean. Review the measurements and calculate again."};
  if(tests&&version==="1.0.2"||centres&&version==="1.0.1"||key==="paired"&&version==="1.0.0"){
    const risk=key==="pearson"?"A correlation close to one in magnitude can distort the reported test.":
      key==="anova"?"Large differences between groups can distort the F statistic.":
      "Rounding can erase a small mean or covariance when large values cancel.";
    return {replacement,reason:"Retired calculation. "+risk+" Review the measurements and calculate again."};
  }
  if(model&&version==="1.0.2"||tests&&version==="1.0.1")
    return {replacement,reason:"Retired calculation. A very small probability and its logarithm can lose precision. Review a fresh calculation before interpreting the tail."};
  if(model&&version==="1.0.0")return {replacement,
    reason:"Retired solver. Diagnostic positions differed across systems for repeated residuals."};
  if(model&&version==="1.0.1"||version==="1.0.0"&&(tests||["covariance","one","welch","student","yuen","dot"].includes(key))){
    return {replacement,
      reason:"Retired calculation. Rounding can obscure small differences on a large measurement baseline or lose cancelling products."};
  }
  return null;
}
function resultTable(headers,rows,limit=40){
  return table(headers,rows.slice(0,limit))+(rows.length>limit?
    "<p>First "+limit+" of "+rows.length+" entries. Inspect the complete estimates below.</p>":"");
}
function testEvidence(e,stat="Statistic"){
  const log=v=>v==null?null:String(v);
  const logInPlace="p" in e&&e.p==null&&e.logP!=null;
  const data=[
    ["Null",e.null],["Alternative",e.alternative],["Standard error",e.se], [stat,e.statistic],["Log |t|",log(e.logAbsStatistic)],
    ["Degrees of freedom",e.df],["Numerator df",e.df1],["Denominator df",e.df2],
    ["p-value","p" in e?probabilityText(e):null],logInPlace?["Precision",e.tail]:["Log p",log(e.logP)],["Computation",e.calculation],
    ["Independent units",e.independentUnits],["Ties",e.ties],["Zero differences",e.zeros],
    ["Tie correction",e.tieCorrection],["Pooled standardized difference d",e.d],
    ["Paired standardized difference dz",e.dz],["η²",e.etaSquared],["Cramér’s V",e.cramerV]
  ].filter(([,value])=>value!=null&&!Array.isArray(value));
  return data.length?table(["Test quantity","Value"],data.map(([label,value])=>[label,typeof value==="number"?fmt(value):value])):"";
}
function band(e,baseline=0){
  const text='<p>'+esc(e.intervalType||"Interval")+' · '+esc(rangeText(e.interval))+' '+esc(e.unit||"")+'</p>';
  const [a,b]=e.interval||[];
  if(![a,b,e.estimate].every(Number.isFinite))return text;
  const lo=Math.min(a,baseline,e.estimate),hi=Math.max(b,baseline,e.estimate),x=v=>40+scaledPosition(v,lo,hi)*380;
  return '<figure><svg viewBox="0 0 460 78" role="img" aria-label="Point estimate and interval">'+
    '<path d="M'+x(baseline)+' 6V62" stroke="currentColor" stroke-dasharray="4 3"/>'+
    '<path d="M'+x(a)+' 24v24m0 -12H'+x(b)+'m0 -12v24" stroke="var(--accent)" stroke-width="3"/>'+
    '<circle cx="'+x(e.estimate)+'" cy="36" r="7" fill="var(--teal)"/>'+
    '</svg><figcaption>'+esc(e.intervalType)+' · '+esc(rangeText(e.interval))+' '+esc(e.unit)+
    '. The dashed line marks '+baseline+'.</figcaption></figure>';
}
function regressionScale(e){
  const powers=e.workingExponents;
  if(!powers)return "";
  const rows=[["Response",powers.response],...Object.entries(powers.predictors).map(([k,p])=>["Predictor · "+k,p])];
  return '<h3>Scale factors</h3><p>For each column the solver divided the original values by 2 raised to the exponent shown here. Zero leaves the column unchanged. Coefficients and intervals above use your original units.</p>'+
    table(["Column","Exponent"],rows.map(([name,p])=>[name,String(p)]));
}
function coefficientDetail(p,intervalType){
  const head='<h3>'+esc(reviewText(p.term))+' · '+esc(p.unit)+'</h3><p>'+esc(intervalType)+'</p>';
  const single='<p>Estimate · '+esc(p.estimate)+'</p>';
  if(!p.interval)return head+single+'<p>'+esc(p.reason||"Interval unavailable.")+'</p>';
  const [lo,hi]=p.interval;
  const labels=[["Lower limit",lo],["Estimate",p.estimate],["Upper limit",hi],["Standard error",p.se]];
  const values='<dl>'+labels.map(([name,value])=>
    '<div><dt>'+name+'</dt><dd>'+esc(value??"unavailable")+'</dd></div>').join("")+"</dl>";
  if(lo===hi)return head+values+'<p>Both limits have the same stored value. A plot cannot resolve this interval.</p>';
  const px=x=>16+328*scaledPosition(x,lo,hi);
  const crosses=lo<=0&&hi>=0;
  const zero=crosses?'<path d="M'+px(0)+' 3V57" stroke="currentColor" stroke-width="2" stroke-dasharray="4 3"/>':"";
  const direction=crosses?"includes zero. A dashed line marks zero":hi<0?"lies below zero":"lies above zero";
  const chart='<svg viewBox="0 0 360 60" role="img" aria-label="Interval for '+esc(reviewText(p.term))+' in '+esc(p.unit)+'">'+
    '<path d="M16 19V41M16 30H344M344 19V41" stroke="var(--accent)" stroke-width="3"/>'+zero+
    '<circle cx="'+px(p.estimate)+'" cy="30" r="7" fill="var(--teal)" stroke="var(--paper)" stroke-width="2"/></svg>';
  return head+'<figure>'+chart+'<figcaption>This view spans the two limits. The interval '+direction+'.</figcaption></figure>'+values;
}
function attachCoefficientFocus(e){
  const choice=$("#coefficientChoice"),out=$("#coefficientReadout");
  if(!choice||!out)return;
  choice.addEventListener("change",()=>{
    const point=e.coefficients[choice.selectedIndex];
    if(point)out.innerHTML=coefficientDetail(point,e.intervalType);
  });
}
function coefficientName(p,i,short=false){
  const name=reviewText(p.term);
  if(name==="Intercept"||Array.from(name).length<=7)return name;
  return short?"Term "+(i+1):(i+1)+". "+name;
}
function coefficientPlot(unit,items){
  const bound=Math.max(...items.flatMap(([p])=>(p.interval||[p.estimate]).map(Math.abs)))||1;
  const px=x=>279+167*(x/bound);
  const h=items.length*44+40;
  return '<figure class="coefficientPlot"><svg viewBox="0 0 470 '+h+'" role="img" aria-label="Coefficient estimates in '+esc(unit)+'">'+
    '<path d="M279 6V'+(h-30)+'" stroke="currentColor" stroke-dasharray="4 4"/>'+
    items.map(([p,i],j)=>{
      const y=23+44*j;
      const ci=p.interval?'<path d="M'+px(p.interval[0])+' '+y+'H'+px(p.interval[1])+'" stroke="var(--accent)" stroke-width="4"/>':"";
      const text=coefficientName(p,i,true);
      return '<text x="2" y="'+(y+4)+'" fill="currentColor">'+esc(text)+'</text>'+ci+
        '<circle cx="'+px(p.estimate)+'" cy="'+y+'" r="5" fill="var(--teal)"/>';
    }).join("")+'<text x="279" y="'+(h-7)+'" text-anchor="middle" fill="currentColor">0</text></svg>'+
    '<figcaption>'+esc(unit)+' · Scale from '+esc(fmt(-bound))+' to '+esc(fmt(bound))+'</figcaption></figure>';
}
function coefficientView(e){
  const points=e.coefficients;
  // Coefficients expressed in different units cannot share a scale.
  const groups=new Map();
  points.forEach((p,i)=>{
    if(!groups.has(p.unit))groups.set(p.unit,[]);
    groups.get(p.unit).push([p,i]);
  });
  const chart=Array.from(groups,([unit,items])=>coefficientPlot(unit,items)).join("");
  const focus='<details id="coefficientFocus"><summary>Inspect one interval</summary>'+
    select("coefficientChoice","Coefficient to inspect",points.map((p,i)=>[i,(i+1)+". "+reviewText(p.term)+" · "+p.unit]))+
    '<div id="coefficientReadout" role="status" aria-live="polite" aria-atomic="true">'+coefficientDetail(points[0],e.intervalType)+'</div></details>';
  return '<h2>Coefficients</h2><p>'+esc(e.covariance)+' covariance · R² '+fmt(e.r2)+' · adjusted R² '+fmt(e.adjustedR2)+'</p>'+
    chart+'<p class="coefficientKey">'+esc(e.intervalType)+'. Each unit has its own scale. The dashed line marks zero. Short intervals can hide behind the points.</p>'+focus+
    table(["Term","Estimate","Unit","SE","95% interval"],points.map((p,i)=>[
      coefficientName(p,i),fmt(p.estimate),p.unit,fmt(p.se),p.interval?rangeText(p.interval):p.reason]))+
    '<details><summary>Coefficient tests</summary>'+table(["Term",e.covariance==="HC3"?"z":"t","Two-sided p"],points.map((p,i)=>[
      coefficientName(p,i),fmt(p.statistic),probabilityText(p)]))+'</details>'+
    '<p>RMSE '+fmt(e.rmse)+' '+esc(intervalUnit(e.unit))+' · residual SD '+fmt(e.residualSD)+' '+esc(intervalUnit(e.unit))+' · residual df '+esc(e.residualDf)+' · rank '+esc(e.rank)+'</p>'+
    '<p>SSE '+fmt(e.sse)+' '+esc(varianceUnit(e.unit))+'</p>'+
    '<p>Condition number '+estimateNumber(e.rawCondition)+' before scaling, '+fmt(e.scaledCondition)+' after scaling. '+esc(e.influences)+' observations flagged for review.</p>'+
    '<p>Each test compares one coefficient to zero conditional on the other terms. Intervals are marginal. Inspect residuals, leverage and influence below.</p>'+regressionScale(e);
}
function descriptiveView(e,rows,method){
  const groups=Object.entries(e.groups);
  const ordered=Object.hasOwn(groups[0][1],"median");
  const head='<h2>Descriptive statistics</h2><p>Location in '+esc(e.unit)+'. Spread in '+esc(e.spreadUnit||e.unit)+'. Variance in '+esc(e.varianceUnit)+
    ' with '+(e.ddof===0?"population divisor n":"sample divisor n − 1")+'.</p>';
  const metrics=whitespaceNote(groups.map(([g])=>[g]))+table(["Group","n","Sum","Mean","Minimum","Maximum","Variance","SD"],groups.map(([g,t])=>
    [reviewText(g),t.n,t.sum??"withheld",t.mean,t.min,t.max,fmt(t.variance),fmt(t.sd)]))+
    (groups.some(([,g])=>g.n<=e.ddof)?"<p>Variance needs more observations than the chosen divisor adjustment.</p>":"")+
    (groups.some(([,g])=>g.sum==null)?"<p>A sum is withheld for non-additive quantities.</p>":"");
  if(!ordered)return head+metrics;
  const range=groups.flatMap(([,g])=>[g.min,g.max]);
  const lo=Math.min(...range),hi=Math.max(...range);
  const [left,right]=axisRange(lo,hi);
  const x=(value,origin=0)=>{
    // Place the quartile before adding the baseline. Its absolute value
    // may be unrepresentable even though its offset is known.
    const pos=Number.isFinite(lo-origin)&&Number.isFinite(hi-origin)?
      scaledPosition(value,lo-origin,hi-origin):scaledPosition(value+origin,lo,hi);
    return 20+420*pos;
  };
  const shifted=groups.filter(([,g])=>g.relative);
  const relative=shifted.length?
    '<h3>Positions from the working origin</h3><p>Absolute locations can round together. Add the working origin to each offset in this table to recover its location. The box plot uses the offsets.</p>'+
    table(["Group","Working origin","Q1 offset","Median offset","Q3 offset","Lower fence offset","Upper fence offset"],
      shifted.map(([name,g])=>[reviewText(name),g.relative.origin,g.relative.q1,g.relative.median,g.relative.q3,g.relative.lowerFence,g.relative.upperFence])):"";
  const plots=groups.map(([group,g])=>{
    const points=rows.filter(p=>p.group===group);
    const q=g.relative||g,first=x(q.q1,q.origin),last=x(q.q3,q.origin);
    return '<figure><h3>'+esc(reviewText(group))+'</h3><svg role="img" viewBox="0 0 460 84" aria-label="Box and observed dots">'+
      '<path d="M'+x(g.min)+' 29H'+x(g.max)+'" stroke="currentColor"/>'+
      '<rect x="'+first+'" y="12" width="'+(last-first)+'" height="34" stroke="var(--teal)" fill="var(--tint)"/>'+
      '<path d="M'+x(q.median,q.origin)+' 9V49" stroke="var(--teal)" stroke-width="3"/>'+
      points.map(p=>'<circle cx="'+x(p.value)+'" cy="67" r="'+(p.outside?6:4)+'" fill="'+(p.outside?"var(--accent)":"var(--teal)")+'"/>').join("")+
      '</svg><figcaption>Horizontal · '+esc(left)+' to '+esc(right)+' '+esc(e.unit)+
      '<br>Box from Q1 to Q3, median bar and full range. Dots show '+points.length+' of '+g.n+' values in this group from the first diagnostic page. Repeats overlap. Larger orange dots fall beyond the 1.5 IQR fences.</figcaption></figure>';
  }).join("");
  const convention=method==="describe@1.0.2"?
    '<p>Quartiles use linear interpolation. Spread and outlier flags use the unrounded values. A point exactly on a fence stays inside.</p>':"";
  return head+metrics+convention+plots+relative+
    table(["Group","Q1","Median","Q3","IQR","Raw MAD","Lower fence","Upper fence","Outside"],groups.map(([g,t])=>
      [reviewText(g),t.q1,t.median,t.q3,fmt(t.iqr),fmt(t.mad),t.lowerFence,t.upperFence,t.outside]))+
    '<p>No value was removed for crossing a fence.</p>'+
    resultTable(["Group","Probability","Linear quantile",...(shifted.length?["Offset from origin"]:[])],
      groups.flatMap(([g,t])=>t.quantiles.map((v,i)=>[reviewText(g),t.probabilities[i],v,...(shifted.length?[t.relative?.quantiles[i]??"—"]:[])])));
}
function distributionSteps(e){
  const entries=Object.entries(e.empirical||{});
  if(!entries.length)return "";
  const data=entries.flatMap(([,s])=>s.points.map(row=>row[0]));
  const min=Math.min(...data),max=Math.max(...data);
  const x=v=>40+296*scaledPosition(v,min,max),y=f=>132-110*f;
  const label=v=>e.order?e.order[v-1]:String(v);
  const [left,right]=axisRange(min,max);
  const description=e.order?"Level in the declared order":"Value"+(e.locationUnit?" ("+e.locationUnit+")":"");
  return '<h3>Empirical distributions</h3><p>Vertical axis · fraction at or below each value. Horizontal axis · '+esc(description)+'. All groups share the same scale.</p>'+
    (e.order?details("Declared order, from lowest to highest",e.order):"")+
    '<div class="fields">'+entries.map(([g,s])=>{
      const path=s.shortened?s.points.map(([a,n])=>'<circle r="2.6" cx="'+x(a)+'" cy="'+y(n/s.n)+'" fill="var(--teal)"/>').join(""):
        '<path d="M40 132'+s.points.map(([a,n])=>' H'+x(a)+' V'+y(n/s.n)).join("")+' H336" stroke="var(--teal)" stroke-width="2.7" fill="none"/>';
      const caption=g+" · n = "+s.n+" · "+s.distinct+" distinct values";
      return '<figure><h4>'+esc(g)+'</h4>'+
        '<svg role="img" aria-label="'+esc("Empirical distribution · "+caption)+'" viewBox="0 0 360 146">'+
        '<path d="M40 22V132H336M40 77H336" stroke="currentColor" stroke-opacity=".35" fill="none"/>'+path+
        '<g fill="currentColor" font-size="13"><text x="15" y="27">1</text><text x="9" y="81">.5</text><text x="15" y="135">0</text>'+
        '</g></svg><figcaption>Horizontal · '+esc(left)+' to '+esc(right)+'<br>'+esc(caption)+(s.shortened?". Showing 128 positions. All rows are available in diagnostics.":"")+
        (e.order?" Horizontal positions are level numbers.":"")+'</figcaption>'+
        '<details><summary>Distribution table</summary>'+table([description,"Cumulative count","Fraction"],s.points.map(([v,n])=>[label(v),n,fmt(n/s.n)]))+'</details></figure>';
    }).join("")+'</div>';
}
function comparisonView(e,k,r){
  const rank=k==="signed_rank"||k==="mann_whitney",trim=k==="yuen";
  const groups=Object.entries(e.groups);
  const title=e.direction||(k==="kruskal"?"Kruskal–Wallis":"One-way ANOVA");
  let text='<h2>'+esc(title)+'</h2>';
  if(e.direction){
    const name={one:"Mean difference from "+String(e.reference)+" "+(r.nullUnit||e.locationUnit||e.unit),paired:"Mean paired difference",
      signed_rank:"Signed rank-biserial correlation",mann_whitney:"Estimated probability · "+r.contrast?.join(" versus "),yuen:"Difference of 20% trimmed means"}[k]||"Difference of means";
    text+=metric(name,fmt(e.estimate)+(rank?"":" "+e.unit));
    if(e.interval)text+=band(e);
    if(e.d!=null||e.dz!=null)text+='<p>The interval describes the mean difference in the original units. The standardized difference below is a point estimate in units of the '+(e.d!=null?"pooled standard deviation":"standard deviation of the paired differences")+'.</p>';
    if(trim)text+=table(["Group","Trimmed mean","Effective n"],r.contrast.map((label,i)=>[label,fmt(e.trimmedMeans[i]),e.effectiveSizes[i]]));
    if(rank)text+="<p>"+esc(e.reason)+" No continuity correction.</p>";
  }
  if(k==="mann_whitney"||k==="kruskal")text+="<p>These tests compare distributions. A shift in the median requires additional assumptions about shape.</p>";
  if(k==="kruskal")text+=table(["Group","n"],groups);
  else if(rank&&e.empirical)text+=table(["Group","n"],groups.map(([g,v])=>[g,v.n]));
  else text+=table(["Group","n","Mean · "+(e.locationUnit||e.unit),"Variance · "+varianceUnit(e.locationUnit||e.unit),...(e.df1?["95% interval"]:[])],
    groups.map(([g,t])=>[g,t.n,t.mean,fmt(t.variance),...(e.df1?[rangeText(t.interval)]:[])]));
  if(groups.some(([,t])=>t.min!=null&&t.max!=null)){
    text+=table(["Group","Minimum","Maximum","Skewness"],groups.map(([name,t])=>[
      name,t.min,t.max,t.skewness!=null?fmt(t.skewness):t.n<3?"Needs three observations":"No variation"]));
  }
  const shifted=groups.filter(([,t])=>t.meanFromOrigin!=null);
  if(shifted.length)text+='<p>Read these offsets when rounding at a large baseline hides a difference.</p>'+
    table(["Group","Working origin","Mean from origin",...(e.df1?["Interval from origin"]:[])],
      shifted.map(([g,t])=>[g,e.workingOrigin??e.workingOrigins?.[g],t.meanFromOrigin,...(e.df1?[rangeText(t.intervalFromOrigin)]:[])]));
  if(e.rounding)text+="<p>Paired differences rounded to "+esc(e.precision)+" decimal places using "+esc(e.rounding)+". Zero differences are excluded from the ranks.</p>";
  text+=distributionSteps(e);
  if(e.df1)text+="<p>"+esc(e.intervalType)+" in "+esc(e.unit)+". The omnibus test does not identify which pairs differ.</p>";
  if(e.interval&&e.interval[0]<=0&&e.interval[1]>=0)text+="<p>The interval includes zero. This does not establish equal effects.</p>";
  return text+testEvidence(e,k==="kruskal"?"H":k==="signed_rank"?"Minimum rank sum":k==="mann_whitney"?"U":e.df1?"F":"t");
}

function categoricalView(e,k){
  if(k==="wilson")return '<h2>Proportion</h2>'+metric(e.events+" events among "+e.denominator+" eligible units",fmt(e.estimate))+band(e);
  if(k==="frequency")return '<h2>Frequencies</h2><p>Eligible · '+e.eligible+' · Unknown · '+e.unknown+'</p>'+
    '<p>Fractions with an empty denominator are unavailable. Each total fraction uses the eligible count.</p>'+
    resultTable(["Group","Value","Count","Row n","Column n","Row fraction","Column fraction","Total fraction"],
      e.cells.map(c=>[c.group,c.level,c.n,e.rowMargins[c.group],e.columnMargins[c.level],
        ...[c.row,c.column,c.total].map(f=>f==null?"No denominator":fmt(f))]));
  const fisher=k==="fisher";
  let text=fisher?'<h2>'+esc(e.direction)+'</h2>'+metric("Conditional odds ratio for "+e.event,estimateNumber(e.estimate))+band(e,1)+
    "<p>Both margins fixed. The two-sided p-value uses probability ordering. "+(e.boundary?"A zero cell places the estimate at a boundary.":"")+"</p>":
    '<h2>Pearson chi-square</h2><p>Independence test without continuity correction.</p>';
  function cells(title,data,decimals){
    return "<h3>"+esc(title)+"</h3>"+table(["Group",...e.columns],e.rows.map((g,i)=>[g,...(decimals?data[i].map(fmt):data[i])]));
  }
  return text+cells("Observed counts",e.table,false)+
    (fisher?"":cells("Expected under independence",e.expected,true)+cells("Pearson residuals",e.pearsonResiduals,true)+cells("Standardized residuals",e.standardized,true))+
    testEvidence(e,"χ²");
}
function pairPlot(e,k,rows,position){
  const pair=e.pairs[position];
  if(!pair||!rows.length)return "";
  const rank=k==="spearman";
  const axis=key=>[key,rank?"average rank":e.axisUnits?.[key]].filter(Boolean).join(" · ");
  const i=e.variables?.indexOf(pair.left),j=e.variables?.indexOf(pair.right);
  const points=rows.map(p=>({record:p.record,x:p.coordinates?.[i]??p.x,y:p.coordinates?.[j]??p.y}));
  const horizontal=axis(pair.left), vertical=axis(pair.right);
  return diagnosticChart(points,"x","y",rank?"Paired average ranks":"Paired values",{horizontal,vertical})+
    '<p>This page shows '+points.length+' of '+pair.n+' complete pairs. Coincident values overlap. Use diagnostic positions to inspect other rows.</p>'+
    '<details><summary>Coordinates in this plot</summary>'+
    table(["Record",horizontal,vertical],points.map(p=>[p.record,p.x,p.y]))+'</details>';
}
function attachAssociation(run){
  const picker=$("#pairChoice");
  if(!picker)return;
  const e=run.result.estimates,k=run.recipe.method.split("@")[0];
  picker.onchange=()=>{
    const i=Number(picker.value);
    $("#pairPlot").innerHTML=pairPlot(e,k,run.result.diagnostics,i);
    const current=$("#pairPage");
    if(current)current.innerHTML=pairPlot(e,k,current.points,i);
  };
}
function associationView(e,k,rows){
  const title={covariance:"Sample covariance",spearman:"Spearman rank correlation",pearson:"Pearson correlation"}[k];
  const pair=e.pairs[0];
  const order=k==="spearman"&&pair.differentRanks!=null;
  const plot=(e.pairs.length>1&&rows.length?select("pairChoice","Horizontal and vertical variables",e.pairs.map((p,i)=>[i,p.left+" and "+p.right])):"")+
    '<div id="pairPlot" aria-live="polite">'+pairPlot(e,k,rows,0)+'</div>';
  return '<h2>'+esc(title)+'</h2><p>'+esc(e.mask)+'.</p>'+
    resultTable(["First","Second","n","Estimate","Unit",...(k==="spearman"?["Tied observations beyond the first"]:[]),...(order?["Second ranking","Ranks that differ"]:[])],e.pairs.map(p=>[
      p.left,p.right,p.n,p.roundedToBoundary?"Rounded to "+String(p.estimate)+" · imperfect association":fmt(p.estimate),p.unit,...(k==="spearman"?[p.ties.join(", ")]:[]),
      ...(order?[p.orderComparison==="same"?"as observed":p.orderComparison,p.differentRanks]:[])]),120)+
    (order?"<p>For a negative coefficient, reverse the second ranking before counting differences. A single changed value can move several ranks. The orders match exactly when this count is zero.</p>":"")+
    (pair.interval?band(pair)+testEvidence(pair)+
      (pair.reason?"<p>"+esc(pair.reason)+"</p>":"")+
      (pair.roundedToBoundary&&pair.interval[0]===pair.interval[1]?"<p>Both endpoints round to the same number. The measurements still depart from a straight line.</p>":""):'<p>'+esc(pair.reason||"Estimate only. No population inference was requested.")+'</p>')+plot;
}
function profileView(e,recipe){
  const unitCount=e.distinctUnits!=null;
  let page='<h2>Missing values and units</h2><p>'+e.records+' records. '+
    (unitCount?e.distinctUnits+' distinct units · '+e.duplicates+' repeated · '+e.unknownUnitKeys+' unidentified.':
     "Choose a unit key to count distinct units.")+'</p>';
  if(unitCount&&recipe.method==="profile@1.0.1")page+='<p>Missing and blank keys count as unidentified. Empty or whitespace-only text remains present unless declared missing on import.</p>';
  if(e.complete!=null)page+='<p>'+e.complete+' records complete across the chosen columns. Missing rows remain in this profile.</p>';
  page+=table(["Column ID","Present","Missing"],recipe.columns.map(i=>[i,e.records-(e.missing[i]??0),e.missing[i]??0]));
  if(e.byGroup){
    const names=["Group","Records","Complete",...(unitCount?["Distinct units","Repeated","Unknown key"]:[]),
      ...recipe.columns.map(i=>i+" missing")];
    const row=(g,s)=>[g,s.records,s.complete,...(unitCount?[s.distinctUnits,s.duplicates,s.unknownUnitKeys]:[]),
      ...recipe.columns.map(i=>s.missing[i])];
    page+='<h3>Missing values by group</h3>'+resultTable(names,Object.entries(e.byGroup).map(([g,s])=>row(g,s)));
    if(e.unknownGroup)page+='<h4>No group label</h4>'+table(names,[row("Missing",e.unknownGroup)]);
    if(unitCount)page+='<p>A unit in two groups counts once in each group and once in the study total.</p>';
  }
  const omitted=p=>p.columns||recipe.columns.filter((_,i)=>p.mask[i]==="1");
  return page+'<h3>Missing patterns</h3>'+resultTable(["Missing together","Records"],e.patterns.map(p=>[omitted(p).join(", ")||"Complete",p.n]))+
    (e.overflow?'<p>'+e.overflow+' records fell beyond the pattern limit. Column totals still include them.</p>':"");
}
function estimateView(e,recipe,rows){
  const k=recipe.method.split("@")[0];
  if(k==="summary")return '<h2>Exact summary</h2><p>'+e.n+' used · '+e.missing+' missing</p>'+
    table(["Quantity","Exact value",e.unit],[["Minimum",e.min,fmt(e.min)],["Maximum",e.max,fmt(e.max)],["Sum",e.sum,fmt(e.sum)],["Mean",e.mean,fmt(e.mean)]]);
  if(k==="profile")return profileView(e,recipe);
  if(["frequency","wilson","chi_square","fisher"].includes(k))return categoricalView(e,k);
  if(k==="moments"||k==="describe")return descriptiveView(e,rows,recipe.method);
  if(k==="linear"||k==="hc3")return coefficientView(e);
  if(k==="pearson"||k==="covariance"||k==="spearman")return associationView(e,k,rows);
  if(k==="holm"||k==="bh")return '<h2>'+esc(reviewText(e.family))+'</h2><p>'+e.size+' hypotheses · control of '+esc(e.criterion)+
    '. Use adjusted probabilities for decisions within this family. '+(e.marginal?
      'Each supplied interval describes a single effect. These are marginal intervals without simultaneous coverage.':
      'No marginal intervals supplied.')+'</p>'+
    (e.logAdjusted?'<p>For very small adjustments, read the natural log of the adjusted p. The probability is positive. Rounding it first could hide the difference between tests.</p>':"")+
    whitespaceNote(e.ids.map(id=>[id]))+resultTable(["Hypothesis","Original p","Adjusted p",...(e.logAdjusted?["Natural log of adjusted p"]:[]),...(e.marginal?["Supplied marginal 95% interval · "+e.marginal.unit]:[])],
      e.ids.map((id,i)=>[reviewText(id),String(e.raw[i]),e.adjusted[i]==null?"See log":String(e.adjusted[i]),
        ...(e.logAdjusted?[e.logAdjusted[i]==null?"—":String(e.logAdjusted[i])]:[]),...(e.marginal?[rangeText(e.marginal.bounds[i])]:[])]),1000);
  if(k==="distribution")return '<h2>'+esc(families[e.distribution][0])+'</h2><p>'+esc(e.operation)+' · '+esc(e.unit)+
    ' · Showing '+rows.length+' of '+e.n+' evaluated inputs. Use the diagnostic pages to review each value.</p>'+
    "<p>Log values use the natural logarithm. A boundary zero is exact. Below the normal binary64 range, read the log value.</p>"+
    table(["Record","Input","Output","Log value"],rows.map(t=>[t.record,String(t.input),t.boundary?"0 (boundary)":t.reason||String(t.value),t.logValue==null?"—":String(t.logValue)]));
  if(k==="dot"||k==="norm")return '<h2>'+(k==="dot"?"Dot product":"Euclidean norm")+'</h2>'+metric(e.alignment||"Vector length",fmt(e.value)+" "+e.unit);
  if(e.groups)return comparisonView(e,k,recipe);
  return '<h2>Estimates</h2><pre>'+pretty(e)+'</pre>';
}
