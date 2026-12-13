// SPDX-License-Identifier: Apache-2.0
"use strict";
// Local UI. All study content arrives as text, never as executable markup.
const $ = selector => document.querySelector(selector);
const main = $("main");
const escapeText = value => String(value ?? "").replace(/[&<>"']/g, c =>
  ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const esc = escapeText;
const pretty = x => esc(JSON.stringify(x,null,2));
const details = (title,x) => "<details><summary>"+esc(title)+"</summary><pre>"+pretty(x)+"</pre></details>";
const button = (id,label,primary=false) => '<button type="button" id="'+id+'"'+(primary?' class="primary"':'')+'>'+esc(label)+'</button>';
const panel = html => '<section class="panel">'+html+'</section>';
const heading = (tag,title) => '<span class="kicker">'+esc(tag)+'</span><h1>'+esc(title)+'</h1>';
const label = (title,field) => '<label>'+esc(title)+field+'</label>';
const field = (id,title,value="",type="text") => label(title,'<input id="'+id+'" type="'+type+'" value="'+esc(value)+'">');
const check = (id,title,checked=false) => '<label><input type="checkbox" id="'+id+'"'+(checked?" checked":"")+'>'+esc(title)+'</label>';
const editor = (id,title,v) => label(title,'<textarea id="'+id+'" spellcheck="false">'+pretty(v)+'</textarea>');
const select = (id,title,items) => label(title,'<select id="'+id+'">'+items.map(([v,name])=>'<option value="'+esc(v)+'">'+esc(name)+'</option>').join("")+'</select>');
const numeric = x => {const [n,d=1]=String(x).split("/");return Number(n)/Number(d)};
const fmt = x => x==null?"undefined":Number(numeric(x).toPrecision(7)).toString();
const table = (headers,rows,flag=()=>false) => '<div class="scroll" tabindex="0" role="region" aria-label="Data table"><table><thead><tr>'+
  headers.map(h=>'<th scope="col">'+esc(h)+'</th>').join("")+'</tr></thead><tbody>'+
  rows.map((row,i)=>'<tr'+(flag(i)?' class="excluded"':"")+'>'+row.map(x=>'<td>'+esc(x??"missing")+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';
let csrf = "", previous, activeDataset, activeVersion;
const encoder = new TextEncoder();
const decoder = new TextDecoder("utf-8",{fatal:true});
const hash = async data => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)),
  n=>n.toString(16).padStart(2,"0")).join("");
function show(html) {
  if(typeof clearFields==="function")clearFields();
  main.innerHTML=html;
  main.focus({preventScroll:true});
  window.scrollTo(0,0);
}
function notify(message) {
  $("#alert").textContent=message;
  $("#alert").hidden=!message;
  if(message) $("#alert").focus();
}
function bind(selector,fn,event="click") {
  const el=$(selector);
  el.addEventListener(event,async e=>{
    e.preventDefault();
    if(el.disabled)return;
    notify("");
    if(event==="click")el.disabled=true;
    $("#status").textContent="Working…";
    try{await fn(e)}
    catch(err){notify(err.message || "The operation failed. Review your inputs.")}
    finally{el.disabled=false;$("#status").textContent=""}
  });
}
async function api(path,method="GET",body,etag) {
  const headers={};
  if(method!=="GET") {
    headers["X-CSRF-Token"]=csrf;
    headers["Idempotency-Key"]=crypto.randomUUID();
  }
  if(etag) headers["If-Match"]=etag;
  if(path.includes("/credentials"))headers["Submission-Id"]=crypto.randomUUID();
  if(body instanceof Uint8Array) headers["X-Content-SHA256"]=await hash(body);
  else if(body!==undefined){headers["Content-Type"]="application/json";body=JSON.stringify(body)}
  const response=await fetch("/api/v1"+path,{method,body,headers,cache:"no-store",redirect:"error"});
  const data=await response.json().catch(()=>({}));
  if(!response.ok){
    const f=data.error;
    const text=f? f.code+" · "+f.message+(f.records?" Records "+f.records.join(", "):"")+(f.column?" · "+f.column:""):
      response.status===401?"Pair again with an active owner code.":"Request failed ("+response.status+").";
    throw Object.assign(new Error(text),{fault:f,status:response.status});
  }
  return {data,tag:response.headers.get("ETag")};
}
const get=async path=>(await api(path)).data;
const post=async (path,data,tag)=>(await api(path,"POST",data,tag)).data;

bind("#pair",async e=>{
  const input=e.target.elements.code;
  const code=input.value;input.value="";
  const session=await post("/session",{code});
  csrf=session.csrf;
  await enter();
},"submit");
async function enter(){
  const session=await get("/session");
  csrf=session.csrf;
  $("#profile").textContent="· "+session.profile;
  $("nav").hidden=false;
  await library();
}
bind("#home",()=>library());
bind("#exit",async()=>{await api("/session","DELETE");location.reload()});
bind("#replay",()=>receive());
bind("#settings",()=>settings());
enter().catch(err=>{if(err.status!==401)notify(err.message)});

async function library(query="") {
  show('<div class="row"><div>'+heading("Research library","Your studies")+'</div>'+button("import","Import a table",true)+'</div>'+
    '<div class="split"><div>'+panel('<h2>Saved datasets</h2><form class="actions" id="search"><label>Search this library<input type="search" name="term" value="'+esc(query)+'"></label><button>Search</button></form><div id="catalogue">Loading…</div>')+'</div><div>'+
    panel('<h2>Motion study</h2><p>Start with seven measurements. Fit a line, inspect a missing pair and correct one reading.</p>'+button("motion","Open Motion sample",true))+
    panel('<h2>Group comparison</h2><p>Review units and missing values across two assay arms.</p>'+button("assay","Open Assay sample"))+
    panel('<h2>Factorial regression</h2><p>Estimate three coefficients from 120,000 observations.</p>'+button("factor","Open Factorial sample"))+
    '</div></div>');
  bind("#motion",()=>motion());
  bind("#assay",()=>workedExample("Assay"));
  bind("#factor",()=>workedExample("Factorial"));
  bind("#import",()=>importTable());
  bind("#search",e=>library(e.target.elements.term.value),"submit");
  const list=$("#catalogue");
  const {items}=await get("/datasets?q="+encodeURIComponent(query));
  list.textContent=items.length?"":query?"No matching datasets.":"No saved datasets yet. Start with a sample or a permitted local file.";
  items.forEach(d=>{
    const el=document.createElement("button");
    el.textContent=d.title;
    el.addEventListener("click",()=>versions(d).catch(e=>notify(e.message)));
    list.append(el,document.createElement("p"));
  });
}
async function versions(dataset){
  const {items}=await get("/datasets/"+dataset.id+"/versions");
  show(heading("Library",dataset.title)+panel(details("Rights and citation",dataset.rights)+
    (items.length?items.map((v,i)=>'<p>'+button("v"+i,"Open "+v.id.slice(0,8))+" · "+v.table.rows+" rows · "+esc(v.note)+'</p>').join(""):"No frozen versions yet."))+panel('<h2>Access and removal</h2>'+button("removeReview","Review withdrawal or deletion")));
  bind("#removeReview",()=>deletionReview(dataset));
  items.forEach((v,i)=>bind("#v"+i,()=>prepare(dataset,v)));
}
const sampleRights={
  creator:"LiteCompute contributors",citation:"LiteCompute synthetic examples",retrieved:"2026-12-13",
  version:"1",persistentId:"",source:"Local",license:"CC0-1.0",basis:"Synthetic demonstration",
  audience:"lab",expires:0,fetch:false,process:true,retain:true,metadata:true,results:true,rows:true,originals:true,confirmed:true
};
const column=(id,name,type,unit)=>({id,name,type,unit});
const motionSchema={format:"csv@1.0.0",columns:[column("c1","time","decimal","s"),column("c2","distance","decimal","m")]};
const motionRecipe={method:"ols1@1.0.0",x:"c1",y:"c2",where:[{column:"c1",op:"between",bounds:["0","5"],unit:"s"}],missing:"stop"};
async function motion(correction=false){
  const text=await (await fetch("/examples/motion.csv")).text();
  const raw=encoder.encode(correction?text.replace("4,8","4,9"):text);
  show(heading("Synthetic · CC0","Motion"+(correction?" correction":" study"))+
    '<div class="split">'+panel('<h2>Original observations</h2><pre>'+esc(decoder.decode(raw))+'</pre><p>Time in seconds. Distance in metres. Empty fields mean missing.</p>')+
    panel('<h2>Review before import</h2><p>'+(correction?"Only record 5 changes from 8 to 9 m. The original stays available.":"The example permits local processing, retention and sharing with the lab.")+'</p>'+
     details("Rights and source",sampleRights)+button("review","Confirm rights and validate",true))+'</div>');
  bind("#review",()=>ingest("Motion",raw,motionSchema,sampleRights,correction?activeDataset:null,correction?activeVersion:null));
}
function importTable(){
  show(heading("Local import","Review a source")+
    panel('<div class="fields">'+field("title","Study title")+label("Source file",'<input type="file" id="file">')+'</div>'+
    '<p>Use permitted, non-sensitive tables. Keep identifiers as text. Supply a column ID, name, type and unit for each measure.</p>'+
    editor("rights","Rights and citation",{...sampleRights,creator:"",citation:"",version:"",license:"",basis:"",retrieved:new Date().toISOString().slice(0,10),metadata:false,results:false,rows:false,originals:false,confirmed:false})+
    editor("schema","Reviewed schema",motionSchema)+check("confirm","I have reviewed the processing, retention and sharing rights.")+
    button("review","Validate source",true)));
  bind("#review",async()=>{
    const file=$("#file").files[0];
    if(!file||!$("#confirm").checked)throw new Error("Select a permitted source and confirm rights.");
    const rights=JSON.parse($("#rights").value); rights.confirmed=true;
    await ingest($("#title").value,new Uint8Array(await file.arrayBuffer()),JSON.parse($("#schema").value),rights);
  });
}
function sample(t,status){
  return table(["Record",...t.schema.columns.map(c=>c.name+(c.unit?" ("+c.unit+")":"")),...(status?["Decision"]:[])],
    t.sample.map((r,i)=>[i+1,...r,...(status?[status(i+1)]:[])]),i=>status&&status(i+1)!=="Used");
}
async function ingest(title,bytes,schema,rights,d=null,parent=null){
  d=d||await post("/datasets",{title,rights});
  const draft=await post("/datasets/"+d.id+"/drafts",bytes);
  return validateDraft(d,draft,schema,parent);
}
async function validateDraft(d,draft,schema,parent=null){
  const title=d.title;
  const {data:u,tag}=await api("/drafts/"+draft.id+"/schema","PUT",schema);
  show(heading("Validated draft",title)+
    '<div class="split">'+panel('<h2>'+u.table.rows+' observations</h2>'+sample(u.table))+
    panel('<h2>Freeze this interpretation?</h2><p>Inspect the first '+u.table.sample.length+' rows. Validation covered all rows.</p>'+
    details("Schema and validation",u.table)+details("Original SHA-256",u.raw.sha256)+
    button("freeze","Freeze version",true))+'</div>');
  bind("#freeze",async()=>{
    const v=await post("/datasets/"+d.id+"/versions",{draft:u.id,parent:parent?.id||"",note:parent?"Record 5 corrected":"Original observations"},tag);
    if(d.title==="Assay"&&v.table.schema.columns[2]?.unit==="mixed")return transformView(d,v,assaySteps);
    await prepare(d,v);
  });
}
function counts(c){
  return '<div class="counts">'+[["present",c.total],["selected",c.selected],["used",c.used]].map(([k,n])=>'<span><b>'+esc(n)+'</b>'+k+'</span>').join("")+'</div>';
}
async function prepare(d,v,initial){
  activeDataset=d;activeVersion=v;
  const motion=v.table.schema.format==="csv@1.0.0"&&v.table.schema.columns[0].name==="time";
  const recipe=initial||initialRecipe(d,v);
  show(heading("Version "+v.id.slice(0,8),d.title)+
    '<div class="split"><div>'+panel('<h2>Observation review</h2><div id="population">'+sample(v.table)+'</div>'+details("Schema, quality and IDs",v.table))+'</div><div>'+
    panel('<h2>Analysis choices</h2>'+(motion?'<p>Exact line with a free intercept. Select times from 0 to 5 seconds, inclusive. This fit is descriptive.</p>':'')+
      '<div id="picker"></div>'+
      (recipe.design?.independent?check("designReview","I reviewed the independent sampling unit, design and binary64 conversion."):"")+
      select("missing","Missing required values",[["stop","Stop and show missing records"],["complete_pairs","Use complete pairs"],["available_cases","Use available values"],["complete_cases","Use common complete cases"]])+
      '<details id="advanced"><summary>Inspect or edit recipe</summary>'+editor("recipe","Versioned calculation",recipe)+'</details>'+
      button("preview","Preview selection",true)+'<div id="execute"></div>')+'</div></div>');
  await methodPicker(d,v,recipe);
  $("#missing").value=recipe.missing||"stop";
  if(!motion)$("#advanced").open=true;
  const revoke=()=>{$("#execute").replaceChildren()};
  $("#missing").onchange=revoke;$("#recipe").oninput=revoke;
  bind("#preview",async()=>{
    revoke();
    const r=JSON.parse($("#recipe").value);r.missing=$("#missing").value;
    if($("#designReview")&&!$("#designReview").checked)throw new Error("Confirm the study design first.");
    const path="/versions/"+v.id;
    const {data,tag}=await api(path+"/preview","POST",r);
    const pop=data.population, ex=pop.exclusions;
    $("#population").innerHTML=counts(pop.counts)+sample(v.table,n=>ex.outside?.includes(n)?"Outside selection":ex.missing?.includes(n)?"Missing":"Used");
    $("#execute").innerHTML='<p>'+esc(r.method)+' · up to '+data.estimate.memoryMiB+' MiB · '+data.estimate.deadlineSeconds+' s limit</p>'+
      details("Planned computation",data.recipe)+button("run","Run analysis",true);
    bind("#run",async()=>wait(await post(path+"/jobs",r,tag),d,v));
  });
}
async function wait(job,d,v){
  show(heading("Job","Calculating…")+panel('<p id="jobs">Queued</p>'+button("cancel","Cancel job")));
  const path="/jobs/"+job.id;
  bind("#cancel",()=>post(path+"/cancel"));
  for(;;){
    const j=await get(path);
    if(j.state==="succeeded")return result(await get("/runs/"+j.run),d,v);
    if(["failed","cancelled"].includes(j.state)){
      await prepare(d,v,j.recipe);
      throw new Error(j.error?j.error.code+" · "+j.error.message:"Job cancelled.");
    }
    if(!$("#jobs"))return;
    $("#jobs").textContent=j.state;
    await new Promise(resolve=>setTimeout(resolve,100));
  }
}

function linePlot(r){
  const rows=r.result.diagnostics;
  const xs=rows.map(p=>numeric(p.x)),ys=rows.flatMap(p=>[numeric(p.y),numeric(p.fitted)]);
  const scale=(v,a,b)=>x=>a+(x-Math.min(...v))/(Math.max(...v)-Math.min(...v)||1)*(b-a);
  const x=scale(xs,62,445),y=scale(ys,225,24);
  const start=xs.indexOf(Math.min(...xs)),end=xs.indexOf(Math.max(...xs));
  const coord=i=>x(xs[i])+","+y(numeric(rows[i].fitted));
  const e=r.result.estimates;
  return '<figure><svg role="img" viewBox="0 0 480 275" aria-label="Observed values and fitted line">'+
  '<path d="M44 14V238H465" fill="none" stroke="currentColor"/>'+
  '<text x="10" y="22" fill="currentColor">'+esc(e.unit)+'</text>'+
  '<text x="460" y="260" fill="currentColor">'+esc(e.xUnit)+'</text>'+
  '<polyline points="'+coord(start)+' '+coord(end)+'" stroke="var(--accent)" stroke-width="3" fill="none"/>'+
  rows.map((p,i)=>'<circle cx="'+x(xs[i])+'" cy="'+y(numeric(p.y))+'" r="7" fill="var(--teal)" stroke="var(--paper)" stroke-width="2"/>'+
   (i<8?'<text text-anchor="middle" x="'+x(xs[i])+'" y="260" fill="currentColor">'+esc(fmt(xs[i]))+'</text><text x="33" y="'+(y(numeric(p.y))+5)+'" text-anchor="end" fill="currentColor">'+esc(fmt(p.y))+'</text>':"")).join("")+
  '</svg><figcaption>Observed pairs in teal and fitted line in orange. Showing '+rows.length+' of '+r.result.counts.used+' used rows in source order.</figcaption></figure>';
}
async function result(r,d,v){
  activeDataset=d;activeVersion=v;
  const a=r.result, e=a.estimates, fit=r.recipe.method==="ols1@1.0.0";
  const match=r.verification;
  let change="";
  if(previous&&previous.version===v.parent&&previous.dataset===d.id&&fit){
    const diff=await get("/runs/"+previous.id+"/compare?with="+r.id);
    change=panel('<span class="kicker">First difference · '+esc(diff.first)+'</span><h2>What changed?</h2>'+
      diff.sampleEdits.map(p=>'<p>Record '+p.record+' · '+esc(p.column)+' changed from <b>'+esc(p.before)+'</b> to <b>'+esc(p.after)+'</b>.</p>').join("")+
      '<p>Slope changed from '+fmt(diff.before.slope.value)+' to '+fmt(e.slope.value)+' '+esc(e.slope.unit)+'. '+(diff.differences.includes("used")?"The used rows changed.":"The same rows were used.")+'</p>'+
      details("Compare all layers",diff));
  }
  const title=fit?fmt(e.slope.value)+" "+e.slope.unit:d.title;
  const actions=button("export","Export",true)+button("verify","Replay here")+button("again","Change choices")+
    (fit&&d.title==="Motion"&&!v.parent?button("correct","Correct record 5"):"");
  show('<div class="row"><div>'+heading(r.recipe.method+" · "+v.id.slice(0,8),title)+'</div><div class="actions">'+actions+'</div></div>'+
    (match?'<p class="'+(match.state==="exact match"?"good":"notice")+'">Fresh replay · '+esc(match.state)+(match.first?" · "+esc(match.first):"")+'</p>'+details("Verification report",match):"")+
    change+'<div class="split"><div>'+
    panel((fit?'<h2>Distance by time</h2>'+linePlot(r)+'<p>Intercept '+fmt(e.intercept.value)+' '+esc(e.intercept.unit)+' · R² '+fmt(e.r2)+' · SSE '+fmt(e.sse)+' '+esc(e.unit)+'²</p>':estimateView(e))+
    details("Estimates at full precision",e)+details("Residuals and diagnostics",a.diagnostics))+'</div><div>'+
    panel('<h2>Analysis population</h2>'+counts(a.counts)+
      (a.exclusions.missing?.length?'<p>Missing required values at record '+esc(a.exclusions.missing.join(", "))+'.</p>':"")+
      '<p>'+esc(a.warnings.join(" · "))+'</p>'+details("Exclusions",a.exclusions)+details("Recipe",r.recipe)+
      details("Digests and environment",{hashes:a.hashes,environment:r.environment}))+'</div></div>');
  previous=r;
  bind("#again",()=>prepare(d,v,r.recipe));
  bind("#export",()=>exportsFor(r,d,v));
  bind("#verify",async()=>{
    const {files}=await collect(r,d,"recipe");
    await recompute(files,d,v);
  });
  if($("#correct"))bind("#correct",()=>motion(true));
}
async function exportsFor(r,d,v){
  show(heading("Sharing review","What travels?")+
    panel('<p>Audience · '+esc(d.rights.audience)+'</p>'+
    table(["Mode","Includes","Replay"],[["Receipt","Approved summaries","No"],["Recipe","Recipe, hashes, environment","Bring matching inputs"],["Full","All original rows, even excluded ones, and available diagnostic records","From supplied files"]])+
    '<p>Original files may contain spreadsheet formulas. Open only in a safe viewer. Verify checksums through a trusted channel.</p>'+
    select("mode","Export mode",[["receipt","Receipt"],["recipe","Recipe"],["full","Full"]])+button("examine","Review files")+
    '<div id="package"></div>')+button("back","Back to run"));
  bind("#back",()=>result(r,d,v));
  $("#mode").onchange=()=>$("#package").replaceChildren();
  bind("#examine",async()=>{
    const mode=$("#mode").value;
    const preview=await api("/runs/"+r.id+"/exports/preview","POST",{mode,audience:d.rights.audience});
    $("#package").innerHTML=table(["File","Bytes"],preview.data.parts.map(p=>[p.label,p.bytes]))+button("save","Confirm and save",true);
    bind("#save",async()=>{
      const {files}=await collect(r,d,mode,preview);
      const parts=[];
      for(const [name,b] of files){
        parts.push(encoder.encode(name+" "+b.length+"\n"),b);
      }
      const url=URL.createObjectURL(new Blob(parts,{type:"application/octet-stream"}));
      const a=document.createElement("a");
      a.href=url;a.download=mode+".lcr";a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
    });
  });
}
async function collect(r,d,mode,preview){
  const path="/runs/"+r.id+"/exports",body={mode,audience:d.rights.audience};
  preview=preview||await api(path+"/preview","POST",body);
  const ex=await post(path,body,preview.tag);
  const files=new Map();
  for(const file of ["manifest.json",...ex.manifest.parts.map(p=>p.label),"checksums.sha256"]){
    const response=await fetch("/api/v1/exports/"+ex.id+"/"+(file==="manifest.json"?"manifest":"parts/"+file),{redirect:"error"});
    if(!response.ok)throw new Error("Download unavailable. Check current rights.");
    files.set(file,new Uint8Array(await response.arrayBuffer()));
  }
  return {files};
}
const readPart=(files,label)=>JSON.parse(decoder.decode(files.get(label+".json")));
async function recompute(files,d,v){
  const req={version:v.id,manifest:readPart(files,"manifest"),checksums:decoder.decode(files.get("checksums.sha256")),
    plan:readPart(files,"recipe"),reference:readPart(files,"result"),environment:readPart(files,"environment")};
  if(files.has("diagnostics.jsonl")){
    const review=await post("/replays/inspect",req);
    if(review.environmentChanged){
      const draft=await post("/datasets/"+d.id+"/drafts",files.get("diagnostics.jsonl"));
      req.diagnosticDraft=draft.id;
    }
  }
  const {tag}=await api("/replays/preview","POST",req);
  await wait(await post("/replays",req,tag),d,v);
}
// Sort object names by UTF-16 code units, exactly as the manifest serializer.
// Comparing with the original UTF-8 rejects duplicate keys and lossy numbers.
function canonicalJSON(value,depth=0) {
  if(depth>16)throw new Error("Nested metadata exceeds the limit.");
  if(Array.isArray(value))return "["+value.map(x=>canonicalJSON(x,depth+1)).join(",")+"]";
  if(value!==null&&typeof value==="object")return "{"+Object.keys(value).sort()
    .map(k=>JSON.stringify(k)+":"+canonicalJSON(value[k],depth+1)).join(",")+"}";
  if(typeof value==="number"&&!Number.isFinite(value))throw new Error("Invalid numeric metadata.");
  return JSON.stringify(value);
}
function receive(){
  show(heading("Offline verification","Replay a study")+
    panel('<p>Choose a full length-prefixed bundle. Check its origin independently before confirming local rights.</p>'+
    label("Bundle",'<input type="file" accept=".lcr" id="bundle">')+
    button("inspect","Inspect bundle",true)+'<div id="transfer"></div>'));
  bind("#inspect",async()=>{
    const f=$("#bundle").files[0];
    if(!f||f.size>134217728)throw new Error("Choose a bundle up to 128 MiB. Use the REST parts for larger transfers.");
    const all=new Uint8Array(await f.arrayBuffer()),files=new Map();
    let pos=0;
    while(pos<all.length){
      const end=all.indexOf(10,pos);
      if(end<pos||end-pos>100)throw new Error("Invalid header.");
      const match=/^(manifest\.json|recipe\.json|result\.json|environment\.json|diagnostics\.jsonl|checksums\.sha256|source-\d\d\.(?:csv|tsv|json|jsonl|parquet)) ([0-9]{1,9})$/.exec(decoder.decode(all.subarray(pos,end)));
      if(!match||files.size>=70||files.has(match[1])||match[2].startsWith("0")||end+1+Number(match[2])>all.length)throw new Error("Corrupt bundle.");
      pos=end+1+Number(match[2]);files.set(match[1],all.subarray(end+1,pos));
    }
    for(const name of ["manifest","recipe","result","environment"]){
      const b=files.get(name+".json");
      if(!b||b.length>1048576)throw new Error("Missing or oversized metadata.");
      const value=readPart(files,name);
      if(canonicalJSON(value)!==decoder.decode(b)||b[0]!==123)throw new Error("Use canonical JSON metadata.");
    }
    const m=readPart(files,"manifest");
    if(!Array.isArray(m.parts)||m.parts.length>68||!files.has("checksums.sha256"))throw new Error("Invalid manifest.");
    if(m.mode!=="full"||m.format!=="litecompute@1")throw new Error("A full compatible bundle is required.");
    let sums=await hash(files.get("manifest.json"))+"  manifest.json\n";
    const seen=new Set(["manifest.json","checksums.sha256"]);
    for(const p of m.parts){
      if(seen.has(p.label))throw new Error("Duplicate part.");
      seen.add(p.label);
      const b=files.get(p.label);
      if(!b||b.length!==p.bytes||await hash(b)!==p.sha256)throw new Error("Corrupt or missing part.");
      sums+=p.sha256+"  "+p.label+"\n";
    }
    if(sums!==decoder.decode(files.get("checksums.sha256"))||files.size!==m.parts.length+2)throw new Error("Digest mismatch.");
    const plan=readPart(files,"recipe");
    if(plan.sources.length>64||!plan.sources.length)throw new Error("Check the source graph.");
    await post("/replays/inspect",{manifest:m,plan,checksums:sums,reference:readPart(files,"result"),environment:readPart(files,"environment")});
    for(const [i,item] of plan.sources.entries()){
      if(!item.transform){
        const label="source-"+String(i+1).padStart(2,"0")+"."+item.schema.format.split("@")[0];
        if(!files.has(label)||await hash(files.get(label))!==item.sha256)throw new Error("Original source missing or corrupt.");
      }
    }
    $("#transfer").innerHTML=details("Source rights and recipe",plan)+check("permit","I reviewed the rights and approve local retention, processing and replay, including reference diagnostics when the environment differs.")+button("recompute","Import and replay",true);
    bind("#recompute",async()=>{
      if(!$("#permit").checked)throw new Error("Confirm rights first.");
      const rebuilt=[];
      for(const [i,item] of plan.sources.entries()){
        let d,v;
        if(item.transform){
          const parents=item.inputs.map(index=>rebuilt[index]);
          if(!parents[0]||parents.length>2)throw new Error("Incomplete source graph.");
          d=parents[0].d;
          const path="/versions/"+parents[0].v.id+"/transforms";
          const req={...item.transform,right:parents[1]?.v.id||"",note:"Rebuilt for replay"};
          const {tag}=await api(path+"/preview","POST",req);
          v=await post(path,req,tag);
        }else{
          const name="source-"+String(i+1).padStart(2,"0")+"."+item.schema.format.split("@")[0];
          const bytes=files.get(name);
          if(!bytes||await hash(bytes)!==item.sha256)throw new Error("Original source missing or corrupt.");
          d=await post("/datasets",{title:"Replay",rights:item.rights});
          const u=await post("/datasets/"+d.id+"/drafts",bytes);
          const {data,tag}=await api("/drafts/"+u.id+"/schema","PUT",item.schema);
          if(data.table.typed!==item.typed)throw new Error("Typed values differ.");
          v=await post("/datasets/"+d.id+"/versions",{draft:u.id},tag);
        }
        if(v.table.typed!==item.typed)throw new Error("Rebuilt values differ.");
        rebuilt.push({d,v});
      }
      const last=rebuilt.at(-1);
      await recompute(files,last.d,last.v);
    });
  });
}

const zen="/settings/providers/zenodo", online="/providers/zenodo";
async function settings(){
  ownerSection("Providers",'<div id="providers">Reading local settings…</div>');
  const {data:p,tag}=await api("/settings/providers");
  const el=$("#providers");
  if(!el)return;
  const use=p.usage;
  const fields=Object.entries(p.requested).map(([k,v])=>field("pref-"+k,k,v,"number")).join("");
  const stamp=ms=>ms&&Number.isFinite(new Date(ms).getTime())?new Date(ms).toISOString():"—";
  const labels={metadata:"Metadata attempts",transfers:"File attempts",bytes:"Payload bytes",concurrency:"In flight",paceMs:"Pace (ms)",pageSize:"Page size",searchAttempts:"Attempts per search",cacheMiB:"Cache MiB",cacheHours:"Cache hours"};
  const rows=["metadata","transfers","bytes"].map(key=>{
    const x=p.capacity[key];
    return [labels[key],x.used,x.reserved,x.effective,x.remaining];
  });
  const blocking=Object.entries(p.blocked).map(([op,reason])=>[op,reason||"Ready for review",stamp(p.earliestMs[op])]);
  el.innerHTML='<div class="split"><div>'+panel('<span class="kicker">'+(p.simulated?"Local simulation":"Anonymous public reads")+'</span><h2>Zenodo</h2>'+
    '<p>'+(p.connected?"Connected for this session":"Local only")+' · USD 0 provider fees · '+esc(p.reason||"Ready for review")+'</p>'+
    '<p>Only explicit tests, public search terms and approved file requests can leave the installation. The provider sees your IP address. Use only for permitted non-military purposes.</p>'+
    '<p>Policy reviewed '+esc(p.reviewed)+'. File rights require separate review. No password or token is needed for public reads.</p>'+
    (p.connected?'<div class="actions">'+button("test","Preview test")+button("disconnect","Disconnect")+'</div>'+
    (p.credential?"<p>This synthetic credential supports only the local test. Disconnect to choose keyless public reads.</p>":field("term","Public search words")+button("find","Preview search",true)):p.allowed?button("connect","Enable for this session",true):'<p>Network access is disabled by the operator.</p>')+
    '<div id="confirmRemote"></div>')+
    (p.simulated?panel('<h2>Synthetic credential test</h2><p>Use a generated fake value only. Host operators can observe process memory. Session storage expires on sign-out or restart. Disconnect locally and revoke any real grants separately at the provider.</p>'+
      '<p>'+(p.credential?"Configured · masked":"No credential stored")+'</p>'+
      label("Synthetic token",'<input type="password" id="secret" autocomplete="off" spellcheck="false" minlength="16" maxlength="512">')+
      button("credential",p.credential?"Replace token":"Add fake token")+(p.credential?button("remove","Delete token"):"")):"")+
      '</div><div>'+panel('<h2>Rolling 24 hours</h2>'+table(["Pool","Used","Reserved","Limit","Left"],rows)+
      '<p>'+use.pending+' in flight · '+use.reservedBytes+' bytes reserved. Provider daily allowance unknown.</p>'+
      '<p>Next local release · '+(use.nextCapacityMs?stamp(use.nextCapacityMs):"No active window")+'</p>'+
      '<p>Last attempt · '+esc(p.lastCode||"none")+' · Metadata cache off</p>'+
      (p.transfer?'<p>Last file · '+p.transfer.received+' of '+p.transfer.expected+' bytes received.</p>':"")+
      table(["Operation","Availability","Check again (UTC)"],blocking)+
      '<details><summary>How limits are applied</summary>'+
      table(["Pool","Requested","Operator","Effective","Bound by","Next release (UTC)"],Object.entries(p.capacity).map(([k,v])=>[labels[k],v.requested,v.operator,v.effective,v.binding,stamp(v.nextReleaseMs)]))+
      '<p>Times show the next known release. Other users on the same IP can reduce the upstream balance.</p></details>'+
      details("Current policy and rate windows",{policy:p.registry,usage:use,windows:p.windows})+
      (p.connected?"<p>Expires · "+stamp(p.expires*1000)+". Disconnect stops pending transfers and discards the local session. Already sent requests still count.</p>":"")+
      '<details><summary>Change preferences</summary><p>Lower limits win. Changing settings retains earlier consumption.</p><div class="fields">'+fields+'</div>'+
      button("apply","Save limits")+button("reset","Review defaults")+'<div id="resetPreview"></div></details>')+'</div></div><div id="hits"></div>';
  if($("#connect"))bind("#connect",async()=>{await post(zen+"/connect",{confirm:true});await settings()});
  if(p.connected){
    bind("#disconnect",async()=>{await post(zen+"/disconnect");await settings()});
    bind("#test",()=>previewRemote({operation:"test"}));
    if($("#find"))bind("#find",()=>previewRemote({operation:"search",term:$("#term").value,page:1,size:p.effective.pageSize}));
  }
  if(p.simulated){
    bind("#credential",async()=>{
      const input=$("#secret"),secret=input.value;input.value="";
      await api(zen+"/credentials"+(p.handle?"/"+p.handle:""),p.handle?"PUT":"POST",{secret});
      await settings();
    });
    if(p.handle)bind("#remove",async()=>{await api(zen+"/credentials/"+p.handle,"DELETE");await settings()});
  }
  bind("#apply",async()=>{
    const prefs=Object.fromEntries(Object.keys(p.requested).map(k=>[k,Number($("#pref-"+k).value)]));
    await api(zen+"/limits","PUT",prefs,tag);
    await settings();
  });
  bind("#reset",async()=>{
    const preview=await api(zen+"/reset","POST");
    $("#resetPreview").innerHTML=details("Defaults and consequences",preview.data)+button("resetYes","Reset and disconnect");
    bind("#resetYes",async()=>{await post(zen+"/reset",{},preview.tag);await settings()});
  });
}
async function previewRemote(action,dataset){
  const testing=action.operation==="test",searching=action.operation==="search";
  const preview=await post(testing?zen+"/tests/preview":online+"/previews",action);
  const {confirmation,...safe}=preview;
  const target=$("#confirmRemote");
  target.innerHTML='<h3>Review before sending</h3><pre>'+pretty(safe)+'</pre>'+button("send","Confirm "+action.operation,true);
  $("#send").focus();
  bind("#send",async()=>{
    const path=testing?zen+"/tests":searching?online+"/searches":"/datasets/"+action.dataset+"/fetches";
    if(action.operation==="file"){
      target.insertAdjacentHTML("beforeend",button("progress","Check progress")+'<p id="transferStatus" role="status"></p>');
      bind("#progress",async()=>{
        const p=await get("/settings/providers");
        $("#transferStatus").textContent=p.transfer?p.transfer.received+" of "+p.transfer.expected+" bytes received.":"Checking version and rights.";
      });
    }
    let response;
    try{response=await post(path,{...action,confirmation})}
    catch(err){await settings();throw err}
    if(!target.isConnected)return;
    await settings();
    if(testing){
      $("#hits").innerHTML=panel("<h2>Reachable</h2><p>A public response does not verify a credential.</p>");
    }else if(searching){
      $("#hits").innerHTML=panel('<h2>Page '+response.page+'</h2>'+
        (response.results.length?response.results.map((v,i)=>'<h3>'+esc(v.title)+'</h3><p>'+esc(v.versionDoi)+' · '+esc(v.license)+'</p>'+
          v.files.map((f,j)=>button("hit-"+i+"-"+j,"Review "+f.key+" · "+f.size+" bytes")).join("")).join(""):"No eligible files on this page.")+
        (response.nextPage?button("next","Review next page"):""));
      response.results.forEach((v,i)=>v.files.forEach((f,j)=>bind("#hit-"+i+"-"+j,()=>reviewFile(v,f,response.searchId))));
      if(response.nextPage)bind("#next",()=>previewRemote({...action,page:response.nextPage,searchId:response.searchId}));
    }else{
      const d=dataset;
      show(heading("Integrity verified","Review schema")+panel(details("Pinned source",response.origin)+
        editor("wireSchema","Schema",{format:action.file.key.split(".").pop(),columns:[column("key","key","id"),column("reading","reading","int64","1")]})+button("parse","Validate table",true)));
      bind("#parse",()=>validateDraft(d,response,JSON.parse($("#wireSchema").value)));
    }
    $("#hits")?.scrollIntoView();
  });
}
function reviewFile(rec,file,searchId){
  const rights={...sampleRights,creator:"",citation:rec.versionDoi,retrieved:new Date().toISOString().slice(0,10),source:"Zenodo",
    version:rec.versionDoi,persistentId:rec.versionDoi,license:rec.license,basis:"",metadata:false,results:false,rows:false,originals:false,fetch:true};
  $("#hits").innerHTML=panel('<h2>'+esc(file.key)+'</h2>'+details("Version and integrity",rec)+
    editor("remoteRights","Rights and processing basis",rights)+check("agree","I reviewed the terms and permit local acquisition, processing and retention.")+
    button("acquire","Preview transfer"));
  bind("#acquire",async()=>{
    if(!$("#agree").checked)throw new Error("Review the rights for this file.");
    const d=await post("/datasets",{title:rec.title,rights:JSON.parse($("#remoteRights").value)});
    await previewRemote({operation:"file",recordId:rec.recordId,dataset:d.id,file,metadataDigest:rec.metadataDigest,versionDoi:rec.versionDoi,searchId},d);
  });
}
