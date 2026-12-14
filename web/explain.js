// SPDX-License-Identifier: Apache-2.0
"use strict";

const reasons={
  sourceIdentity:"Source identifiers or record editions changed.",
  raw:"The original files differ.",parser:"The reader changed.",schema:"Column identities or representations changed.",
  units:"Measurement units changed.",categories:"Category order or reference levels changed.",
  nulls:"Missing-value conventions changed.",sourceValues:"Source values or their order changed.",
  transform:"Preparation steps, their inputs or their outputs changed.",typed:"Prepared values or row order changed.",
  mapping:"Different variables were assigned to calculation roles.",predicate:"The selection rule changed.",
  missing:"The missing-value policy changed.",selected:"Different source positions were selected.",
  used:"Different positions contributed to the result.",counts:"The population counts changed.",
  exclusions:"Exclusions or their reasons changed.",design:"The study design changed.",contrast:"The comparison or null changed.",
  formula:"The predictor specification changed.",method:"The method or its implementation changed.",
  uncertainty:"The uncertainty or testing convention changed.",recipe:"The recorded recipe changed.",
  environment:"The numerical environment changed.",core:"The primary result changed.",estimates:"The estimates changed.",
  summary:"The shareable result changed.",diagnostics:"The diagnostic records changed.",warnings:"The warnings changed."
};
const fixed=value=>value?.display?value.display.replace(/\.?0+$/,"")||"0":fmt(value?.value);
// Keep a nonzero term visible when its six-decimal display is zero.
const visibleTerm=x=>fixed(x)==="0"&&x.value!=="0/1"?x.value:fixed(x);
const written=x=>x==null?"missing":String(reviewText(x));
const editValue=(row,side)=>written(row[side])+(row[side+"Clipped"]?"… (prefix)":"");
function measureName(diff,id){
  const [old,current]=diff.schemas.map(s=>s.columns.find(c=>c.id===id));
  if(!old||!current||old.name!==current.name||old.unit!==current.unit)return id;
  return old.name+(old.unit?" ("+old.unit+")":"");
}
function lineDifference(before,after,usedChanged){
  let collision=false;
  function term(label,x,y){
    let a=fixed(x),b=fixed(y);
    if(x.value===y.value)return label+" stayed at "+visibleTerm(x)+" "+y.unit+".";
    if(a===b){
      collision=true;
      a=x.value;
      b=y.value;
    }else{
      a=visibleTerm(x);
      b=visibleTerm(y);
    }
    return label+" changed from "+a+" to "+b+" "+y.unit+".";
  }
  const slope=term("Slope",before.slope,after.slope);
  const intercept=term("Intercept",before.intercept,after.intercept);
  return "<p>"+esc(slope)+" "+esc(intercept)+" "+
    (usedChanged?"The used positions changed.":"The same row positions were used.")+"</p>"+
    (collision?"<p>Exact fractions distinguish estimates that round to the same value at six decimal places.</p>":"");
}
// Retain a fraction whenever the result needs more than six decimal
// places. An edit at the input resolution can move a mean by much less.
const exactMath=(()=>{
  const valid=s=>typeof s==="string"&&/^-?\d{1,128}\/[1-9]\d{0,127}$/.test(s);
  const abs=n=>n<0n?-n:n;
  function reduce(n,d){
    let u=abs(n),v=d;
    while(v)[u,v]=[v,u%v];
    return [n/u,d/u];
  }
  const read=s=>s.split("/").map(BigInt);
  const add=([n,d],[p,q])=>reduce(n*q+p*d,d*q);
  const sub=([n,d],[p,q])=>reduce(n*q-p*d,d*q);
  const multiply=([n,d],[p,q])=>reduce(n*p,d*q);
  const low=(x,y)=>sub(x,y)[0]<0n?x:y;
  const high=(x,y)=>sub(x,y)[0]>0n?x:y;
  function print([n,d]){
    const micro=abs(n)*1000000n;
    if(micro%d)return n+"/"+d;
    const digits=micro/d;
    const suffix=String(digits%1000000n).padStart(6,"0").replace(/0+$/,"");
    return (n<0n?"-":"")+String(digits/1000000n)+(suffix?"."+suffix:"");
  }
  return {valid,read,add,sub,multiply,low,high,print};
})();

function exactSummaryComparison(diff){
  if(!comparableSummaries(diff,["summary@1.0.0"]))return "";
  const {valid,read,sub,multiply,print}=exactMath;
  const units=diff.schemas[0].columns.find(c=>c.id===diff.recipes[0].y)?.unit;
  const fields=[["Minimum","min"],["Maximum","max"],["Sum","sum"],["Mean","mean"]];
  const both=[diff.before,diff.after];
  for(const [i,e] of both.entries()){
    const {total,selected,used}=diff.counts[i];
    if(!units||units!==e.unit||previousQuantityWarning(e,"summary")||
       ![total,selected,used].every(naturalCount)||used===0||selected>total||used>selected||
       used!==e.n||e.missing!==selected-used||!fields.every(([,k])=>valid(e[k])))return "";
    const mean=read(e.mean),sum=multiply([BigInt(used),1n],mean);
    if(sub(sum,read(e.sum))[0]!==0n||sub(read(e.min),mean)[0]>0n||sub(mean,read(e.max))[0]>0n)return "";
  }
  const rows=fields.map(([label,key])=>{
    const [a,b]=both.map(e=>read(e[key]));
    return [label,print(a),print(b),print(sub(b,a))];
  });
  const same=rows.every(row=>row[3]==="0");
  return '<h3>Exact changes in '+esc(units)+'</h3>'+
    countPair("Values in each summary",[countField(both,"Used","n"),countField(both,"Selected but missing","missing")])+
    '<p>'+(same?"All four summary values agree. Check the selection and contributing records.":
      "Change is current minus reference. Fractions preserve changes smaller than one millionth.")+'</p>'+
    responsiveTable("Exact differences",["Quantity","Reference","Current","Change"],rows);
}

// The comparison is an exact interpolation of two saved lines. The slider
// never fits a model or extrapolates. Only SVG coordinates use binary64.
function attachFitComparison(container,diff){
  const box=container.querySelector(".fitChange");
  if(!box||!diff)return;
  const {before:a,after:b,recipes}=diff;
  if(!recipes.every(r=>r.method==="ols1@1.0.0")||
    a.xUnit!==b.xUnit||a.unit!==b.unit||[a,b].some(e=>previousQuantityWarning(e,"ols1")))return;
  const {valid,read,add,sub,multiply,low,high,print}=exactMath;
  if([a,b].some(e=>!Array.isArray(e.xRange)||e.xRange.length!==2||
    ![...e.xRange,e.slope.value,e.intercept.value].every(valid)))return;
  const left=high(read(a.xRange[0]),read(b.xRange[0]));
  const right=low(read(a.xRange[1]),read(b.xRange[1]));
  const span=sub(right,left);
  if(span[0]<=0n){
    box.textContent="The predictor ranges share no interval. Compare the fits separately.";
    return;
  }
  function predict(e,x){
    return add(read(e.intercept.value),multiply(read(e.slope.value),x));
  }
  const ends=[a,b].map(e=>[predict(e,left),predict(e,right)]);
  const min=ends.flat().reduce(low),max=ends.flat().reduce(high);
  const [size,scale]=sub(max,min);
  function yPos(v){
    if(!size)return 80;
    const [n,d]=sub(v,min);
    return 142-Number(n*scale*124000n/(d*size))/1000;
  }
  const line=([lo,hi])=>"M18 "+yPos(lo)+" L342 "+yPos(hi);
  const name=measureName(diff,recipes[0].x),response=measureName(diff,recipes[0].y);
  const quantity=(v,unit)=>print(v)+" "+unit;
  const bounds=quantity(left,a.xUnit)+" to "+quantity(right,a.xUnit);
  const extent=quantity(min,a.unit)+" to "+quantity(max,a.unit);
  const note="Both fits use the same axes. Lines may overlap. Values between observations are fitted estimates.";
  box.innerHTML='<div><h3>Compare the fitted lines</h3>'+
    '<figure><svg role="img" aria-label="'+esc("Reference and current fits for "+response+" by "+name)+
    '" viewBox="0 0 360 160" fill="none">'+
    '<path d="M18 18V142H342 M18 18H342" stroke="currentColor" stroke-opacity=".35"/>'+
    '<path d="'+line(ends[0])+'" stroke="var(--teal)" stroke-width="3" stroke-dasharray="7 5"/>'+
    '<path d="'+line(ends[1])+'" stroke="var(--accent)" stroke-width="2.5"/>'+
    '<line y1="10" y2="150" stroke="currentColor" stroke-opacity=".65"/>'+
    '<circle r="6" fill="var(--paper)" stroke="var(--teal)" stroke-width="2.5"/>'+
    '<rect width="8" height="8" fill="var(--accent)"/></svg>'+
    '<figcaption>Horizontal · '+esc(name)+' from '+esc(bounds)+'<br>Vertical · '+esc(response)+' from '+esc(extent)+
    '</figcaption></figure></div><div class="fitReadout"><label>Predictor position · <span></span>'+
    '<input type="range" min="0" max="100" step="1" value="100" aria-label="Predictor position along the shared range for both fits"></label>'+
    '<dl><div><dt>Reference · dashed</dt><dd></dd></div><div><dt>Current · solid</dt><dd></dd></div>'+
    '<div><dt>Current minus reference</dt><dd></dd></div></dl><p>'+note+'</p></div>';
  const [ruler,dot,square]=box.querySelectorAll("line,circle,rect");
  const fields=box.querySelectorAll("label span,dd");
  const control=box.querySelector("input");
  function render(){
    const step=control.valueAsNumber;
    const x=add(left,multiply(span,[BigInt(step),100n]));
    const first=predict(a,x),second=predict(b,x);
    const labels=[quantity(x,a.xUnit),quantity(first,a.unit),quantity(second,b.unit),
      quantity(sub(second,first),intervalUnit(b.unit))];
    fields.forEach((el,i)=>el.textContent=labels[i]);
    control.setAttribute("aria-valuetext",name+" at "+labels[0]+", reference "+labels[1]+", current "+labels[2]+", difference "+labels[3]);
    const pos=18+324*step/100;
    ruler.setAttribute("x1",pos);
    ruler.setAttribute("x2",pos);
    dot.setAttribute("cx",pos);
    dot.setAttribute("cy",yPos(first));
    square.setAttribute("x",pos-4);
    square.setAttribute("y",yPos(second)-4);
  }
  control.addEventListener("input",render);
  render();
}

function requestComparison(reference,current){
  return get("/runs/"+reference+"/compare?with="+current+"&match=study");
}

function editCaption(diff){
  const report=diff.rowChanges;
  if(!report)return "";
  const {changed,edits,alignment,key,visit,skipped}=report;
  const match=alignment==="unit_visit"?'unit <b>'+esc(key)+'</b> and visit <b>'+esc(visit)+'</b>':
    alignment==="unique"?'<b>'+esc(key)+'</b>':"";
  let html='<p>'+esc(changed)+' '+(changed===1?'edit':'edits')+' in comparable fields and row positions'+
    (match?' · matched by '+match:'')+'.</p>';
  if(skipped.length)html+='<p>Review these shared columns separately. Their definitions differ.</p>'+
    responsiveTable("Definitions requiring review",["Column","Changed definition"],skipped.map(c=>[c.column,c.reason]));
  if(edits.some(r=>r.beforeClipped||r.afterClipped))html+='<p>Long text shows its first 256 characters. The full values differ even when their prefixes match.</p>';
  return html;
}
// The recipe stores identifiers. Display the column name from the same
// version so a later rename cannot change what an earlier filter meant.
function choiceComparison(diff){
  const [left,right]=diff.recipes,rows=[];
  const add=(name,x,y)=>{if(x!==y)rows.push([name,x??"Not specified",y??"Not specified"])};
  const kind=r=>r.method.split("@")[0];
  const variance=new Map([["welch","Welch"],["student","Pooled variance"],
    ["linear","Classical"],["hc3","HC3"],["welch_anova","Welch"],["anova","Pooled variance"]]);
  if(kind(left)!==kind(right))add("Variance assumption",variance.get(kind(left)),variance.get(kind(right)));
  add("Direction",directionText(diff.before,left),directionText(diff.after,right));
  if(kind(left)===kind(right)){
    if(kind(left)==="one")add("Reference value",...[left,right].map(r=>r.null+" "+r.nullUnit));
    if(kind(left)==="signed_rank")add("Decimal places for differences",left.precision,right.precision);
    if(kind(left)==="mann_whitney"||kind(left)==="signed_rank"){
      add("First level",reviewText(left.contrast?.[0]),reviewText(right.contrast?.[0]));
      add("Second level",reviewText(left.contrast?.[1]),reviewText(right.contrast?.[1]));
    }
  }
  add("Event",reviewText(left.event),reviewText(right.event));
  if(kind(left)==="fisher"&&kind(right)==="fisher")
    add("Other outcome",reviewText(diff.before.reference),reviewText(diff.after.reference));
  add("Hypothesis family",reviewText(left.family),reviewText(right.family));
  add("Dependence assumption",left.dependence,right.dependence);
  if(["describe","moments"].includes(kind(left))&&kind(left)===kind(right)){
    const divisor=r=>r.ddof===0?"Population · n":"Sample · n − 1";
    add("Variance divisor",divisor(left),divisor(right));
  }
  if(left.hypotheses&&right.hypotheses){
    const a=left.hypotheses,b=right.hypotheses;
    add("Declared tests",a.length,b.length);
    const first=a.findIndex((id,i)=>i<b.length&&id!==b[i]);
    if(first!==-1)add("First changed hypothesis · position "+(first+1),reviewText(a[first]),reviewText(b[first]));
  }
  const intent=r=>r.exploratory?"Exploratory":"No exploratory flag";
  add("Analysis intent",intent(left),intent(right));
  if(diff.differences.includes("predicate")){
    const descriptions=diff.recipes.map((r,i)=>{
      const col=id=>diff.schemas[i].columns.find(c=>c.id===id)?.name||id;
      return filterDescriptions(r,col).join(" and ")||"All records";
    });
    add("Keep",...descriptions);
  }
  if(diff.differences.includes("missing")){
    const describe=r=>(r.missing||"stop").replaceAll("_"," ");
    add("Missing values",describe(left),describe(right));
  }
  if(left.distribution&&right.distribution){
    add("Distribution",left.distribution,right.distribution);
    add("Operation",left.operation,right.operation);
    for(const k of new Set([...Object.keys(left.parameters),...Object.keys(right.parameters)]))
      add(k,left.parameters[k],right.parameters[k]);
  }
  if(!rows.length)return "";
  return responsiveTable("Study choices",["Choice","Reference","Current"],rows);
}
const pairedDigits=(a,b)=>Number.isFinite(a)&&Number.isFinite(b)?axisRange(a,b):[fmt(a),fmt(b)];
function pairedIntervals(a,b){
  if(!a||!b)return [rangeText(a),rangeText(b)];
  const values=[...a,...b];
  // Check rounding across both sets, including adjacent endpoints.
  if(values.every(Number.isFinite)&&new Set(values.map(fmt)).size<new Set(values).size)
    return [a,b].map(pair=>pair.map(String).join(" to "));
  return [rangeText(a),rangeText(b)];
}
function compareContrast(a,b,r){
  if(!a.interval||!b.interval||a.confidence!==0.95||b.confidence!==0.95||a.direction!==b.direction)return "";
  const unit=a.unit?" · "+a.unit:"";
  const tableRows=[
    ["95% interval"+unit,...pairedIntervals(a.interval,b.interval)],
    ["Standard error"+unit,...pairedDigits(a.se,b.se)],
    ["Degrees of freedom",...pairedDigits(a.df,b.df)],
    ["Two-sided p",probabilityText(a),probabilityText(b)]
  ];
  let html="<h3>"+esc(directionText(a,r))+"</h3>"+whitespaceNote([r.contrast||[]])+
    responsiveTable("Contrast comparison",["Quantity","Reference","Current"],tableRows);
  if(a.groups&&b.groups&&r.contrast?.every(label=>Object.hasOwn(a.groups,label)&&Object.hasOwn(b.groups,label))){
    const groups=r.contrast.map(label=>{
      const x=a.groups[label],y=b.groups[label];
      return [reviewText(label),x.n,y.n,...pairedDigits(x.mean,y.mean)];
    });
    html+="<h3>Group means · "+esc(a.locationUnit||a.unit)+"</h3>"+
      responsiveTable("Group comparison",["Group","Reference n","Current n","Reference mean","Current mean"],groups);
  }
  return html;
}
// Only compare the uncertainty directly when that is the sole deliberate
// change. Unknown implementations, changed rows and unresolved intervals
// keep the general review message.
function varianceEvidence(diff){
  const {before:a,after:b,versions,methods,differences,recipes,counts}=diff;
  if(![methods,versions,recipes,counts].every(x=>x?.length===2)||
      diff.first!=="method"||!versions[0]||versions[0]!==versions[1]||
      diff.reviewLevels||diff.reviewFilter||diff.reviewSampling||needsPreparationReview(diff)||
      a.unit!==b.unit||!a.unit||a.null!==b.null||a.alternative!==b.alternative||
      canonicalJSON(counts[0])!==canonicalJSON(counts[1])||
      canonicalJSON(diff.schemas[0])!==canonicalJSON(diff.schemas[1]))return "";
  const allowed=["method","recipe","uncertainty","summary","core","estimates","warnings"];
  if(!differences.includes("method")||!differences.includes("recipe")||
      differences.some(x=>!allowed.includes(x))||recipes.some((r,i)=>r.method!==methods[i]))return "";
  if(variancePairs.get(methods[0])!==methods[1])return "";
  const groups=methods.includes("welch@1.0.2");
  const settings=recipes.map(r=>{
    const copy={...r};
    delete copy.method;
    if(r.method==="student@1.0.2"||r.method==="anova@1.0.3")delete copy.commonVariance;
    return copy;
  });
  if(canonicalJSON(settings[0])!==canonicalJSON(settings[1]))return "";
  if(methods.includes("anova@1.0.3"))return omnibusComparison(diff,true);
  const finite=p=>Number.isFinite(p.estimate)&&Number.isFinite(p.se)&&p.se>0&&
    Array.isArray(p.interval)&&p.interval.length===2&&p.interval.every(Number.isFinite)&&p.interval[0]<=p.estimate&&p.estimate<=p.interval[1];
  const limits=p=>p.interval.join(" to ");
  const heading="<h3>Uncertainty on the same observations</h3>";
  const names=methods.map((m,i)=>(i?"Current":"Reference")+" · "+({
    "linear@1.0.4":"Classical","hc3@1.0.4":"HC3","student@1.0.2":"Pooled","welch@1.0.2":"Welch"
  })[m]);
  if(groups){
    if(recipes.find(r=>r.method==="student@1.0.2").commonVariance!==true||
        ![a,b].every(p=>finite(p)&&p.confidence===0.95&&p.alternative==="two-sided"&&p.df>0)||
        !a.direction||!a.groups||a.direction!==b.direction||a.estimate!==b.estimate||canonicalJSON(a.groups)!==canonicalJSON(b.groups))return "";
    return heading+'<p>Both estimates of '+esc(directionText(a,recipes[0]))+' are '+esc(a.estimate)+' '+esc(a.unit)+
      '. Review the two estimates separately against their assumptions. The pooled test assumes a common population variance. Welch allows unequal variances.</p>'+
      responsiveTable("Uncertainty for one contrast",["Quantity",...names],[
        ["Standard error · "+a.unit,a.se,b.se],["Degrees of freedom",a.df,b.df],
        ["95% interval · "+a.unit,limits(a),limits(b)],["Two-sided p",probabilityText(a),probabilityText(b)]
      ])+'<p>Choose the variance assumption from the study design and prior knowledge. Selecting a method by its p-value can bias the result.</p>';
  }
  if(["residualDf","r2","rank","sse","rmse","residualSD"].some(k=>a[k]!==b[k]))return "";
  if(differences.includes("uncertainty")||![a,b].every((e,i)=>
      e.covariance===(methods[i]==="hc3@1.0.4"?"HC3":"classical")&&e.coefficients?.length&&e.coefficients.every(finite))||
      a.coefficients.length!==b.coefficients.length||new Set(a.coefficients.map(c=>c.term)).size!==a.coefficients.length)return "";
  const rows=[],bounds=[];
  for(const [i,x] of a.coefficients.entries()){
    const y=b.coefficients[i];
    if(x.term!==y.term||x.unit!==y.unit||x.estimate!==y.estimate)return "";
    const term=reviewText(x.term);
    rows.push([term,x.unit,x.estimate,x.se,y.se]);
    bounds.push([term,x.unit,limits(x),limits(y)]);
  }
  return heading+"<p>Both runs have the same fitted coefficients. The two standard errors use different assumptions. Classical intervals use Student t with "+esc(a.residualDf)+" residual degrees of freedom under a common error variance. HC3 uses a leverage correction and asymptotic normal limits.</p>"+
    responsiveTable("Uncertainty for one model",["Term","Unit","Estimate",...names.map(x=>x+" SE")],rows)+
    '<details><summary>Both sets of marginal intervals</summary>'+
    responsiveTable("Marginal intervals by variance choice",["Term","Unit",...names.map(x=>x+" 95%")],bounds)+'</details>'+
    '<p>HC3 allows unequal error variances. It does not account for clusters or repeated observations. Its normal approximation can be poor in small samples.</p>';
}
function compareFit(a,b){
  const matched=a.coefficients?.length&&a.coefficients.length===b.coefficients?.length&&
    new Set(a.coefficients.map(x=>x.term)).size===a.coefficients.length&&
    a.coefficients.every((x,i)=>x.term===b.coefficients[i].term&&x.unit===b.coefficients[i].unit);
  if(!matched)return '<p class="notice">The fitted terms or their units differ. Review the two models separately.</p>';
  const rows=[],intervals=[];
  for(const [i,term] of a.coefficients.entries()){
    const current=b.coefficients[i],x=term.estimate,y=current.estimate;
    rows.push([term.term,term.unit,...pairedDigits(x,y),x===y?"Same":x<y?"Increased":"Decreased"]);
    intervals.push([term.term,term.unit,...pairedIntervals(term.interval,current.interval)]);
  }
  const fit=[
    ["R²",...pairedDigits(a.r2,b.r2)],
    ["RMSE · "+intervalUnit(a.unit),...pairedDigits(a.rmse,b.rmse)],
    ["Residual degrees of freedom",a.residualDf,b.residualDf],
    ["Influential observations",a.influences,b.influences]
  ];
  return "<h3>Model coefficients</h3>"+
    responsiveTable("Coefficient comparison",["Term","Unit","Reference","Current","Estimate"],rows)+
    "<p>Direction compares the stored estimates. Check rounding and sampling uncertainty before interpreting a change.</p>"+
    "<details><summary>Intervals and fit diagnostics</summary><p>"+esc(a.intervalType)+"</p>"+
    responsiveTable("Coefficient intervals",["Term","Unit","Reference interval","Current interval"],intervals)+
    responsiveTable("Fit comparison",["Quantity","Reference","Current"],fit)+"</details>";
}

// The uncertainty digest includes the exploratory flag. If that flag is
// the only change outside selection and missingness, the two estimates
// still measure the same effect. Treat all other differences conservatively.
function changedIntent([a,b]){
  if(Boolean(a.exploratory)===Boolean(b.exploratory))return false;
  const keys=new Set([...Object.keys(a),...Object.keys(b)]);
  return [...keys].every(k=>["exploratory","where","missing"].includes(k)||
    JSON.stringify(a[k])===JSON.stringify(b[k]));
}
// The calculation can be identical even when the executable or library
// target changes. Show reference and observed values at round-trip precision.
function libraryNames(labels){
  if(!Array.isArray(labels))return "Not recorded";
  return labels.length?labels.join(" · "):"No complete report";
}
function libraryReport(labels){
  if(!Array.isArray(labels))return "";
  return '<p>OpenBLAS targets · '+esc(libraryNames(labels))+'</p>';
}
function replayReview(report){
  const layers=report.differences||[];
  if(!layers.length&&!report.reason)return "";
  const first=report.first||layers[0];
  let text='<h2>Replay differences</h2>';
  if(first)text+='<p>First difference · '+esc(reasons[first]||first)+'</p>';
  if(report.environmentChanged){
    if(report.state==="exact match"&&layers.length===1)
      text+='<p>The calculations agree exactly. Check the build and numerical libraries before comparing other results.</p>';
    else if(first!=="environment")text+='<p>The numerical environment also changed.</p>';
    if(report.environmentDigests?.length===2){
      const [reference,observed]=report.environmentDigests;
      text+='<details><summary>Environment checksums</summary><p>Reference SHA-256</p><code>'+esc(reference)+
        '</code><p>Replay SHA-256</p><code>'+esc(observed)+'</code></details>';
    }
  }
  if(layers.length>1)text+='<details><summary>'+layers.length+' differing layers</summary><ol>'+
    layers.map(key=>'<li>'+esc(reasons[key]||key)+'</li>').join("")+'</ol></details>';
  if(report.reason)text+='<p class="notice">'+esc(report.reason)+'</p>';
  for(const [key,title] of [["estimates","Estimates"],["diagnostics","Diagnostics"]]){
    const section=report[key];
    if(!section?.changed)continue;
    const sample=section.sample||[];
    text+='<h3>'+title+'</h3><p>'+esc(section.changed.toLocaleString("en"))+' changed · '+
      esc(section.failed.toLocaleString("en"))+' outside the rule</p>';
    if(!sample.length)continue;
    text+='<p>Showing '+sample.length+' of '+esc(section.changed.toLocaleString("en"))+
      ' changes. Positions in paths start at zero.'+
      (key==="diagnostics"?" Rows refer to diagnostic output order.":"")+'</p>';
    const rows=sample.map(item=>[item.path,item.reference??"Unavailable",item.observed??"Unavailable",
      item.rule,item.within?"Within rule":"Outside rule"]);
    // Keep the first failed field in view even if many other fields passed.
    const shown=rows.slice(0,3),failed=sample.findIndex(item=>!item.within);
    if(failed>=shown.length)shown[shown.length-1]=rows[failed];
    const columns=["Field","Reference","Replay","Rule","Decision"];
    text+=responsiveTable(title+" differences",columns,shown);
    if(rows.length>shown.length)text+='<details><summary>All '+rows.length+' recorded examples</summary>'+
      responsiveTable(title+" examples",columns,rows)+'</details>';
  }
  return panel(text);
}
function explainDifference(diff,tables=[]){
  const {before,after,differences:layers,first}=diff;
  const has=key=>layers.includes(key);
  const intentOnly=has("uncertainty")&&changedIntent(diff.recipes);
  const reason=k=>intentOnly&&k==="uncertainty"?"The exploratory flag changed.":reasons[k]||k;
  const edits=diff.rowChanges?.edits||[];
  const unitChanges=diff.schemas[0].columns.flatMap(a=>{
    const b=diff.schemas[1].columns.find(c=>c.id===a.id);
    return b&&a.unit!==b.unit?[[a.name,a.unit||"Not declared",b.unit||"Not declared"]]:[];
  });
  const contrastMethod=hasContrastStudy(diff.recipes[0].method);
  const precisionChange=diff.recipes[0].method.startsWith("signed_rank@")&&diff.recipes[0].precision!==diff.recipes[1].precision;
  const incompatible=precisionChange||diff.reviewLevels||diff.reviewFilter||diff.reviewSampling||needsPreparationReview(diff)||unitChanges.length>0||["sourceIdentity","schema","units","categories","mapping","design","contrast","formula","method"].some(has)||
    (has("uncertainty")&&!intentOnly)||
    before.unit!==after.unit || before.slope?.unit!==after.slope?.unit||before.intercept?.unit!==after.intercept?.unit;
  const countMethod=["profile","frequency","wilson","chi_square","fisher"].includes(diff.recipes[0].method.split("@")[0]);
  const contrast=!incompatible&&contrastMethod&&(has("estimates")||has("typed")||has("used"))?contrastStudy(diff):"";
  const nameEstimate=!contrastMethod||contrast&&["one","paired","yuen"].includes(diff.methods[0].split("@")[0]);
  const point=["norm","dot"].includes(diff.recipes[0].method.split("@")[0])?"value":"estimate";
  const bytesOnly=has("raw")&&!has("sourceValues")&&!has("typed");
  const changes=edits.length?edits:bytesOnly?diff.sampleEdits:[];
  const pairedMatch=diff.rowChanges?.alignment==="unit_visit";
  // A position change may precede the only corrected measurement.
  const record=pairedMatch?changes.find(e=>!e.operation)||changes[0]:changes[0];
  const population=diff.counts.map((c,i)=>[i?"Current":"Reference",diff.methods[i],smallID(diff.versions[i]),c.total,c.selected,c.used]);
  let evidence=first?'<p>'+esc(reason(first))+'</p>':'<p>All compared layers match.</p>';
  if(has("environment")&&diff.blasTargets){
    const [reference,current]=diff.blasTargets;
    evidence+=responsiveTable("OpenBLAS targets",["Library reports","Reference","Current"],
      [["OpenBLAS",libraryNames(reference),libraryNames(current)]]);
    evidence+="<p>Each pair lists the two library reports in arrival order. Check other environment settings before attributing a numerical change.</p>";
  }
  if(bytesOnly)evidence+='<p>The ordered typed values match despite different source bytes.</p>';
  const byPosition=["incompatible","unverified","non_unique"].includes(diff.rowChanges?.alignment)||
    (diff.rowChanges?.alignment==="ordinal"&&diff.recipes.some(r=>r.design?.kind==="paired"));
  const location=pairedMatch&&record&&record.record!==record.otherRecord?
    "Reference row "+record.record+" → current row "+record.otherRecord:
    (byPosition?"Position ":"Record ")+(record?.record??record?.otherRecord);
  if(byPosition)evidence+='<p class="notice">'+esc(diff.basis)+'</p>';
  if(record?.operation){
    const description={
      added:"Current row "+record.otherRecord+" was added.",
      removed:"Reference row "+record.record+" was removed.",
      moved:"Reference row "+record.record+" moved to row "+record.otherRecord+"."
    };
    evidence+='<p class="edit">'+esc(description[record.operation])+'</p>';
  }else if(record&&!bytesOnly&&(record.beforeClipped||record.afterClipped)){
    evidence+='<p class="edit">'+esc(location)+' · '+esc(measureName(diff,record.column))+' changed. Review the full text in the source files.</p>';
  }else if(record&&!bytesOnly){
    evidence+='<p class="edit">'+esc(location)+' · '+esc(measureName(diff,record.column))+
      ' changed from <b>'+esc(written(record.before))+'</b> to <b>'+esc(written(record.after))+'</b>.</p>';
  }
  if(unitChanges.length)evidence+=responsiveTable("Measurement units",["Measure","Reference unit","Current unit"],unitChanges);
  if(layers.length)evidence+=choiceComparison(diff);
  if(intentOnly)evidence+='<p class="notice">Treat a choice made after seeing the data as exploratory. The flag records intent and leaves the calculation unchanged.</p>';
  if(has("predicate")||has("missing")){
    evidence+=details("Selection and missing-value changes",diff.recipes.map(r=>({where:r.where||[],missing:r.missing||"stop"})));
  }
  if(diff.reviewLevels){
    evidence='<p class="notice" role="alert">Review numeric levels. An earlier result may have split zero by sign. Check group sizes and event counts before comparing estimates.</p>'+evidence;
  }
  if(diff.reviewFilter){
    evidence='<p class="notice" role="alert">Review filter precision. A rounded limit could have changed which records contributed. Inspect the saved selections separately.</p>'+evidence;
  }
  if(diff.reviewSampling){
    evidence='<p class="notice" role="alert">Review sampling keys. An earlier result could count blank IDs. Recheck the original records before interpreting the difference.</p>'+evidence;
  }
  if(needsPreparationReview(diff)){
    evidence=preparationNotice(diff)+evidence;
  }else if(incompatible){
    const comparison=varianceEvidence(diff);
    if(comparison)evidence+=comparison;
    else if(!diff.reviewSampling&&!diff.reviewFilter&&!diff.reviewLevels)evidence+='<p class="notice">The measurement or analysis definition changed. Review the two estimates separately before comparing their magnitudes.</p>';
  }else if(before.slope&&after.slope&&before.intercept&&after.intercept&&(has("core")||has("typed")||has("used"))){
    evidence+=lineDifference(before,after,has("used"));
    if(before.slope.value!==after.slope.value||before.intercept.value!==after.intercept.value)
      evidence+='<div class="fitChange"></div>';
  }else if(!countMethod&&nameEstimate&&has("estimates")&&typeof before[point]==="number"&&typeof after[point]==="number"){
    const a=before[point],b=after[point],unit=after.unit&&after.unit!=="1"?" "+esc(after.unit):"";
    if(a===b)evidence+='<p>Estimate stayed at '+fmt(a)+unit+'.</p>';
    else if(fmt(a)===fmt(b))evidence+='<p>Estimate changed from '+esc(a)+' to '+esc(b)+unit+'. The two values round to the same value at display precision.</p>';
    else evidence+='<p>Estimate changed from '+fmt(a)+' to '+fmt(b)+unit+'.</p>';
  }
  if(!incompatible&&(has("estimates")||has("typed")||has("used"))){
    const method=diff.recipes[0].method.split("@")[0];
    if(countMethod)
      evidence+=pairedCounts(diff,tables)||'<p class="notice">Inspect the two counting rules and results separately. The saved counts or definitions prevent a direct comparison.</p>';
    if(["pearson","covariance","spearman"].includes(method))
      evidence+=associationComparison(diff,tables)||'<p class="notice">Check both sets of axes, complete records and settings before comparing associations.</p>';
    if(["kruskal","anova","welch_anova"].includes(method))
      evidence+=omnibusComparison(diff)||'<p class="notice">Check each set of groups, definitions and tests separately before comparing the results.</p>';
    if(method==="summary")
      evidence+=exactSummaryComparison(diff)||'<p class="notice">Check the selections, units and exact values separately before comparing the summaries.</p>';
    if(contrastMethod)
      evidence+=contrast||'<p class="notice">Review the two effects separately. Check the test versions, sampling units and measurement rules.</p>';
    if(["welch","student"].includes(method))evidence+=compareContrast(before,after,diff.recipes[0]);
    if(["linear","hc3"].includes(method))evidence+=compareFit(before,after);
    if(["moments","describe","bh","holm"].includes(method))
      evidence+=summaryComparison(diff)||'<p class="notice">Check both calculation records separately. Their inputs, preparation or settings prevent a direct summary comparison.</p>';
  }
  evidence+=evaluationReview(diff);
  if(layers.length){
    if(has("used")||has("method")||has("mapping")||has("design")){
      evidence+=responsiveTable("Study populations",["Run","Method","Version","Present","Selected","Used"],population);
    }
    if(has("exclusions"))evidence+=details("Exclusion decisions",diff.exclusions);
    evidence+=editCaption(diff);
    if(changes.length)evidence+='<details><summary>'+ (bytesOnly?"Preview spelling differences":"Changed positions")+'</summary>'+
      responsiveTable("Record changes",["Reference row","Current row","Column","Reference","Current"],changes.map(r=>[
        r.record??"absent",r.otherRecord===undefined?r.record:(r.otherRecord??"absent"),
        r.operation?"Row "+r.operation:measureName(diff,r.column),
        r.record==null?"—":editValue(r,"before"),r.otherRecord===null?"—":editValue(r,"after")
      ]))+
      (diff.rowChanges?.truncated?"<p>Showing the first 64 edits, in reference order followed by new rows.</p>":"")+'</details>';
    if(!byPosition)evidence+='<p>'+esc(diff.basis)+'</p>';
    if((["raw","units","mapping","method","predicate","missing","design","formula","contrast"].filter(has).length>1)||edits.length>1){
      evidence+='<p class="notice">Several decisions or values changed. Rerun with one change at a time to check its contribution.</p>';
    }
  }
  return panel('<span class="kicker">First difference · '+esc(first||"none")+'</span><h2>What changed?</h2>'+
    evidence+(layers.length?'<details><summary>'+layers.length+' differing layers</summary><ol>'+
        layers.map(k=>'<li>'+esc(reason(k))+'</li>').join("")+'</ol></details>':"")+
    details("Compare all layers",diff));
}
// A comparison is a separate read. Display the completed calculation
// before requesting it, and discard replies to a superseded choice.
async function loadComparison(target,reference,current,automatic=false){
  const slot=document.createElement("div");
  slot.innerHTML='<p role="status">Checking the saved reference and current run…</p>';
  target.replaceChildren(slot);
  try{
    const diff=await requestComparison(reference,current.id);
    if(!slot.isConnected)return;
    const tables=[];
    slot.innerHTML=explainDifference(diff,tables);
    attachCountTables(tables);
    attachFitComparison(slot,diff);
    attachEvaluationChanges(slot,diff,reference,current);
    if(!automatic)target.scrollIntoView({block:"nearest"});
  }catch(err){
    if(!slot.isConnected||err.abandoned)return;
    target.replaceChildren();
    if(!automatic)throw err;
    const notice=document.createElement("p");
    notice.className="notice";
    notice.setAttribute("role","status");
    notice.textContent="Comparison unavailable. The result is saved. "+
      (err.status===429?"The library is busy. Use Compare runs to retry.":
       "Check access to both runs before choosing a reference.");
    target.append(notice);
  }
}

async function selectReference(r,offset=0){
  const box=$("#comparison");
  const items=await savedRuns(box,r.dataset,offset,11);
  if(!items||!box.isConnected)return;
  const rows=items.slice(0,10).filter(x=>x.id!==r.id);
  box.innerHTML=panel('<h2>Choose a reference</h2><p>Current run · '+esc(runName(r))+'</p>'+
    (rows.length?select("reference","Reference run",rows.map(x=>[x.id,runName(x)+" · "+dayStamp(x.created)]))+
      '<p id="chosenReference" aria-live="polite"></p>'+
      button("checkDifference","Compare with current",true):"<p>No other saved runs on this page.</p>")+
    pager("ref",offset,items.length>10)+'<div id="difference"></div>');
  turnPage("ref",offset,10,n=>selectReference(r,n));
  if(!rows.length)return;
  const reference=$("#reference"),target=$("#difference");
  function chosen(){
    target.replaceChildren();
    // A native select may truncate a long method and the inclusion counts.
    $("#chosenReference").textContent="Reference · "+reference.selectedOptions[0].text;
  }
  reference.onchange=chosen;
  chosen();
  bind("#checkDifference",()=>loadComparison(target,reference.value,r));
  reference.focus();
}

const warnings={
  MISSING_PAIR:"At least one selected pair was incomplete.",MISSING_VALUE:"A required value was absent.",
  MISSING_VALUES:"The chosen rule omitted missing values.",SMALL_N:"At least one sample has fewer than ten observations.",
  PERFECT_FIT:"Every used point lies on the fitted line. This does not establish predictive accuracy.",
  CONSTANT_RESPONSE_R2_UNDEFINED:"The response is constant, so R² is undefined.",
  INTERCEPT_EXTRAPOLATION:"Zero falls outside the observed predictor range.",
  NARROW_RANGE:"The predictor range is very narrow.",ROUNDED_TO_ZERO:"One nonzero estimate rounds to zero at six decimal places.",
  LOG_ADJUSTED:"At least one adjusted probability is below the normal binary64 range. Use its natural logarithm.",
  MARGINAL_ONLY:"Each supplied interval belongs to its original test. Adjusted probabilities do not change its individual coverage.",
  ROUNDED_CORRELATION:"At least one nonperfect correlation rounds to the boundary. Inspect the measurements before interpreting the apparent fit.",
  WORKING_ORIGIN:"A common baseline was subtracted exactly during calculation. Inspect the working origin and differences before interpreting rounded locations.",
  BINARY64:"Analysis uses binary64 approximations.",OBSERVED_ROWS_ONLY:"Results describe the observed rows only.",
  EXPLORATORY:"The analysis is exploratory.",SCALED_CONDITION:"The scaled design is poorly conditioned. Check sensitivity.",
  INFLUENTIAL:"Review flagged observations before interpreting this fit.",
  CHECK_INDEPENDENCE_NORMALITY_INFLUENCE:"Check independent sampling, normality and influential observations.",
  CHECK_LINEARITY_AND_OUTLIERS:"Inspect linearity and outliers in the paired observations.",
  CHECK_MONOTONICITY_AND_TIES:"Check whether the relationship is monotone. Review the tied ranks.",
  CHECK_RESIDUALS_ORDER_AND_INFLUENCE:"Review residuals in record order and inspect influential observations.",
  REVIEW_UNIT_AND_SCALE:"Check the unit and scale of extreme values before drawing conclusions.",
  TIED_RANK_APPROXIMATION:"Some values share a rank. The p-value uses a chi-square approximation. If most values are tied, a large sample can still give unreliable evidence. Inspect the group distributions.",
  DISTRIBUTION_COMPARISON:"Interpret this rank comparison in terms of the distributions. A difference in medians requires additional shape assumptions.",
  BINARY_RESCALE:"The solver used powers of two to protect very small or large measurements. Results are in your original units. See the scale factors with the coefficients.",
  RAW_SCALING:"Large differences in scale can make the original coefficients sensitive to small changes.",
  HC3_ASYMPTOTIC_NOT_CLUSTER_ROBUST:"HC3 uses large-sample inference. It requires independent observations even when variances differ.",
  ZERO_OR_UNRESOLVED_RESIDUAL_VARIANCE:"Residual variance cannot be resolved. Uncertainty estimates are withheld."
};
function populationNotes(a){
  const x=a.exclusions,missing=x.missing||[],outside=x.outside||[];
  function message(records,total,label){
    if(!total)return "";
    const shown=records.slice(0,12);
    return '<p>'+esc(label)+' · '+total+' '+(total===1?"record":"records")+
      (shown.length?' ('+esc(shown.join(", "))+(shown.length<total?" …":"")+')':"")+'</p>';
  }
  return message(outside,a.counts.total-a.counts.selected,"Outside selection")+
    message(missing,a.counts.selected-a.counts.used,"Missing or incomplete")+
    (x.reasons?table(["Column","Missing reason","Selected records"],Object.entries(x.reasons).flatMap(([id,items])=>
      Object.entries(items).map(([name,n])=>[id,name.replaceAll("_"," "),n]))):"")+
    (a.warnings.length?'<ul class="notes">'+a.warnings.map(w=>'<li>'+esc(warnings[w]||w.replaceAll("_"," ").toLowerCase())+'</li>').join("")+'</ul>':"");
}
function scaledPosition(value,lo,hi){
  if(lo===hi)return .5;
  const span=hi-lo;
  return Number.isFinite(span)?(value-lo)/span:(value/2-lo/2)/(hi/2-lo/2);
}
function axisRange(lo,hi){
  const first=fmt(lo),last=fmt(hi);
  return first===last&&lo!==hi?[String(lo),String(hi)]:[first,last];
}
function diagnosticChart(rows,xKey,yKey,title,axis={}){
  const pairs=rows.filter(p=>p[xKey]!=null&&p[yKey]!=null).map(p=>[numeric(p[xKey]),numeric(p[yKey]),p.influential||p.extreme||p.outside])
    .filter(([x,y])=>Number.isFinite(x)&&Number.isFinite(y));
  if(!pairs.length)return "";
  const xs=pairs.map(p=>p[0]),ys=pairs.map(p=>p[1]);
  const loX=Math.min(...xs),hiX=Math.max(...xs),loY=Math.min(...ys),hiY=Math.max(...ys);
  const x=n=>35+scaledPosition(n,loX,hiX)*289,y=n=>116-scaledPosition(n,loY,hiY)*100;
  const xLabel=axis.horizontal||(xKey==="normalQuantile"?"normal quantile":xKey);
  const yLabel=axis.vertical||(yKey==="cook"?"Cook’s distance":yKey);
  const [left,right]=axisRange(loX,hiX),[bottom,top]=axisRange(loY,hiY);
  const zero=loY<0&&hiY>0?'M26 '+y(0)+'H334':"";
  return '<figure class="diagnostic"><h3>'+esc(title)+'</h3><svg viewBox="0 0 360 132" role="img" aria-label="'+esc(title+' · '+yLabel+' by '+xLabel)+'">'+
    '<path d="M26 12V121H334'+zero+'" fill="none" stroke="currentColor" stroke-opacity=".55"/>'+
    pairs.map(p=>'<circle cx="'+x(p[0])+'" cy="'+y(p[1])+'" r="'+(p[2]?5:3.5)+'" fill="'+(p[2]?"var(--accent)":"var(--teal)")+'"/>').join("")+
    '</svg><figcaption>Horizontal · '+esc(xLabel)+' from '+esc(left)+' to '+esc(right)+
    '<br>Vertical · '+esc(yLabel)+' from '+esc(bottom)+' to '+esc(top)+'.</figcaption></figure>';
}
function diagnosis(run){
  const rows=run.result.diagnostics;
  if(!rows?.length)return "";
  return '<details id="diagnose"><summary>Inspect diagnostic rows</summary>'+
    overviewControl(run)+
    '<p>Use the position in the diagnostic file to jump to a page. Each record number locates the original observation in this version.</p>'+
    field("position","Start at diagnostic position",1,"number")+button("readPage","Show rows")+
    '<div id="diagnosticRows"></div></details>';
}
// Position counts rows in the diagnostic stream. Record refers to the
// immutable input version, which can have gaps and a different order.
async function diagnosticPageMatches(run,data,offset,limit,mark){
  const fields=["run","version","method","sha256","pageSha256","offset","limit","total","items"];
  if(data?.nextOffset!==undefined)fields.push("nextOffset");
  if(!exactFields(data,fields)||data.run!==run.id||data.version!==run.version||
     data.method!==run.recipe.method||data.sha256!==run.result.hashes.diagnostics||
     data.offset!==offset||data.limit!==limit||!studyNumber(data.total)||
     !Array.isArray(data.items)||data.items.length>limit)return false;
  const {pageSha256,...body}=data;
  if(pageSha256!==await hash(encoder.encode(canonicalJSON(body))))return false;
  const {items,total}=data,end=offset+items.length;
  if(offset<total?(!items.length||end>total):items.length)return false;
  if(data.nextOffset!==(end<total?end:undefined))return false;
  const preview=run.result.diagnostics||[];
  const kind=run.recipe.method.split("@")[0];
  const fit=["ols1","linear","hc3"].includes(kind);
  const evaluated=run.recipe.method==="distribution@1.0.5";
  const counts=run.result.counts;
  const limits=fit?reviewLimits(run):null;
  if(fit&&!limits)return false;
  if(total<preview.length||total>counts.total||(fit||evaluated)&&total!==counts.used)return false;
  const seen=new Set();
  const valid=n=>studyNumber(n)&&n>0&&n<=counts.total&&!seen.has(n);
  for(const [i,row] of items.entries()){
    if(!valid(row?.record))return false;
    seen.add(row.record);
    const groups=run.result.estimates.groups;
    if(run.recipe.group&&groups&&(typeof row.group!=="string"||!Object.hasOwn(groups,row.group)))return false;
    if("secondRecord" in row){
      if(!["signed_rank","paired"].includes(kind)||!valid(row.secondRecord))return false;
      seen.add(row.secondRecord);
    }
    if(offset+i<preview.length&&canonicalJSON(row)!==canonicalJSON(preview[offset+i]))return false;
    if(evaluated&&!validEvaluation(row,row.record,run.recipe))return false;
    if(fit&&reviewFlag(limits,row)===null)return false;
    if((fit||evaluated)&&(row.record<offset+i+1||row.record>counts.total-total+offset+i+1||
       i>0&&row.record<=items[i-1].record))return false;
  }
  if(!mark)return true;
  const first=items[0];
  return !!first&&mark.position===offset+1&&first.record===mark.record&&
    (mark.field==="influential"?first.influential===true:first[mark.field]===mark.value);
}

function rowOrigins(rows,recipe,offset){
  const choices=[];
  const paired=["paired","signed_rank"].includes(recipe.method.split("@")[0]);
  const side=i=>paired?" · "+(i?"second":"first")+" in contrast · "+reviewText(recipe.contrast[i]):"";
  for(const [i,row] of rows.entries()){
    const label="Position "+(offset+i+1)+" · record ";
    const group=!paired&&recipe.group&&typeof row.group==="string"?" · "+reviewText(row.group):"";
    choices.push([row.record,label+row.record+side(0)+group]);
    if(row.secondRecord)choices.push([row.secondRecord,label+row.secondRecord+side(1)]);
  }
  if(!paired||!rows.length)return {choices,note:""};
  const code=key=>"<code>"+esc(reviewText(key))+"</code>";
  const [a,b]=recipe.contrast.map(code);
  const partial=rows.some(row=>!row.secondRecord);
  const rounding=recipe.method.startsWith("signed_rank@")?
    " Differences are rounded to "+esc(recipe.precision)+" decimal places, ties to even.":"";
  const note="<p>Each value is "+a+" minus "+b+". The contrast sets the order."+rounding+
    (partial?" Where only the first record is saved, look up "+b+" with the same "+code(recipe.design.unitKey)+
      ". Adjacent rows can belong to different units.":"")+"</p>";
  return {choices,note};
}

// Put the record next to its position even if the worker serialized
// attributes alphabetically. The first column is the table row header.
function diagnosticTable(run,rows,offset){
  const e=run.result.estimates;
  const quantity=(name,unit)=>unit?name+" ("+unit+")":name;
  const axis=index=>{
    const id=e.variables?.[index];
    if(!id)return "";
    return run.recipe.method.startsWith("spearman@")?id+" · average rank":quantity(id,e.axisUnits?.[id]);
  };
  const names={
    record:"Record",secondRecord:"Second record",group:"Group",level:"Level",
    x:axis(0)||quantity("Predictor",e.xUnit),y:axis(1)||quantity("Observed",e.unit),
    input:"Input",value:e.order?"Declared level number":quantity("Value",e.locationUnit||e.unit),
    fitted:quantity("Fitted",e.unit),residual:quantity("Residual",intervalUnit(e.unit)),
    normalQuantile:"Normal quantile",leverage:"Leverage",cook:"Cook’s distance",
    coordinates:"Coordinates",cumulative:"Cumulative fraction",extreme:"Extreme",
    influential:"Flagged",outside:"Outside fences",logValue:"Natural log",
    boundary:"Boundary",reason:"Reason"
  };
  const present=new Set(rows.flatMap(Object.keys));
  const keys=Object.keys(names).filter(k=>present.has(k));
  for(const k of present)if(!Object.hasOwn(names,k))keys.push(k);
  const evaluated=run.recipe.method==="distribution@1.0.5";
  const limits=reviewLimits(run);
  const cells=rows.map(row=>keys.map(k=>{
    if(k==="influential"&&limits)return reviewFlag(limits,row);
    return evaluated&&k==="value"?evaluationAmount(row):row[k];
  }));
  const logarithmic=evaluated&&rows.some(row=>row.reason===evaluationRange&&Number.isFinite(row.logValue));
  const unresolved=evaluated&&rows.some(row=>row.reason===unresolvedEvaluation);
  const note=(logarithmic?"<p>Read the natural log for positive values below the normal range. These values are omitted from the linear plot.</p>":"")+
    (unresolved?"<p>An unresolved tail has no reliable value or logarithm. It is omitted from the plot.</p>":"");
  function text(value){
    if(value===undefined)return "—";
    if(value===null)return "Undefined";
    if(typeof value==="boolean")return value?"Yes":"No";
    if(typeof value==="object")return JSON.stringify(value);
    return reviewText(value);
  }
  return note+(limits?reviewNote(limits):"")+whitespaceNote(cells)+responsiveTable("Diagnostic positions and records",
    ["Position",...keys.map(k=>Object.hasOwn(names,k)?names[k]:k)],
    cells.map((row,i)=>[offset+i+1,...row.map(text)]));
}

// Each normal score for a group comparison was calculated within its
// own group. Never superimpose those scores as if they came from one fit.
function pagePlotGroups(run,rows){
  if(!run.recipe.group||run.recipe.design?.kind==="paired"||!run.result.estimates.groups||!rows.length||
    !rows.every(row=>typeof row.group==="string"))return [];
  return [...new Set(rows.map(row=>row.group))];
}

function pageCharts(run,rows){
  const e=run.result.estimates;
  const tagged=(label,u)=>u?label+" ("+u+")":label;
  const residual={vertical:tagged("residual",intervalUnit(e.unit))};
  const value={vertical:e.order?"declared level number":tagged("value",e.locationUnit||e.unit)};
  if(rows.some(row=>"residual" in row))
    return diagnosticChart(rows,"x","residual","Residual by predictor",{...residual,horizontal:tagged(run.recipe.x,e.xUnit)})+
      diagnosticChart(rows,"fitted","residual","Residual by fitted value",{...residual,horizontal:tagged("fitted",e.unit)})+
      diagnosticChart(rows,"record","residual","Residual by record",residual)+
      diagnosticChart(rows,"normalQuantile","residual","Residual by normal quantile",residual)+
      diagnosticChart(rows,"leverage","cook","Cook’s distance by leverage");
  return diagnosticChart(rows,"x","y","Paired values")+
    diagnosticChart(rows,"normalQuantile","value","Value by normal quantile",value)+
    diagnosticChart(rows,"record","value","Value by record",value);
}

function diagnosticPlots(run,rows,groups){
  const controls=groups.length>1?
    select("plotGroup","Group shown in these plots",groups.map((g,i)=>[i,reviewText(g)])):"";
  const group=groups[0];
  const points=groups.length?rows.filter(p=>p.group===group):rows;
  const chart=pageCharts(run,points);
  if(!chart)return "";
  return '<p>These charts show this page only. Larger orange points flag observations for review. Repeated coordinates overlap.</p>'+
    (groups.length?'<p>Each group has its own axes. The table and source list include all groups on this page.</p>':"")+
    controls+'<div id="pagePlots">'+groupPlot(run,group,points,chart)+'</div>';
}

function groupPlot(run,group,points,chart){
  let text="";
  if(group!==undefined){
    const e=run.result.estimates.groups[group];
    const n=typeof e==="number"?e:e.n;
    text='<p role="status">Group · '+esc(reviewText(group))+' · '+points.length+" of "+esc(n)+
      ' observations on this page.</p>';
  }
  return text+'<div class="fields">'+chart+'</div>';
}

async function diagnosticPage(run,offset,mark=null,openRecord=null,trail=[]){
  const target=$("#diagnosticRows");
  // Ignore a slow page if the user has already picked another location.
  const request=Symbol();
  target.request=request;
  target.innerHTML='<p role="status">Reading diagnostic rows…</p>';
  let data;
  const limit=40;
  try{
    data=await get("/runs/"+run.id+"/diagnostics?view=page&limit="+limit+"&offset="+offset);
    if(!target.isConnected||target.request!==request)return;
    if(!await diagnosticPageMatches(run,data,offset,limit,mark))
      throw new Error("The diagnostic page does not match this result. Reopen and replay it before inspecting observations.");
    if(!target.isConnected||target.request!==request)return;
  }catch(err){
    if(!target.isConnected||target.request!==request)return;
    target.innerHTML='<p class="notice" role="alert" tabindex="-1">'+esc(err.message)+'</p>';
    target.querySelector("p").focus();
    return;
  }
  const rows=data.items;
  const {choices,note}=openRecord&&!mark?rowOrigins(rows,run.recipe,offset):{choices:[],note:""};
  const inspected=row=>run.recipe.method==="ols1@1.0.0"?row:null;
  const association=run.result.estimates.pairs&&["spearman","pearson","covariance"].includes(run.recipe.method.split("@")[0]);
  const groups=pagePlotGroups(run,rows);
  const more=data.nextOffset!==undefined;
  target.innerHTML=(mark?'<h3 id="locatedRow" tabindex="-1">Record '+esc(mark.record)+' · diagnostic position '+esc(mark.position)+'</h3>'+
    '<div class="actions">'+(openRecord?button("inspectInput","Inspect input record "+mark.record):"")+
    button("backToOverview","Back to overview")+'</div>':"")+
    '<p id="diagnosticPosition" tabindex="-1">'+
    (rows.length?'Showing '+rows.length+' diagnostic '+(rows.length===1?"row":"rows")+' from position '+(offset+1)+' of '+data.total+'.':
      'No rows at this position. There are '+data.total+' diagnostic rows.')+'</p>'+note+
    (rows.length>4&&(offset||more)?'<div class="actions pager">'+
      (offset?button("topBack","Previous diagnostic page"):"")+(more?button("topNext","Next diagnostic page"):"")+'</div>':"")+
    (choices.length?'<div class="actions">'+select("detailRecord","Source of a diagnostic row",choices)+
      button("detailSource","Open input record")+'</div>':"")+
    (association?'<div id="pairPage"></div>':"")+
    (association?"":diagnosticPlots(run,rows,groups))+
    (rows.length?diagnosticTable(run,rows,offset):"")+
    pager("details",offset,more);
  if($("#plotGroup")){
    const control=$("#plotGroup");
    control.setAttribute("aria-controls","pagePlots");
    control.onchange=()=>{
      const group=groups[control.selectedIndex];
      const points=rows.filter(p=>p.group===group);
      $("#pagePlots").innerHTML=groupPlot(run,group,points,pageCharts(run,points));
    };
  }
  const page=$("#pairPage");
  if(page){
    page.points=rows;
    page.innerHTML=pairPlot(run.result.estimates,run.recipe.method.split("@")[0],rows,Number($("#pairChoice")?.value||0));
  }
  $("#position").value=offset+1;
  if(choices.length)bind("#detailSource",event=>{
    const ordinal=Number($("#detailRecord").value);
    return openRecord(ordinal,inspected(rows.find(row=>row.record===ordinal)),event.currentTarget);
  });
  const next=()=>diagnosticPage(run,data.nextOffset,null,openRecord,[...trail,offset]);
  const previous=()=>diagnosticPage(run,trail.at(-1)??Math.max(0,offset-limit),null,openRecord,trail.slice(0,-1));
  for(const id of ["#top","#details"]){
    if($(id+"Next"))bind(id+"Next",next);
    if($(id+"Back"))bind(id+"Back",previous);
  }
  if(mark){
    if(openRecord)bind("#inspectInput",event=>openRecord(mark.record,inspected(rows[0]),event.currentTarget));
    bind("#backToOverview",()=>mark.origin.isConnected?mark.origin.focus():$("#scanFit").focus());
    $("#locatedRow").focus();
  }else $("#diagnosticPosition").focus();
}
