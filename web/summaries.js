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

// A matrix has a single set of contributing records. Check every pair
// against the saved axes, even those beyond the first page.
function validAssociation(p,kind,infer,n){
  const range=x=>Number.isFinite(x)&&Math.abs(x)<=1;
  if(!p||p.n!==n||!Number.isFinite(p.estimate)||typeof p.unit!=="string"||!p.unit)return false;
  if(!infer&&["p","logP","interval","df"].some(k=>k in p))return false;
  if(kind==="covariance")return p.divisor===n-1&&!("roundedToBoundary" in p);
  const endpoint=Math.abs(p.estimate)===1;
  if(p.unit!=="1"||!range(p.estimate)||("roundedToBoundary" in p&&(!endpoint||p.roundedToBoundary!==true)))return false;
  const exact=endpoint&&!p.roundedToBoundary;
  if(kind==="spearman")
    return p.rank==="average"&&Array.isArray(p.ties)&&p.ties.length===2&&
      p.ties.every(t=>naturalCount(t)&&t<=n-2)&&p.orderComparison===(p.estimate<0?"reversed":"same")&&
      naturalCount(p.differentRanks)&&p.differentRanks<=n&&(p.differentRanks===0)===exact;
  if(!infer)return true;
  if(exact||n<4)return p.interval===null&&typeof p.reason==="string"&&p.reason.length>0&&
    !["p","logP","df"].some(k=>k in p);
  return p.df===n-2&&p.null===0&&p.alternative==="two-sided"&&p.intervalType==="Fisher z, 95%"&&
    validCountInterval(p,range)&&p.interval[0]<=p.interval[1]&&
    (p.p===null?Number.isFinite(p.logP)&&p.logP<0&&p.tail==="Below normal binary64 range":
      Number.isFinite(p.p)&&p.p>0&&p.p<=1);
}

function associationComparison(diff,tables){
  if(!comparableSummaries(diff,["covariance@1.0.2","pearson@1.0.4","spearman@1.0.1"]))return "";
  const {columns:ids,inference}=diff.recipes[0],kind=diff.methods[0].split("@")[0];
  const rank=kind==="spearman",cov=kind==="covariance";
  if(!Array.isArray(ids)||ids.length<2||ids.length>16||new Set(ids).size!==ids.length||
     (inference&&(kind!=="pearson"||ids.length!==2)))return "";
  const both=[diff.before,diff.after],schema=new Map(diff.schemas[0].columns.map(c=>[c.id,c.unit||""]));
  const size=ids.length*(ids.length-1)/2;
  for(const [i,e] of both.entries()){
    const {total,selected,used}=diff.counts[i];
    if(![total,selected,used].every(naturalCount)||used<2||used>selected||selected>total||
       e.mask!=="common complete cases"||!Array.isArray(e.variables)||e.variables.length!==ids.length||
       !e.axisUnits||Object.keys(e.axisUnits).length!==ids.length||
       !ids.every((id,j)=>e.variables[j]===id&&schema.has(id)&&Object.hasOwn(e.axisUnits,id)&&e.axisUnits[id]===schema.get(id))||
       !Array.isArray(e.pairs)||e.pairs.length!==size)return "";
  }
  const changes=[],stable=[],ties=[new Map(),new Map()];
  let index=0,changed=0;
  for(const [i,left] of ids.entries()){
    for(const right of ids.slice(i+1)){
      const pair=both.map(e=>e.pairs[index]);
      index++;
      for(const [side,p] of pair.entries()){
        if(!validAssociation(p,kind,inference,diff.counts[side].used)||p.left!==left||p.right!==right||
           p.unit!==pair[0].unit)return "";
        if(rank)for(const [j,id] of [left,right].entries()){
          if(ties[side].has(id)&&ties[side].get(id)!==p.ties[j])return "";
          ties[side].set(id,p.ties[j]);
        }
      }
      const [a,b]=pair;
      if(a.estimate!==b.estimate)changed++;
      (canonicalJSON(a)===canonicalJSON(b)?stable:changes).push(pair);
    }
  }
  const spec={
    id:"changedPairs",name:cov?"Sample covariances":rank?"Spearman correlations":"Pearson correlations",
    rows:[...changes,...stable],labels:([a])=>[a.left,a.right],search:"Find a variable ID",
    headers:()=>["First","Second","Unit",...countHeaders("estimate"),
      ...(rank?[...countHeaders("ties"),...countHeaders("ranks that differ")]:[])],
    cells:pair=>[reviewText(pair[0].left),reviewText(pair[0].right),pair[0].unit,
      ...pair.map(p=>p.roundedToBoundary?p.estimate+" · rounded, imperfect":p.estimate),
      ...(rank?[...pair.map(p=>p.ties.join(", ")),...pair.map(p=>p.differentRanks)]:[])]
  };
  tables.push(spec);
  const records=[["Complete records",...diff.counts.map(c=>c.used)]];
  if(cov)records.push(["Divisor",...both.map(e=>e.pairs[0].divisor)]);
  const report=size===1?(changed?"The estimate changed.":"The stored estimates agree."):
    "Estimates changed for "+changed+" of "+size+" pairs."+(changes.length&&stable.length?" Pairs with changes appear first.":"");
  let text=countPair("Shared observations within each run",records)+
    '<p>Each run uses its complete records across all chosen variables. '+report+'</p>';
  if(rank)text+='<p>Ties count repeated observations beyond the first, in column order. The last two columns count unequal average ranks within each run. For a negative coefficient the second order is reversed first.</p>';
  if(changes.length>changed)text+='<p>Some estimates match even though other details changed. Check sample sizes, ranks and rounding.</p>';
  if(inference){
    const tests=both.map(e=>e.pairs[0]),fields=f=>tests.map(p=>p.interval?f(p):"Withheld");
    text+=countPair("Uncertainty for each correlation",[
      ["Degrees of freedom",...fields(p=>p.df)],["Fisher z · 95%",...fields(countInterval)],
      ["Two-sided p",...fields(probabilityText)],["Decision",...tests.map(p=>p.interval?"Tested against zero":p.reason)]
    ])+'<p>Each test concerns its own population correlation. Neither tests the change between runs.</p>';
  }
  return text+countSection(spec);
}
