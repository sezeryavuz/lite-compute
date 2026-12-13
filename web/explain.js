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
const written=x=>x==null?"missing":String(x);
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
function editCaption(diff){
  const report=diff.rowChanges;
  if(!report)return "";
  const {changed,edits,alignment,key,skipped}=report;
  let html='<p>'+esc(changed)+' '+(changed===1?'edit':'edits')+' in comparable fields and row positions'+
    (alignment==="unique"?' · matched by <b>'+esc(key)+'</b>':'')+'.</p>';
  if(skipped.length)html+='<p>Review these shared columns separately. Their definitions differ.</p>'+
    table(["Column","Changed definition"],skipped.map(c=>[c.column,c.reason]));
  if(edits.some(r=>r.beforeClipped||r.afterClipped))html+='<p>Long text shows its first 256 characters. The full values differ even when their prefixes match.</p>';
  return html;
}
function explainDifference(diff){
  const {before,after,differences:layers,first}=diff;
  const has=key=>layers.includes(key);
  const edits=diff.rowChanges?.edits||[];
  const incompatible=["sourceIdentity","schema","units","categories","mapping","design","contrast","formula","method","uncertainty"].some(has)||
    before.unit!==after.unit || before.slope?.unit!==after.slope?.unit||before.intercept?.unit!==after.intercept?.unit;
  const bytesOnly=has("raw")&&!has("sourceValues")&&!has("typed");
  const changes=edits.length?edits:bytesOnly?diff.sampleEdits:[];
  const record=changes[0];
  const population=diff.counts.map((c,i)=>[i?"Current":"Reference",diff.methods[i],smallID(diff.versions[i]),c.total,c.selected,c.used]);
  let evidence=first?'<p>'+esc(reasons[first])+'</p>':'<p>All compared layers match.</p>';
  if(bytesOnly)evidence+='<p>The ordered typed values match despite different source bytes.</p>';
  if(record?.operation){
    const description={
      added:"Current row "+record.otherRecord+" was added.",
      removed:"Reference row "+record.record+" was removed.",
      moved:"Reference row "+record.record+" moved to row "+record.otherRecord+"."
    };
    evidence+='<p class="edit">'+esc(description[record.operation])+'</p>';
  }else if(record&&!bytesOnly&&(record.beforeClipped||record.afterClipped)){
    evidence+='<p class="edit">Record '+esc(record.record)+' · '+esc(measureName(diff,record.column))+' changed. Review the full text in the source files.</p>';
  }else if(record&&!bytesOnly){
    evidence+='<p class="edit">Record '+esc(record.record??record.otherRecord)+' · '+esc(measureName(diff,record.column))+
      ' changed from <b>'+esc(written(record.before))+'</b> to <b>'+esc(written(record.after))+'</b>.</p>';
  }
  if(has("units")){
    const rows=diff.schemas[0].columns.flatMap(a=>{
      const b=diff.schemas[1].columns.find(c=>c.id===a.id);
      return b&&a.unit!==b.unit?[[a.name,a.unit,b.unit]]:[];
    });
    if(rows.length)evidence+=table(["Measure","Reference unit","Current unit"],rows);
  }
  if(has("predicate")||has("missing")){
    evidence+=details("Selection and missing-value changes",diff.recipes.map(r=>({where:r.where||[],missing:r.missing||"stop"})));
  }
  if(incompatible){
    evidence+='<p class="notice">The measurement or analysis definition changed. Review the two estimates separately before comparing their magnitudes.</p>';
  }else if(before.slope&&after.slope&&before.intercept&&after.intercept&&(has("core")||has("typed")||has("used"))){
    evidence+=lineDifference(before,after,has("used"));
  }else if(has("estimates")&&typeof before.estimate==="number"&&typeof after.estimate==="number"){
    const a=before.estimate,b=after.estimate,unit=after.unit?" "+esc(after.unit):"";
    if(a===b)evidence+='<p>Estimate stayed at '+fmt(a)+unit+'.</p>';
    else if(fmt(a)===fmt(b))evidence+='<p>Estimate changed from '+esc(a)+' to '+esc(b)+unit+'. The two values round to the same value at display precision.</p>';
    else evidence+='<p>Estimate changed from '+fmt(a)+' to '+fmt(b)+unit+'.</p>';
  }
  if(layers.length){
    if(has("used")||has("method")||has("mapping")||has("design")){
      evidence+=table(["Run","Method","Version","Present","Selected","Used"],population);
    }
    if(has("exclusions"))evidence+=details("Exclusion decisions",diff.exclusions);
    evidence+=editCaption(diff);
    if(changes.length)evidence+='<details><summary>'+ (bytesOnly?"Preview spelling differences":"Changed positions")+'</summary>'+
      table(["Reference row","Current row","Column","Reference","Current"],changes.map(r=>[
        r.record??"absent",r.otherRecord===undefined?r.record:(r.otherRecord??"absent"),
        r.operation?"Row "+r.operation:measureName(diff,r.column),
        r.record==null?"—":editValue(r,"before"),r.otherRecord===null?"—":editValue(r,"after")
      ]))+
      (diff.rowChanges?.truncated?"<p>Showing the first 64 edits, in reference order followed by new rows.</p>":"")+'</details>';
    evidence+='<p>'+esc(diff.basis)+'</p>';
    if((["raw","units","mapping","method","predicate","missing","design","formula","contrast"].filter(has).length>1)||edits.length>1){
      evidence+='<p class="notice">Several decisions or values changed. Rerun with one change at a time to check its contribution.</p>';
    }
  }
  return panel('<span class="kicker">First difference · '+esc(first||"none")+'</span><h2>What changed?</h2>'+
    evidence+(layers.length?'<details><summary>'+layers.length+' differing layers</summary><ol>'+
        layers.map(k=>'<li>'+esc(reasons[k]||k)+'</li>').join("")+'</ol></details>':"")+
    details("Compare all layers",diff));
}
async function selectReference(r,offset=0){
  const box=$("#comparison");
  const {items}=await get("/runs?dataset="+r.dataset+"&offset="+offset+"&limit=11");
  if(!box.isConnected)return;
  const rows=items.slice(0,10).filter(x=>x.id!==r.id);
  box.innerHTML=panel('<h2>Choose a reference</h2><p>Current run · '+esc(runName(r))+'</p>'+
    (rows.length?select("reference","Reference run",rows.map(x=>[x.id,runName(x)+" · "+dayStamp(x.created)]))+
      button("checkDifference","Compare with current",true):"<p>No other saved runs on this page.</p>")+
    pager("ref",offset,items.length>10)+'<div id="difference"></div>');
  turnPage("ref",offset,10,n=>selectReference(r,n));
  if(!rows.length)return;
  const reference=$("#reference"),target=$("#difference");
  reference.onchange=()=>target.replaceChildren();
  bind("#checkDifference",async()=>{
    const id=reference.value;
    const diff=await get("/runs/"+id+"/compare?with="+r.id);
    if(!target.isConnected||reference.value!==id)return;
    target.innerHTML=explainDifference(diff);
    target.scrollIntoView({block:"nearest"});
  });
  reference.focus();
}

const warnings={
  MISSING_PAIR:"At least one selected pair was incomplete.",MISSING_VALUE:"A required value was absent.",
  MISSING_VALUES:"The chosen rule omitted missing values.",SMALL_N:"At least one sample has fewer than ten observations.",
  PERFECT_FIT:"Every used point lies on the fitted line. This does not establish predictive accuracy.",
  CONSTANT_RESPONSE_R2_UNDEFINED:"The response is constant, so R² is undefined.",
  INTERCEPT_EXTRAPOLATION:"Zero falls outside the observed predictor range.",
  NARROW_RANGE:"The predictor range is very narrow.",ROUNDED_TO_ZERO:"One nonzero estimate rounds to zero at six decimal places.",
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
  DISTRIBUTION_COMPARISON:"Interpret this rank comparison in terms of the distributions. A difference in medians requires additional shape assumptions.",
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
  const xLabel=axis.horizontal||xKey,yLabel=axis.vertical||yKey;
  const [left,right]=axisRange(loX,hiX),[bottom,top]=axisRange(loY,hiY);
  const zero=loY<0&&hiY>0?'M26 '+y(0)+'H334':"";
  return '<figure class="diagnostic"><h3>'+esc(title)+'</h3><svg viewBox="0 0 360 132" role="img" aria-label="'+esc(title+' · '+yLabel+' by '+xLabel)+'">'+
    '<path d="M26 12V121H334'+zero+'" fill="none" stroke="currentColor" stroke-opacity=".55"/>'+
    pairs.map(p=>'<circle cx="'+x(p[0])+'" cy="'+y(p[1])+'" r="'+(p[2]?5:3.5)+'" fill="'+(p[2]?"var(--accent)":"var(--teal)")+'"/>').join("")+
    '</svg><figcaption>Horizontal · '+esc(xLabel)+' from '+esc(left)+' to '+esc(right)+
    '<br>Vertical · '+esc(yLabel)+' from '+esc(bottom)+' to '+esc(top)+'.</figcaption></figure>';
}
function diagnosis(result){
  const rows=result.diagnostics;
  if(!rows?.length)return "";
  return '<details id="diagnose"><summary>Inspect diagnostic rows</summary>'+
    '<p>Use the position in the diagnostic file to jump to a page. Each record number locates the original observation in this version.</p>'+
    field("position","Start at diagnostic position",1,"number")+button("readPage","Show rows")+
    '<div id="diagnosticRows"></div></details>';
}
async function diagnosticPage(run,offset){
  const target=$("#diagnosticRows");
  const {items}=await get("/runs/"+run.id+"/diagnostics?limit=41&offset="+offset);
  if(!target.isConnected)return;
  const rows=items.slice(0,40);
  const keys=Array.from(new Set(rows.flatMap(Object.keys)));
  const association=run.result.estimates.pairs&&["spearman","pearson","covariance"].includes(run.recipe.method.split("@")[0]);
  const e=run.result.estimates;
  const tagged=(label,u)=>u?label+" ("+u+")":label;
  const residual={vertical:tagged("residual",intervalUnit(e.unit))};
  const chart=association?"" :keys.includes("residual")?
    diagnosticChart(rows,"x","residual","Residual by predictor",{...residual,horizontal:tagged(run.recipe.x,e.xUnit)})+
    diagnosticChart(rows,"fitted","residual","Residual by fitted value",{...residual,horizontal:tagged("fitted",e.unit)})+
    diagnosticChart(rows,"record","residual","Residual by record",residual)+
    diagnosticChart(rows,"normalQuantile","residual","Residual by normal quantile",residual)+
    diagnosticChart(rows,"leverage","cook","Cook’s distance by leverage"):
    diagnosticChart(rows,"x","y","Paired values")+
    diagnosticChart(rows,"normalQuantile","value","Value by normal quantile",{vertical:tagged("value",e.locationUnit||e.unit)})+
    diagnosticChart(rows,"record","value","Value by record",{vertical:tagged("value",e.locationUnit||e.unit)});
  target.innerHTML='<p>Showing '+rows.length+' diagnostic rows from position '+(offset+1)+'.</p>'+
    (association?'<div id="pairPage"></div>':"")+
    (chart?'<p>These charts show this page only. Larger orange points flag observations for review. Repeated coordinates overlap.</p><div class="fields">'+chart+'</div>':"")+
    (rows.length?table(keys,rows.map(p=>keys.map(k=>p[k]!=null&&typeof p[k]==="object"?JSON.stringify(p[k]):p[k]))):"")+
    pager("details",offset,items.length>40);
  const page=$("#pairPage");
  if(page){
    page.points=rows;
    page.innerHTML=pairPlot(run.result.estimates,run.recipe.method.split("@")[0],rows,Number($("#pairChoice")?.value||0));
  }
  $("#position").value=offset+1;
  turnPage("details",offset,40,n=>diagnosticPage(run,n));
}
