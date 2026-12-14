// SPDX-License-Identifier: Apache-2.0
"use strict";

function studySample(id,title,description,action,art){
  const required={motion:motionRecipe.method,assay:assayRecipe.method,factor:factorRecipe.method};
  const method=required[id];
  return '<article class="story"><svg viewBox="0 0 126 58" aria-hidden="true">'+art+'</svg>'+
    '<h3>'+esc(title)+'</h3><p>'+esc(description)+'</p>'+
    (selectedMethods.has(method)?button(id,action):'<p>'+esc(method)+' unavailable on this installation.</p>')+'</article>';
}
function samples(){
  const circle=(x,y)=>'<circle cx="'+x+'" cy="'+y+'" r="4" fill="var(--teal)" stroke="var(--paper)" stroke-width="1.5"/>';
  const path=d=>'<path d="'+d+'" fill="none" stroke="var(--accent)" stroke-width="2"/>';
  const line=path("M6 52L110 4")+[0,1,2,3,4].map(i=>circle(10+i*24,50-i*11)).join("");
  const groups=path("M12 16H68 M44 42H108")+
    [20,42,60].map(x=>circle(x,16)).join("")+[50,64,88,100].map(x=>circle(x,42)).join("");
  const model='<path d="M48 3V55" stroke="currentColor" stroke-dasharray="3 3"/>'+
    [97,62,23].map((x,i)=>path("M"+(x-11)+" "+(10+i*19)+"h22")+circle(x,10+i*19)).join("");
  return '<details class="examples" open><summary>Explore a worked study</summary><div class="stories">'+
    studySample("motion","Motion study","Fit five measured pairs. Correct one reading and compare the slopes.","Open Motion sample",line)+
    studySample("assay","Group comparison","Reconcile two units, review missing values and compare independent arms.","Open Assay sample",groups)+
    studySample("factor","Factorial regression","Inspect coefficients and residuals from 120,000 simulated observations.","Open Factorial sample",model)+
    '</div></details>';
}
function pager(id,offset,more){
  return '<div class="actions pager">'+(offset?button(id+"Back","Previous"):"")+
    (more?button(id+"Next","Next"):"")+'</div>';
}
function turnPage(id,offset,n,fn){
  if($("#"+id+"Back"))bind("#"+id+"Back",()=>fn(Math.max(0,offset-n)));
  if($("#"+id+"Next"))bind("#"+id+"Next",()=>fn(offset+n));
}
const dayStamp=seconds=>new Date(seconds*1000).toISOString().slice(0,10);
const smallID=id=>id.slice(0,8);
const sizeLabel=v=>v.table.rows.toLocaleString("en")+" rows · "+v.table.schema.columns.length+" columns";
function rightsSummary(rights){
  return [["Metadata","metadata"],["Results","results"],["Row details","rows"],["Original files","originals"]]
    .filter(([,key])=>rights[key]).map(([label])=>label).join(" · ")||"No sharing permissions";
}

async function library() {
  show('<div class="row"><div>'+heading("Research library","Your studies")+'</div>'+button("import","Import a table",true)+'</div>'+
    (!hasColumnar()?columnarOff:!components.has("statistics")?'<p class="notice">Table preparation is enabled. Only exact CSV methods can run on this installation.</p>':"")+
    panel('<h2>Saved datasets</h2><form id="search"><div class="query">'+
      label("Search this library",'<input type="search" name="q" maxlength="512" placeholder="Titles, authors, IDs, columns or units">')+
      '<button>Search</button></div><details><summary>Filter local studies</summary>'+
      '<div class="fields">'+field("creator","Creator")+field("tag","Tag")+
      select("rights","Permissions",[["","All permissions"],["private","No sharing"],["metadata","Metadata"],["results","Results"],["rows","Row details"],["originals","Original files"],["fetch","Acquisition"]])+
      select("format","Table format",[["","All formats"],["csv@1.0.0","Exact CSV"],["csv","CSV"],["tsv","TSV"],["json","JSON"],["jsonl","JSONL"],["parquet","Parquet"]])+
      select("compatible","Compatible method",[["","Any method"]])+
      label("Saved Zenodo record ID",'<input type="text" id="recordId" inputmode="numeric" pattern="[1-9][0-9]{0,17}" maxlength="18" aria-describedby="recordHelp" autocomplete="off">')+
      select("owner","Owner",[["owner","This installation"]])+field("from","Created from","","date")+field("to","Through","","date")+
      '</div><p id="recordHelp">Use a complete record number from a frozen file receipt. This filter searches only this library.</p>'+
      '<p>Compatibility uses the column types and units. Review the population and design before running.</p>'+
      '<div class="actions"><button>Apply filters</button>'+button("resetFilters","Clear filters")+'</div></details></form>'+
      '<div id="catalogue" aria-live="polite">Loading…</div>')+samples());
  if($("#motion"))bind("#motion",()=>motion());
  if($("#assay"))bind("#assay",()=>workedExample("Assay"));
  if($("#factor"))bind("#factor",()=>workedExample("Factorial"));
  bind("#import",()=>importTable());
  bind("#search",e=>{
    const query=new URLSearchParams();
    const term=e.target.elements.q.value.trim();
    if(term)query.set("q",term);
    for(const id of ["creator","tag","rights","format","compatible","recordId","from","to","owner"]){
      const value=$("#"+id).value.trim();
      if(value)query.set(id==="compatible"?"method":id,value);
    }
    return datasetPage(query);
  },"submit");
  bind("#resetFilters",()=>library());
  const control=$("#compatible");
  const [methods]=await Promise.all([get("/methods"),datasetPage(new URLSearchParams())]);
  if(control.isConnected){
    for(const m of methods.items)if(m.available)control.add(new Option(m.name,m.id));
  }
}

async function datasetPage(filters,offset=0){
  const list=$("#catalogue");
  const query=new URLSearchParams(filters);
  const filtered=[...query.keys()].some(k=>k!=="owner");
  query.set("limit","7");query.set("offset",String(offset));
  const marker=document.createElement("p");
  marker.textContent="Loading…";
  list.replaceChildren(marker);
  const {items}=await get("/datasets?"+query).catch(e=>{
    if(marker.isConnected)marker.textContent="Unable to load saved datasets. Review the filters and try again.";
    throw e;
  });
  if(!marker.isConnected)return;
  const rows=items.slice(0,6);
  list.innerHTML=(rows.length?rows.map((d,i)=>
    '<article class="entry"><div><div class="actions">'+button("dataset"+i,d.title)+'<span class="tag">'+esc(smallID(d.id))+'</span></div>'+
    (d.description?'<p>'+esc(d.description)+'</p>':"")+
    '<p>'+esc(d.rights.creator)+' · '+esc(d.rights.source)+' · '+dayStamp(d.created)+'</p></div>'+
    '<div><strong>'+esc(d.rights.license)+'</strong><p>'+esc(rightsSummary(d.rights))+'</p></div></article>').join(""):
    '<p class="empty">'+(filtered?"No matching datasets. Review filters or clear them to see your library.":"No saved datasets yet. Start with a worked study or a permitted local file.")+'</p>')+
    pager("ds",offset,items.length>6);
  rows.forEach((d,i)=>bind("#dataset"+i,()=>versions(d,filters.get("recordId")||"")));
  turnPage("ds",offset,6,n=>datasetPage(filters,n));
}

async function versions(dataset,record=""){
  show('<div class="row"><div>'+heading("Study · "+smallID(dataset.id),dataset.title)+'</div>'+button("backLibrary","All studies")+'</div>'+
    '<p>'+esc(dataset.rights.creator)+' · '+esc(dataset.rights.citation)+'</p>'+
    '<div class="split"><div><div id="drafts" hidden></div>'+panel('<h2>Immutable versions</h2><div id="versions">Loading…</div>')+
    panel('<h2>Permissions</h2><p>'+esc(rightsSummary(dataset.rights))+' · '+esc(dataset.rights.audience)+'</p>'+
      details("Rights and citation",dataset.rights)+button("removeReview","Review withdrawal or deletion"))+'</div>'+
    '<div>'+panel('<h2>Run history</h2><div id="history">Loading…</div>')+
    '<details><summary>Inspect jobs</summary><div id="attempts">Loading…</div></details></div></div>');
  bind("#removeReview",()=>deletionReview(dataset));
  bind("#backLibrary",()=>library());
  await Promise.all([draftPage(dataset),versionPage(dataset,0,record),runPage(dataset),jobPage(dataset)]);
}
// Panels are independent. An unavailable page must leave a way to retry
// that page without discarding other history or re-submitting any job.
async function studyEntries(box,path,label,retry,valid){
  const current=beginRead(box),pending=document.createElement("p");
  pending.setAttribute("role","status");
  pending.textContent="Loading "+label.toLowerCase()+"…";
  box.replaceChildren(pending);
  try{
    const page=await get(path);
    if(!current())return;
    if(!Array.isArray(page?.items)||!valid(page))
      throw new Error("The list of "+label.toLowerCase()+" is unavailable.");
    return page;
  }catch(err){
    if(!current()||err.abandoned)return;
    box.hidden=false;
    pending.textContent=label+" unavailable.";
    const id="retry"+box.id;
    box.insertAdjacentHTML("beforeend",button(id,"Retry "+label.toLowerCase()));
    bind("#"+id,retry);
    throw err;
  }
}
const studyID=id=>typeof id==="string"&&/^[A-Z2-7]{26}$/.test(id);
const studyNumber=n=>Number.isSafeInteger(n)&&n>=0;
const uniqueEntries=(rows,limit)=>rows.length<=limit&&rows.every(r=>studyID(r?.id))&&
  new Set(rows.map(r=>r.id)).size===rows.length;

async function draftPage(d,offset=0){
  const box=$("#drafts");
  const page=await studyEntries(box,"/datasets/"+d.id+"/drafts?limit=4&offset="+offset,
    "Drafts",()=>draftPage(d,offset),({items})=>uniqueEntries(items,4)&&items.every(u=>
      (!("parent" in u)||studyID(u.parent))&&studyNumber(u.bytes)&&typeof u.sha256==="string"&&
      /^[0-9a-f]{64}$/.test(u.sha256)&&typeof u.state==="string"&&studyNumber(u.expires)));
  if(!page||!box.isConnected)return;
  const {items}=page;
  if(!offset&&!items.length){box.hidden=true;box.replaceChildren();return}
  const rows=items.slice(0,3);
  box.innerHTML=panel('<h2>Unfinished imports</h2>'+rows.map((u,i)=>
    '<article><h3>'+esc(u.format||"Source file")+' · '+humanBytes(u.bytes)+'</h3>'+
    '<p>'+esc(u.state)+(u.parent?' · corrects '+esc(smallID(u.parent)):"")+' · expires '+esc(new Date(u.expires*1000).toLocaleString())+'</p>'+
    '<p class="examplesText">SHA-256 · '+esc(u.sha256)+'</p>'+
    button("draft"+i,"Review "+smallID(u.id))+'</article>').join("")+
    pager("drafts",offset,items.length>3));
  box.hidden=false;
  rows.forEach((u,i)=>bind("#draft"+i,()=>resumeDraft(d,u)));
  turnPage("drafts",offset,3,n=>draftPage(d,n));
}
function reviewBadge(item){
  const labels=[];
  if(item.reviewUnits)labels.push("review shared unit labels");
  if(item.reviewKeys)labels.push("review matching keys");
  if(item.reviewSpread)labels.push("review grouped spread");
  if(item.reviewAnnotations)labels.push("review missing reasons and time offsets");
  return labels.length?'<p class="notice">Inspect only · '+labels.join(" · ")+'</p>':"";
}
function versionEntries({items,nextOffset},d,offset,record){
  return uniqueEntries(items,4)&&(nextOffset==null||items.length>0&&nextOffset===offset+items.length)&&
    items.every(v=>v.dataset===d.id&&typeof v.note==="string"&&typeof v.format==="string"&&
      studyNumber(v.created)&&v.created<=8640000000000&&studyNumber(v.rows)&&studyNumber(v.columns)&&
      v.columns>0&&typeof v.original==="boolean"&&typeof v.prepared==="boolean"&&
      (record?v.original&&v.recordId===record&&typeof v.fileKey==="string"&&v.fileKey.length>0&&v.fileKey.length<=200:
        !Object.hasOwn(v,"recordId")&&!Object.hasOwn(v,"fileKey"))&&
      Array.isArray(v.fields)&&v.fields.length===Math.min(5,v.columns)&&
      v.fields.every(f=>typeof f?.name==="string"&&typeof f.unit==="string"));
}
async function reviewedVersion(summary,current){
  let v;
  try{v=await get("/versions/"+summary.id)}
  catch(err){if(current())throw err;return}
  if(!current())return;
  const schema=v?.table?.schema,cols=schema?.columns;
  if(!["id","dataset","created","note","reviewUnits","reviewKeys","reviewSpread","reviewAnnotations"].every(k=>v?.[k]===summary[k])||
    summary.original!==Boolean(v.raw?.id)||summary.prepared!==Boolean(v.material?.id)||
    (summary.recordId&&(v.origin?.recordId!==summary.recordId||v.origin?.fileKey!==summary.fileKey))||
    v.table?.rows!==summary.rows||schema?.format!==summary.format||!Array.isArray(cols)||
    cols.length!==summary.columns||summary.fields.some((f,i)=>
      f.name!==cols[i]?.name||f.unit!==(cols[i]?.unit??"")))
    throw new Error("The table does not match this version entry. Refresh the version list before opening it.");
  return v;
}
async function versionPage(d,offset=0,record=""){
  const box=$("#versions"),filter=record?"&recordId="+encodeURIComponent(record):"";
  beginRead(main);
  const page=await studyEntries(box,"/datasets/"+d.id+"/versions?view=summary&limit=4&offset="+offset+filter,
    "Versions",()=>versionPage(d,offset,record),p=>versionEntries(p,d,offset,record));
  if(!page||!box.isConnected)return;
  const {items:rows,nextOffset}=page;
  box.innerHTML=(record?'<p>Record '+esc(record)+' · original acquisitions only. Drafts, runs and jobs still cover the whole study.</p>'+
    button("showAllVersions","Show all versions"):"")+
    (rows.length?rows.map((v,i)=>'<article>'+
    reviewBadge(v)+(record?'<p>Saved file · '+esc(reviewText(v.fileKey))+'</p>':"")+
    '<span class="tag">'+esc(v.format)+'</span><h3>'+esc(v.note||"Untitled version")+'</h3>'+
    '<p>'+v.rows.toLocaleString("en")+' rows · '+v.columns+' columns · '+dayStamp(v.created)+'</p>'+
    '<p>'+v.fields.map(c=>esc(c.name)+(c.unit?' ('+esc(c.unit)+')':"")).join(" · ")+(v.columns>5?" …":"")+'</p>'+
    '<details id="reviewV'+i+'"><summary>Column review and lineage</summary><pre></pre></details>'+
    '<div class="actions">'+button("v"+i,"Open "+smallID(v.id),i===0)+button("filterRuns"+i,"Runs for version")+(v.original&&canRead(v.format)?button("replace"+i,"New version"):"")+'</div></article>').join(""):"<p>No frozen versions yet.</p>")+
    pager("versions",offset,nextOffset!=null);
  if(record)bind("#showAllVersions",()=>versionPage(d));
  rows.forEach((summary,i)=>{
    const review=$("#reviewV"+i);
    bind("#reviewV"+i,async()=>{
      const body=review.querySelector("pre"),current=beginRead(review);
      body.textContent=review.open?"Reading the current version…":"";
      if(!review.open)return;
      try{
        const v=await reviewedVersion(summary,current);
        if(v&&current()&&review.open)body.textContent=JSON.stringify({version:v.id,parent:v.parent,inputs:v.inputs,steps:v.transform,original:v.raw.sha256,origin:v.origin,schema:v.table.schema,quality:v.table.quality},null,2);
      }catch(err){
        if(!current()||!review.open)return;
        body.textContent="Refresh the version list or close and reopen this review.";
        throw err;
      }
    },"toggle");
    const open=action=>async()=>{
      const current=studyChoice(review);
      const v=await reviewedVersion(summary,current);
      if(v&&current())await action(d,v);
    };
    bind("#v"+i,open(prepare));
    bind("#filterRuns"+i,()=>runPage(d,0,summary.id));
    if(summary.original&&canRead(summary.format))bind("#replace"+i,open(importTable));
  });
  turnPage("versions",offset,4,n=>versionPage(d,n>offset?nextOffset:n,record));
}
function runPopulation(c){
  return c.total.toLocaleString("en")+" present · "+c.selected.toLocaleString("en")+
    " selected · "+c.used.toLocaleString("en")+" used";
}
function runName(r){
  return smallID(r.id)+" · "+(r.recipe?.method||r.method)+" · "+smallID(r.version)+
    " · "+runPopulation(r.result?.counts||r.counts);
}

// A version filter, history page and saved record can all be requested
// from one view. Only the latest choice in that panel may change it.
const activeReads=new WeakMap();
function beginRead(box){
  const ticket=Symbol();
  activeReads.set(box,ticket);
  return ()=>box.isConnected&&activeReads.get(box)===ticket;
}

// Opening a table, opening a run and choosing a version filter all compete
// for the same study. An inline disclosure remains local to its own row.
function studyChoice(element){
  const selected=beginRead(main);
  return ()=>element.isConnected&&selected();
}

function validHistory(items,dataset,limit,version){
  return Array.isArray(items)&&uniqueEntries(items,limit)&&items.every(r=>{
    const c=r?.counts;
    return studyID(r.version)&&r.dataset===dataset&&(!version||r.version===version)&&
      typeof r.method==="string"&&r.method.length>0&&studyNumber(r.created)&&r.created<=8640000000000&&
      c&&[c.total,c.selected,c.used].every(studyNumber)&&c.used<=c.selected&&c.selected<=c.total;
  });
}

async function savedRuns(box,dataset,offset,limit,version="",retry){
  const current=beginRead(box);
  const pending=document.createElement("p");
  pending.setAttribute("role","status");
  pending.textContent="Loading saved runs…";
  box.replaceChildren(pending);
  try{
    const page=await get("/runs?dataset="+dataset+"&offset="+offset+"&limit="+limit+(version?"&version="+version:""));
    if(!current())return;
    if(!validHistory(page?.items,dataset,limit,version))throw new Error("The list of saved runs is unavailable.");
    return page.items;
  }catch(err){
    if(!current()||err.abandoned)return;
    pending.textContent=retry?"Saved runs unavailable.":"Saved runs unavailable. Use Compare runs to retry.";
    if(retry){
      box.insertAdjacentHTML("beforeend",button("retryHistory","Retry history"));
      bind("#retryHistory",retry);
    }
    throw err;
  }
}

async function inspectSaved(box,d,row){
  const current=studyChoice(box);
  let run,v;
  try{
    [run,v]=await Promise.all([get("/runs/"+row.id),get("/versions/"+row.version)]);
  }catch(err){
    if(!current())return;
    throw err;
  }
  if(!current())return;
  if(run?.id!==row.id||run.dataset!==d.id||run.version!==row.version||v?.id!==row.version||
    v.dataset!==d.id||run.created!==row.created||run.recipe?.method!==row.method||
    ["total","selected","used"].some(k=>run.result?.counts?.[k]!==row.counts[k]))
    throw new Error("The run does not match this history entry. Refresh the study before opening it.");
  await result(run,d,v);
}

async function runPage(d,offset=0,version=""){
  const box=$("#history");
  beginRead(main);
  const items=await savedRuns(box,d.id,offset,7,version,()=>runPage(d,offset,version));
  if(!items||!box.isConnected)return;
  const rows=items.slice(0,6);
  box.innerHTML=(version?'<p>Version '+esc(smallID(version))+'</p>'+button("allRuns","Show all runs"):"")+
    (rows.length?rows.map((r,i)=>'<article><h3>'+esc(r.method)+'</h3><p>Version '+esc(smallID(r.version))+' · '+
    runPopulation(r.counts)+' · '+dayStamp(r.created)+'</p>'+
    (r.reviewLevels?'<p class="notice">Review numeric levels</p>':r.reviewFilter?'<p class="notice">Review filter precision</p>':needsPreparationReview(r)?reviewBadge(r):r.reviewSampling?'<p class="notice">Review sampling keys</p>':r.reviewTransfer?'<p class="notice">Review the original transfer</p>':
      r.verification?'<p>Recorded replay · '+esc(r.verification)+'</p>':"")+
    button("run"+i,"Inspect "+smallID(r.id))+'</article>').join(""):"<p>No saved runs here yet. Select a version to begin.</p>")+
    pager("runs",offset,items.length>6);
  if(version)bind("#allRuns",()=>runPage(d));
  rows.forEach((r,i)=>bind("#run"+i,()=>inspectSaved(box,d,r)));
  turnPage("runs",offset,6,n=>runPage(d,n,version));
}
