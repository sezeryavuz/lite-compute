// SPDX-License-Identifier: Apache-2.0
"use strict";

// Compare only the authorized saved results. Whole-table counts come
// from the run, even when the record comparison shows a short sample.
const countMethods=["profile@1.0.1","frequency@1.0.0","wilson@1.0.0","chi_square@1.0.0","fisher@1.0.1"];
const naturalCount=x=>Number.isSafeInteger(x)&&x>=0;
const countPair=(title,rows)=>responsiveTable(title,["Quantity","Reference","Current"],rows);
const countField=(both,label,k)=>[label,...both.map(e=>e[k])];
const countKey=(g,y)=>JSON.stringify([g,y]);
const changeLabels=["Reference","Current"];
const countHeaders=label=>changeLabels.map(side=>side+" "+label);
function pairedCounts(diff,tables){
  if(!comparableSummaries(diff,countMethods))return "";
  const both=[diff.before,diff.after],recipe=diff.recipes[0],kind=recipe.method.split("@")[0];
  if(diff.counts.some(({total,selected,used})=>![total,selected,used].every(naturalCount)||used>selected||selected>total))return "";
  if(kind==="profile")return profileChange(both,recipe,diff.counts,tables);
  if(kind==="wilson"){
    if(typeof recipe.event!=="string"||both.some((e,i)=>!naturalCount(e.events)||!e.denominator||
       e.denominator!==diff.counts[i].used||e.events>e.denominator||e.estimate!==e.events/e.denominator||
       !validCountInterval(e,x=>x>=0&&x<=1&&Number.isFinite(x))))return "";
    return '<h3>Event proportion</h3>'+whitespaceNote([[recipe.event]])+
      '<p>Event · '+esc(reviewText(recipe.event))+'. Each interval describes one proportion.</p>'+
      countPair("Wilson intervals",[
        countField(both,"Events","events"),countField(both,"Eligible","denominator"),
        countField(both,"Proportion","estimate"),["Wilson score · 95%",...both.map(countInterval)]
      ]);
  }
  const grids=both.map((e,i)=>countGrid(e,kind,diff.counts[i]));
  if(grids.some(x=>!x))return "";
  const sizes=countPair("Denominators",[countField(both,"Eligible","eligible"),countField(both,"Unknown","unknown")]);
  if(kind==="fisher")return compareOdds(both,recipe,sizes);
  if(kind==="chi_square"&&both.some(e=>e.df!==(e.rows.length-1)*(e.columns.length-1)||
      ![e.cramerV,e.statistic].every(x=>Number.isFinite(x)&&x>=0)))return "";
  return cellChange(both,grids,recipe,sizes,tables);
}

function validCountInterval(e,valid){
  return Array.isArray(e.interval)&&e.interval.length===2&&e.interval.every(valid);
}
const countValue=v=>v==="infinite"?"∞":String(v);
const countInterval=e=>e.interval.map(countValue).join(" to ");

function compareOdds(both,r,sizes){
  const [a,b]=both;
  const valid=x=>x==="infinite"||(Number.isFinite(x)&&x>=0);
  if(!r.fixedMargins||!Array.isArray(r.contrast)||r.contrast.length!==2||
      both.some(e=>e.rows.length!==2||e.rows.some((x,i)=>x!==r.contrast[i])||
        e.columns.length!==2||e.event!==r.event||e.event!==e.columns[0]||e.reference!==e.columns[1]||
        !valid(e.estimate)||!validCountInterval(e,valid)))return "";
  if(a.reference!==b.reference)return '<p class="notice">The reference outcome changed. Read each conditional odds ratio with its own labels.</p>';
  const direction=r.contrast.map(operandText).join(" relative to ");
  const populations=a.rows.map((group,i)=>[reviewText(group),...both.flatMap(e=>e.table[i])]);
  return '<h3>Conditional odds</h3>'+whitespaceNote([a.rows,a.columns])+
    '<p>'+esc(direction)+'. Event · '+esc(reviewText(a.event))+' · Other outcome · '+esc(reviewText(a.reference))+
    '. Each estimate conditions on its own fixed margins.</p>'+sizes+
    responsiveTable("Fixed margins",["Group",...changeLabels.flatMap(side=>[side+" events",side+" other"])],populations)+
    countPair("Conditional odds",[
      ["Odds ratio",...both.map(e=>countValue(e.estimate)+(e.boundary?" · boundary":""))],
      ["Exact 95% interval",...both.map(countInterval)],["Two-sided p",...both.map(probabilityText)]
    ]);
}

// Margin names are arbitrary text. Maps keep property names and absent
// cells distinct from literal zero counts. A declared empty category
// can be present on both sides, with no conditional denominator.
function countGrid(e,kind,counts){
  if(e.eligible!==counts.used||e.unknown!==counts.selected-counts.used)return;
  const groups=new Map(Object.entries(e.rowMargins||{})),levels=new Map(Object.entries(e.columnMargins||{}));
  const rows=new Map(groups),columns=new Map(levels),cells=new Map();
  if(rows.size>100||columns.size>10000||rows.size*columns.size>10000||
      ![...rows.values(),...columns.values()].every(naturalCount))return;
  let used=0;
  function insert(g,y,n,data){
    const key=countKey(g,y);
    if(!naturalCount(n)||cells.has(key)||!rows.has(g)||!columns.has(y)||n>rows.get(g)||n>columns.get(y))return false;
    used+=n;
    rows.set(g,rows.get(g)-n);
    columns.set(y,columns.get(y)-n);
    cells.set(key,{g,y,n,rowN:groups.get(g),columnN:levels.get(y),totalN:e.eligible,...data});
    return true;
  }
  if(kind==="frequency"){
    if(!Array.isArray(e.cells)||e.cells.length!==rows.size*columns.size)return;
    for(const {group,level,n,row,column,total} of e.cells){
      const fraction=d=>d?n/d:null;
      if(!insert(group,level,n,{row,column,total})||row!==fraction(groups.get(group))||
         column!==fraction(levels.get(level))||total!==fraction(e.eligible))return;
    }
  }else{
    const axes=(keys,index)=>Array.isArray(keys)&&keys.length===index.size&&
      keys.every(k=>index.has(k))&&new Set(keys).size===keys.length;
    if(!axes(e.rows,rows)||!axes(e.columns,columns)||rows.size<2||columns.size<2)return;
    const matrix=[e.table];
    if(kind==="chi_square")matrix.push(e.expected,e.pearsonResiduals,e.standardized);
    if(matrix.some(m=>!Array.isArray(m)||m.length!==rows.size||m.some(row=>!Array.isArray(row)||row.length!==columns.size)))return;
    for(const [i,g] of e.rows.entries()){
      for(const [j,y] of e.columns.entries()){
        const data={};
        if(kind==="chi_square"){
          for(const k of ["expected","pearsonResiduals","standardized"]){
            if(!Number.isFinite(e[k][i][j]))return;
            data[k]=e[k][i][j];
          }
          if(data.expected<5)return;
        }
        if(!insert(g,y,e.table[i][j],data))return;
      }
    }
  }
  if(used!==e.eligible||[...rows.values(),...columns.values()].some(n=>n!==0))return;
  return cells;
}

function cellChange(both,grids,recipe,sizes,tables){
  const chi=recipe.method.startsWith("chi_square@");
  const keys=new Set([...grids[0].keys(),...grids[1].keys()]);
  const counts=[],margins=[];
  for(const key of keys){
    const pair=grids.map(m=>m.get(key));
    const [a,b]=pair;
    if(!a||!b||a.n!==b.n)counts.push(pair);
    else if(a.rowN!==b.rowN||a.columnN!==b.columnN||a.totalN!==b.totalN||
       chi&&(a.expected!==b.expected||a.pearsonResiduals!==b.pearsonResiduals||a.standardized!==b.standardized))
      margins.push(pair);
  }
  let page='<h3>'+(chi?"Departures from independence":"Frequency changes")+'</h3>'+sizes;
  if(chi)page+=countPair("Independence tests",[
    countField(both,"Pearson χ²","statistic"),countField(both,"Degrees of freedom","df"),
    countField(both,"Cramér’s V","cramerV"),["p-value",...both.map(probabilityText)]
  ])+'<p>Each test describes its own table. These tests do not measure a difference between runs.</p>';
  if(!counts.length&&!margins.length)return page+"<p>All cell counts and margins stayed the same.</p>";
  const labels=pair=>{
    const {g,y}=pair[0]??pair[1];
    return [g,y];
  };
  const values=(pair,k)=>pair.map(c=>c?c[k]??"No denominator":"Absent");
  const spec={
    id:"changedCells",name:chi?"Changed cells and residuals":"Changed cells and denominators",
    rows:[...counts,...margins],labels,search:recipe.group?"Find a group or value":"Find a value",
    choice:chi?["Residuals",[["standardized","Standardized"],["pearsonResiduals","Pearson"]]]:
      ["Denominator",[["row","Row · group"],["column","Column · value"],["total","All eligible"]]],
    headers:key=>["Group","Value",...countHeaders("count"),...countHeaders(chi?"expected":key+" n"),
      ...countHeaders(chi?(key==="standardized"?"standardized":"Pearson"):key+" fraction")],
    cells:(pair,key)=>[...labels(pair).map(reviewText),...values(pair,"n"),
      ...values(pair,chi?"expected":key+"N"),...values(pair,key)]
  };
  tables.push(spec);
  return page+'<p>Changed counts or labels · '+counts.length+'. Unchanged counts with different '+
    (chi?"margins or residuals":"denominators")+' · '+margins.length+
    '. Counts and labels come first. Absent means that the group or value is missing from that table.</p>'+
    countSection(spec);
}

function profileChange(both,recipe,counts,tables){
  const names=recipe.columns,units=recipe.design?.unitKey;
  if(!Array.isArray(names)||!names.length||new Set(names).size!==names.length)return "";
  const keys=[["Selected records","records"],["Complete records","complete"]];
  if(units)keys.push(["Distinct units","distinctUnits"],["Excess records for known units","duplicates"],
    ["Unknown keys","unknownUnitKeys"]);
  for(const [i,e] of both.entries()){
    if(e.records!==counts[i].selected||counts[i].used!==e.records||
       keys.some(([,k])=>!naturalCount(e[k])||e[k]>e.records)||
       (units&&e.distinctUnits+e.duplicates+e.unknownUnitKeys!==e.records)||
       !Array.isArray(e.patterns)||!naturalCount(e.overflow)||
       names.some(name=>!naturalCount(e.missing?.[name])||e.missing[name]>e.records-e.complete))return "";
    let retained=0,complete=0;
    for(const p of e.patterns){
      if(!naturalCount(p.n)||p.n===0)return "";
      retained+=p.n;
      if(Array.isArray(p.columns)?!p.columns.length:typeof p.mask==="string"&&!p.mask.includes("1"))complete+=p.n;
    }
    if(retained+e.overflow!==e.records||(complete?complete!==e.complete:e.complete>e.overflow))return "";
  }
  const spec={
    id:"changedColumns",name:"Column completeness",rows:names,labels:id=>[id],search:"Find a column ID",
    headers:()=>["Column ID",...countHeaders("present"),...countHeaders("missing")],
    cells:id=>[id,...both.map(e=>e.records-e.missing[id]),...both.map(e=>e.missing[id])]
  };
  tables.push(spec);
  return '<h3>Record completeness</h3>'+
    countPair("Records and units",keys.map(([label,k])=>countField(both,label,k)))+
    '<p>Every selected record contributes. Complete means all chosen columns were present. '+
    'Inspect each profile for its groups and retained missing patterns.</p>'+countSection(spec);
}
