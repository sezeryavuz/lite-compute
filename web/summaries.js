// SPDX-License-Identifier: Apache-2.0
"use strict";

// These comparisons read the stored estimates. They never re-form a family
// or recompute a statistic from a sample of the displayed observations.
function comparableSummaries(diff,filtered,fixed=[]){
  const {methods,recipes,counts,schemas,differences}=diff;
  if(![methods,recipes,counts,schemas].every(v=>Array.isArray(v)&&v.length===2)||
      methods[0]!==methods[1]||recipes.some((r,i)=>r.method!==methods[i])||
      canonicalJSON(schemas[0])!==canonicalJSON(schemas[1])||
      diff.reviewLevels||diff.reviewFilter||diff.reviewSampling||diff.reviewUnits||diff.reviewKeys||diff.reviewSpread)
    return false;
  const grouped=filtered.includes(methods[0]);
  if(!grouped&&!fixed.includes(methods[0]))return false;
  const allowed=new Set(["raw","sourceValues","typed","core","estimates","summary","diagnostics","warnings"]);
  if(grouped){
    for(const k of ["predicate","missing","selected","used","counts","exclusions","recipe"])allowed.add(k);
    if(changedIntent(recipes))allowed.add("uncertainty");
  }
  if(differences.some(key=>!allowed.has(key)))return false;
  const settings=recipes.map(r=>{
    const copy={...r};
    if(grouped){
      delete copy.where;
      delete copy.missing;
      delete copy.exploratory;
    }
    return canonicalJSON(copy);
  });
  return settings[0]===settings[1];
}

function summaryComparison(diff){
  const grouped=["moments@1.0.0","describe@1.0.2"];
  if(!comparableSummaries(diff,grouped,["holm@1.0.0","bh@1.0.1"]))return "";
  return grouped.includes(diff.methods[0])?groupSummary(diff):familySummary(diff);
}

function groupSummary({before,after,recipes,counts}){
  const ordered=recipes[0].method==="describe@1.0.2";
  const {unit,spreadUnit,varianceUnit,ddof}=before;
  if(!unit||!spreadUnit||!varianceUnit||![0,1].includes(ddof)||after.unit!==unit||
      after.spreadUnit!==spreadUnit||after.varianceUnit!==varianceUnit||after.ddof!==ddof)return "";
  const groups=[before,after].map(e=>new Map(Object.entries(e.groups||{})));
  for(const [i,side] of groups.entries()){
    if(!side.size||side.size>20||ddof!==(recipes[i].ddof??1))return "";
    let n=0;
    for(const g of side.values()){
      if(!Number.isSafeInteger(g.n)||g.n<1||![g.min,g.mean,g.max].every(Number.isFinite)||
          g.min>g.mean||g.max<g.mean||(g.sum!==null&&!Number.isFinite(g.sum)))return "";
      const dispersion=[g.sd,g.variance];
      if(g.n<=ddof?!dispersion.every(v=>v===null):!dispersion.every(v=>Number.isFinite(v)&&v>=0))return "";
      if(ordered){
        const positions=["q1","median","q3","lowerFence","upperFence"];
        if(![g.iqr,g.mad].every(v=>Number.isFinite(v)&&v>=0)||
            !positions.every(k=>Number.isFinite(g[k]))||
            (g.relative&&![...positions,"origin"].every(k=>Number.isFinite(g.relative[k])))||
            !Number.isSafeInteger(g.outside)||g.outside<0||g.outside>g.n)return "";
      }
      n+=g.n;
    }
    if(n!==counts[i].used)return "";
  }
  const rows=[],spreads=[],labels=new Set([...groups[0].keys(),...groups[1].keys()]);
  let details="",shifted=false;
  for(const key of labels){
    const name=reviewText(key),pair=groups.map(side=>side.get(key));
    const values=(k,absent="Undefined")=>pair.map(g=>g?g[k]??absent:"No rows");
    rows.push([name,...values("n"),...values("mean"),...values("sd")]);
    const fields=[["Minimum",...values("min")],["Maximum",...values("max")],
      ["Sum",...values("sum","Withheld")],["Variance · "+varianceUnit,...values("variance")]];
    if(ordered){
      const positions=k=>pair.map(g=>{
        if(!g)return "No rows";
        if(!g.relative)return g[k];
        shifted=true;
        const offset=g.relative[k];
        return g.relative.origin+(offset<0?" − ":" + ")+Math.abs(offset);
      });
      spreads.push([name,...positions("median"),...values("iqr"),...values("outside")]);
      fields.push(["First quartile",...positions("q1")],["Third quartile",...positions("q3")],
        ["Raw MAD · "+spreadUnit,...values("mad")],["Lower fence",...positions("lowerFence")],
        ["Upper fence",...positions("upperFence")]);
    }
    details+='<h4>'+esc(name)+'</h4>'+responsiveTable("Other quantities for "+name,["Quantity","Reference","Current"],fields);
  }
  const paired=key=>["Reference "+key,"Current "+key];
  return '<h3>Centre and spread by group</h3><p>Location in '+esc(unit)+', spread in '+esc(spreadUnit)+
    '. Variance uses '+(ddof?"n − 1":"n")+'. A group with no contributing rows is marked separately.</p>'+
    whitespaceNote([...labels].map(key=>[key]))+
    responsiveTable("Group sizes and measurements",["Group",...paired("n"),...paired("mean"),...paired("SD")],rows)+
    (ordered?'<p>Outside counts observations beyond the 1.5 IQR fences. They still contribute.</p>'+
      (shifted?'<p>Read each sum or difference as a working origin and an offset. The absolute positions can round together.</p>':"")+
      responsiveTable("Medians, spread and flags",["Group",...paired("median"),...paired("IQR"),...paired("outside")],spreads):"")+
    '<details><summary>Other quantities by group</summary>'+details+'</details>';
}

function familySummary({before:a,after:b,recipes:[recipe],counts}){
  const ids=recipe.hypotheses,logged=recipe.method==="bh@1.0.1";
  if(!Array.isArray(ids)||!ids.length||ids.length>1000||new Set(ids).size!==ids.length)return "";
  const probability=p=>Number.isFinite(p)&&p>0&&p<=1;
  for(const [i,e] of [a,b].entries()){
    if(Boolean(recipe.marginal)!==Boolean(e.marginal))return "";
    const m=e.marginal;
    if(m&&(m.level!==0.95||m.source!=="supplied"||m.unit!==a.marginal?.unit||
        !Array.isArray(m.bounds)||m.bounds.length!==ids.length||
        !m.bounds.every(pair=>Array.isArray(pair)&&pair.length===2&&pair.every(Number.isFinite)&&pair[0]<=pair[1])))return "";
    if(e.size!==ids.length||e.family!==recipe.family||e.criterion!==(logged?"FDR":"family-wise error")||
        counts[i].total!==e.size||counts[i].used!==e.size||counts[i].selected!==e.size||
        ![e.ids,e.raw,e.adjusted].every(v=>Array.isArray(v)&&v.length===e.size)||
        (e.logAdjusted&&(!logged||!Array.isArray(e.logAdjusted)||e.logAdjusted.length!==e.size||
          e.tail!=="Below normal binary64 range"))||
        !ids.every((id,j)=>id===e.ids[j]&&probability(e.raw[j])&&
          (e.adjusted[j]===null?Number.isFinite(e.logAdjusted?.[j])&&e.logAdjusted[j]<0:
            probability(e.adjusted[j])&&e.logAdjusted?.[j]==null)))return "";
  }
  const adjusted=(e,i)=>e.adjusted[i]??("ln p = "+e.logAdjusted[i]);
  const rows=[],bounds=[];
  let raw=0,changed=0,others=0;
  for(const [i,id] of ids.entries()){
    const x=a.raw[i],y=b.raw[i],p=adjusted(a,i),q=adjusted(b,i);
    if(x!==y)raw++;
    if(p!==q){
      changed++;
      if(x===y)others++;
    }
    if(x!==y||p!==q)rows.push([reviewText(id),x,y,p,q]);
    if(recipe.marginal){
      const limits=pairedIntervals(a.marginal.bounds[i],b.marginal.bounds[i]);
      if(limits[0]!==limits[1])bounds.push([reviewText(id),...limits]);
    }
  }
  const columns=["Hypothesis","Reference p","Current p","Reference adjusted","Current adjusted"];
  const tests=n=>n+(n===1?" test":" tests");
  return '<h3>Changes across the family</h3><p>'+esc(reviewText(recipe.family))+' · '+tests(ids.length)+
    ' in the same declared order. Check that the source rows still correspond to those tests.</p>'+
    '<p>Original probabilities changed for '+tests(raw)+'. Adjusted probabilities changed for '+tests(changed)+
    ', including '+others+' with unchanged input. The adjustment uses the whole family.</p>'+
    (a.logAdjusted||b.logAdjusted?'<p>Read ln p as the natural logarithm of a positive adjusted probability.</p>':"")+
    (rows.length?responsiveTable("Changed probabilities",columns,rows.slice(0,12)):"")+
    (rows.length>12?'<details><summary>Remaining '+(rows.length-12)+' changes</summary>'+
      responsiveTable("Other changed probabilities",columns,rows.slice(12))+'</details>':"")+
    (bounds.length?'<p>Supplied 95% intervals are marginal. Units · '+esc(a.marginal.unit)+'.</p>'+
      responsiveTable("Changed marginal intervals",["Hypothesis","Reference","Current"],bounds):"");
}
