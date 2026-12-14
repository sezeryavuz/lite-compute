// SPDX-License-Identifier: Apache-2.0
"use strict";
// Local UI. All study content arrives as text, never as executable markup.
const $ = selector => document.querySelector(selector);
const main = $("main");
const escapeText = value => String(value ?? "").replace(/[&<>"']/g, c =>
  ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const esc = escapeText;
// The HTML parser canonicalizes raw CR and CRLF before a control receives
// its value. Numeric character references preserve each code point.
const optionValue=value=>esc(value).replace(/\r/g,"&#13;").replace(/\n/g,"&#10;");
// Escape invisible spacing and direction controls before HTML layout.
const layoutControl=/[\u007f-\u00a0\u00ad\u061c\u1680\u180e\u2000-\u200f\u2028-\u202f\u205f-\u206f\u3000\ufeff]/g;
function reviewText(value){
  if(typeof value!=="string")return value;
  // Make layout characters and apparent null markers distinguishable
  // from ordinary text. Use the recipe spelling for copy and comparison.
  if(value===""||value==="missing"||/^⟨.*⟩$/.test(value)||
     /(^\s|\s$|  |["\\\x00-\x1f])/.test(value)||value.search(layoutControl)!==-1)
    return JSON.stringify(value).replace(/ {2,}/g,s=>"\\u0020".repeat(s.length))
      .replace(layoutControl,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
  return value;
}
// Quote a connector embedded in a label so the contrast still has two
// unambiguous operands, including "A minus B" compared with "C".
function operandText(value){
  const shown=reviewText(value);
  return shown===value&&typeof value==="string"&&/\b(minus|versus|then|relative to)\b/i.test(value)?
    JSON.stringify(value):shown;
}
function directionText(e,r){
  const names=r.contrast;
  return Array.isArray(names)&&names.length===2&&e.direction===names.join(" minus ")?
    names.map(operandText).join(" minus "):reviewText(e.direction);
}
function whitespaceNote(rows){
  if(!rows?.some(row=>row.some(cell=>cell!==reviewText(cell))))return "";
  return '<p class="examplesText">Quoted text shows exact characters. Read <code>\\r\\n</code> as CRLF, <code>\\n</code> as LF and <code>\\t</code> as a tab. <code>""</code> is empty text. A <code>\\u</code> escape gives a character by code point.</p>';
}
const pretty = x => esc(JSON.stringify(x,null,2));
const details = (title,x) => "<details><summary>"+esc(title)+"</summary><pre>"+pretty(x)+"</pre></details>";
const button = (id,label,primary=false) => '<button type="button" id="'+id+'"'+(primary?' class="primary"':'')+'>'+esc(label)+'</button>';
const panel = html => '<section class="panel">'+html+'</section>';
const heading = (tag,title) => '<span class="kicker">'+esc(tag)+'</span><h1>'+esc(title)+'</h1>';
const label = (title,field) => '<label>'+esc(title)+field+'</label>';
const field = (id,title,value="",type="text") => label(title,'<input id="'+id+'" type="'+type+'" value="'+esc(value)+'">');
const check = (id,title,checked=false) => '<label><input type="checkbox" id="'+id+'"'+(checked?" checked":"")+'>'+esc(title)+'</label>';
const editor = (id,title,v) => label(title,'<textarea id="'+id+'" spellcheck="false">'+pretty(v)+'</textarea>');
const select = (id,title,items) => label(title,'<select id="'+id+'">'+items.map(([v,name])=>'<option value="'+optionValue(v)+'">'+esc(name)+'</option>').join("")+'</select>');
const numeric = x => {const [n,d=1]=String(x).split("/");return Number(n)/Number(d)};
function fmt(x){
  if(x==null)return "unavailable";
  const n=numeric(x),rounded=Number(n.toPrecision(7));
  // Avoid presenting a near-perfect fit or probability as the endpoint.
  return String(Math.abs(rounded)===1&&n!==rounded?n:rounded);
}
const table = (headers,rows,flag=()=>false) => '<div class="scroll" tabindex="0" role="region" aria-label="Data table"><table><thead><tr>'+
  headers.map(h=>'<th scope="col">'+esc(h)+'</th>').join("")+'</tr></thead><tbody>'+
  rows.map((row,i)=>'<tr'+(flag(i)?' class="excluded"':"")+'>'+row.map(x=>'<td>'+esc(x??"missing")+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';
function responsiveTable(name,headers,rows){
  // Keep explicit table roles when narrow panels stack the cells. The visual
  // labels repeat the column names, so only the real headers are announced.
  function cell(value,i){
    const label='<span class="compactLabel" aria-hidden="true" data-label="'+esc(headers[i])+'"></span>';
    const data=label+"<span>"+esc(value??"missing")+"</span>";
    return i===0?'<th role="rowheader" scope="row">'+data+'</th>':'<td role="cell">'+data+'</td>';
  }
  return '<div class="scroll responsive" tabindex="0" role="region" aria-label="'+esc(name)+'">'+
    '<table role="table"><thead role="rowgroup"><tr role="row">'+
    headers.map(h=>'<th role="columnheader" scope="col">'+esc(h)+'</th>').join("")+
    '</tr></thead><tbody role="rowgroup">'+
    rows.map(row=>'<tr role="row">'+row.map(cell).join("")+'</tr>').join("")+'</tbody></table></div>';
}
let csrf = "", previous;
let viewNumber=0, statusOwner;
let components = new Set(), selectedMethods = new Set();
const hasColumnar = () => components.has("columnar");
const canRead = format => format==="csv@1.0.0"||hasColumnar();
const columnarOff = '<p class="notice">Table processing is limited to exact CSV on this installation. Saved results and permitted exports remain available.</p>';
const encoder = new TextEncoder();
const decoder = new TextDecoder("utf-8",{fatal:true});
const hash = async data => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)),
  n=>n.toString(16).padStart(2,"0")).join("");
function show(html) {
  viewNumber++;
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
    const ticket=statusOwner=Symbol();
    $("#status").textContent="Working…";
    try{await fn(e)}
    catch(err){if(!err.abandoned)notify(err.message || "The operation failed. Review your inputs.")}
    finally{el.disabled=false;if(statusOwner===ticket)$("#status").textContent=""}
  });
}
function requireView(element){
  if(!element?.isConnected)throw Object.assign(new Error("Review changed."),{abandoned:true});
}
async function sourceDigest(body,current){
  const digest=body instanceof Uint8Array?await hash(body):
    body.size<8*1024*1024?await hash(await body.arrayBuffer()):
    await fileDigest(body,(n,size)=>{
      current();
      $("#status").textContent="Checking bytes · "+Math.floor(100*n/size)+"%";
    });
  current();
  return digest;
}
async function api(path,method="GET",body,etag,{parent="",lookup=null,digest="",settle=false}={}) {
  const view=viewNumber;
  const headers={};
  if(method!=="GET"||lookup) {
    headers["X-CSRF-Token"]=csrf;
    headers["Idempotency-Key"]=crypto.randomUUID();
  }
  if(lookup){
    if(method!=="GET"||!/^\/providers\/zenodo\/records\/[1-9][0-9]{0,17}$/.test(path))throw new Error("Review a numeric Zenodo record ID first.");
    headers["X-Confirmation"]=lookup.confirmation;
    if(lookup.searchId)headers["X-Search-ID"]=lookup.searchId;
  }
  if(parent)headers["X-Parent-Version"]=parent;
  if(etag) headers["If-Match"]=etag;
  if(method==="PUT"&&path.startsWith("/drafts/")&&path.endsWith("/schema"))headers.Prefer="respond-async";
  if(path.includes("/credentials"))headers["Submission-Id"]=crypto.randomUUID();
  if(body instanceof Blob||body instanceof Uint8Array){
    const screen=main.firstElementChild;
    headers["X-Content-SHA256"]=digest||await sourceDigest(body,()=>requireView(screen));
    if(body instanceof Blob)body=body.slice(0,body.size,"application/octet-stream");
    $("#status").textContent="Uploading to this library…";
  }else if(body!==undefined){headers["Content-Type"]="application/json";body=JSON.stringify(body)}
  // A response belongs to the review that sent it. Grant cleanup and
  // sign-out must still finish if the owner navigates during the request.
  let response,data;
  try{
    response=await fetch("/api/v1"+path,{method,body,headers,cache:"no-store",redirect:"error"});
    data=await response.json().catch(()=>({}));
  }finally{
    if(view!==viewNumber&&!settle)throw Object.assign(new Error("Review changed."),{abandoned:true});
  }
  if(!response.ok){
    const f=data.error;
    const text=f? f.code+" · "+f.message+(f.records?" Records "+f.records.join(", "):"")+(f.column?" · "+f.column:""):
      response.status===401?"Pair again with an active owner code.":"Request failed ("+response.status+").";
    throw Object.assign(new Error(text),{fault:f,status:response.status});
  }
  return {data,tag:response.headers.get("ETag"),status:response.status,location:response.headers.get("Location")};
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
  components=new Set(session.components);
  selectedMethods=new Set(session.methods);
  $("#profile").textContent="· "+session.profile;
  $("nav").hidden=false;
  await library();
}
bind("#home",()=>library());
bind("#exit",async()=>{await api("/session","DELETE",undefined,null,{settle:true});location.reload()});
bind("#replay",()=>receive());
bind("#settings",()=>settings());
window.addEventListener("DOMContentLoaded",()=>enter().catch(err=>{if(!err.abandoned&&err.status!==401)notify(err.message)}));

const sampleRights={
  creator:"LiteCompute contributors",citation:"LiteCompute synthetic examples",retrieved:"2026-12-13",
  version:"1",persistentId:"",source:"Local",license:"CC0-1.0",basis:"Synthetic demonstration",
  audience:"lab",expires:0,fetch:false,process:true,retain:true,metadata:true,results:true,rows:true,originals:true,confirmed:true
};
const column=(id,name,type,unit)=>({id,name,type,unit});
const motionSchema={format:"csv@1.0.0",columns:[column("c1","time","decimal","s"),column("c2","distance","decimal","m")]};
const motionRecipe={method:"ols1@1.0.0",x:"c1",y:"c2",where:[{column:"c1",op:"between",bounds:["0","5"],unit:"s"}],missing:"stop"};
// These constants identify the CC0 examples in this build. Never offer
// sample permissions or a direct CSV download for arbitrary research files.
const sampleFiles={
  motion:[42,"37dd978a208109234606000ef9075fee5631fc7d41a73bc9d9b071e9dc596fb3"],
  "motion-corrected":[42,"8bdc91f03dd762009242d4ca1217775df1d221f1b6e6144d974751149605a54a"],
  assay:[263,"145a705ace34566f54c65894f79a61f74e6dfd21bd4160f5ff16068e5e3fbbe4"],
  factorial:[1643908,"84f62681ec79d040beb414578fcc10311ead966ba3994a5d1d8985b7fc053162"]
};
async function verifiedSample(name){
  const failed="This sample could not be verified. Reopen the library or check the installation.";
  try{
    const [size,expected]=sampleFiles[name];
    let raw;
    if(name==="factorial")raw=factorial();
    else if(name==="motion-corrected"){
      const original=await verifiedSample("motion");
      raw=encoder.encode(decoder.decode(original).replace("4,8","4,9"));
    }else{
      const response=await fetch(name==="motion"?"/examples/motion.csv":"/examples/assay.csv",
        {redirect:"error",cache:"no-store",credentials:"omit",signal:AbortSignal.timeout(10000)});
      if(response.status!==200||!response.body)throw new Error(failed);
      const reader=response.body.getReader();
      raw=new Uint8Array(size);
      let offset=0;
      try{
        for(;;){
          const {value,done}=await reader.read();
          if(done)break;
          if(value.length>size-offset)throw new Error(failed);
          raw.set(value,offset);
          offset+=value.length;
        }
      }finally{await reader.cancel()}
      if(offset!==size)throw new Error(failed);
    }
    if(raw.byteLength!==size||await hash(raw)!==expected)throw new Error(failed);
    return raw;
  }catch{throw new Error(failed)}
}
function sampleDownload(name){
  const [size,checksum]=sampleFiles[name];
  return '<div class="actions">'+button("sampleCSV","Download sample CSV")+'</div>'+
    '<details><summary>Verify '+esc(name)+'.csv · '+size+' bytes</summary>'+
    '<p>SHA-256</p><code id="sampleDigest">'+checksum+'</code></details><div id="sampleStatus" role="status"></div>';
}
function enableSampleDownload(name,raw){
  bind("#sampleCSV",()=>{
    const link=document.createElement("a");
    link.download=name+".csv";
    link.href=URL.createObjectURL(new Blob([raw],{type:"text/csv;charset=utf-8"}));
    try{
      link.click();
      $("#sampleStatus").textContent="Check your browser for "+link.download+". Saving the file leaves the library unchanged.";
    }finally{setTimeout(()=>URL.revokeObjectURL(link.href),1000)}
  });
}
async function motion(dataset=null,parent=null){
  const correction=Boolean(dataset&&parent);
  const screen=main.firstElementChild;
  const name=correction?"motion-corrected":"motion";
  const raw=await verifiedSample(name);
  if(screen!==main.firstElementChild)return;
  show(heading("Synthetic · CC0","Motion"+(correction?" correction":" study"))+
    '<div class="split">'+panel('<h2>Original observations</h2><pre>'+esc(decoder.decode(raw))+'</pre><p>Time in seconds. Distance in metres. Empty fields mean missing.</p>'+sampleDownload(name))+
    panel('<h2>Review before import</h2><p>'+(correction?"Only record 5 changes from 8 to 9 m. The original stays available.":"The example permits local processing, retention and sharing with the lab.")+'</p>'+
     details("Rights and source",sampleRights)+button("review","Confirm rights and validate",true))+'</div>');
  enableSampleDownload(name,raw);
  bind("#review",()=>ingest("Motion",raw,motionSchema,sampleRights,dataset,parent));
}
function sourceUnitNote(t){
  const kept=(t.quality?.history||[]).filter(h=>h.unitLabels==="source");
  if(!kept.length)return "";
  const steps=kept.map(h=>"step "+h.step+" ("+esc(h.unitColumn)+")").join(", ");
  return '<p>Source labels retained at '+steps+'. Read the converted units in the measurement headings.</p>';
}
function sampleCell(t,value,i){
  // The exact reader shows original decimal tokens. Its blank field
  // always denotes missingness, unlike a general text column.
  if(t.schema.format==="csv@1.0.0"){
    if(value==="")return "⟨missing⟩";
    if(t.schema.columns[i].nulls?.includes(value))return reviewText(value)+" ⟨missing⟩";
  }
  return reviewText(value);
}
function sample(t,status){
  return sourceUnitNote(t)+(t.schema.format==="csv@1.0.0"?"":whitespaceNote(t.sample))+table(["Record",...t.schema.columns.map(c=>reviewText(c.name)+(c.unit?" ("+c.unit+")":"")),...(status?["Decision"]:[])],
    t.sample.map((r,i)=>[i+1,...r.map((x,j)=>sampleCell(t,x,j)),...(status?[status(i+1)]:[])]),i=>status&&status(i+1)!=="Used");
}
async function ingest(title,bytes,schema,rights,d=null,parent=null){
  d=d||await post("/datasets",{title,rights});
  const {data:draft}=await api("/datasets/"+d.id+"/drafts","POST",bytes,null,{parent:parent?.id});
  return validateDraft(d,draft,schema,parent);
}
async function validateDraft(d,draft,schema,parent=null){
  const title=d.title;
  const {data:u,tag}=await checkSource(draft.id,schema);
  show(heading("Validated draft",title)+
    '<div class="split">'+panel('<h2>'+u.table.rows+' observations</h2>'+sample(u.table))+
    panel('<h2>Freeze this interpretation?</h2><p>Inspect the first '+u.table.sample.length+' rows. Validation covered all rows.</p>'+
    details("Schema and validation",u.table)+details("Original SHA-256",u.raw.sha256)+
    button("freeze","Freeze version",true))+'</div>');
  bind("#freeze",async()=>{
    const v=await post("/datasets/"+d.id+"/versions",{draft:u.id,parent:parent?.id||"",note:parent?"Record 5 corrected":"Original observations"},tag);
    if(d.title==="Assay")return transformView(d,v,assaySteps,assayRecipe);
    await prepare(d,v,d.title==="Motion"?motionRecipe:factorRecipe);
  });
}
function counts(c){
  return '<div class="counts'+(c.total>=10000?' large':'')+'">'+[["present",c.total],["selected",c.selected],["used",c.used]].map(([k,n])=>'<span><b>'+esc(n)+'</b>'+k+'</span>').join("")+'</div>';
}
function sharedUnitNotice(){
  return '<p role="alert" class="notice"><b>Review shared unit labels.</b> A previous conversion may have relabelled another measurement without converting it. Keep this version for inspection only. Start from the original file or version and keep the input labels when converting each measurement.</p>';
}
function needsPreparationReview(v){
  return Boolean(v.reviewUnits||v.reviewKeys||v.reviewSpread||v.reviewAnnotations);
}
function preparationNotice(...items){
  return (items.some(v=>v.reviewUnits)?sharedUnitNotice():"")+
    (items.some(v=>v.reviewAnnotations)?'<p role="alert" class="notice"><b>Review missing reasons and time offsets.</b> An earlier field copy could turn a specific reason into a generic null. A timestamp conversion could lose the original offset while keeping the same UTC time. Check the original records and repeat the preparation before using this version.</p>':"")+
    (items.some(v=>v.reviewSpread)?'<p role="alert" class="notice"><b>Review grouped spread.</b> Earlier grouped calculations could round quantiles, medians and spreads too soon. Inspect the saved values, then recompute the groups from the original measurements before using this table.</p>':"")+
    (items.some(v=>v.reviewKeys)?'<p role="alert" class="notice"><b>Review matching keys.</b> Earlier matches could use blanks, missing keys, mixed units or rounded numbers. Inspect the saved records, then return to the input version. Use an exact key with one unit and resolve missing pivot keys before trying again.</p>':"");
}
async function prepare(d,v,initial){
  if(needsPreparationReview(v)){
    show(heading("Version "+v.id.slice(0,8),d.title)+preparationNotice(v)+
      button("showEarlier","Review source versions",true)+panel('<h2>Recorded values</h2>'+sample(v.table)+
        details("Steps and inputs",{steps:v.transform,inputs:v.inputs})+observationControl(v)));
    bind("#showEarlier",()=>versions(d));
    attachObservations(v);
    return;
  }
  const motion=initial===motionRecipe;
  const recipe=initial||initialRecipe(d,v);
  show(heading("Version "+v.id.slice(0,8),d.title)+
    '<div class="split"><div>'+panel('<h2>Observation review</h2><div id="population">'+sample(v.table)+'</div>'+fileReceipt(v)+details("Schema, quality and IDs",v.table)+observationControl(v))+'</div><div>'+
    panel('<div id="formChoices"><h2>Analysis choices</h2>'+(motion?'<p>Exact line with a free intercept. Select times from 0 to 5 seconds, inclusive. This fit is descriptive.</p>':'')+
      '<div id="picker"><p role="status">Checking available methods…</p></div>'+
      '<div id="manual" hidden><p class="notice">Using the edited recipe below. The missing-value choice overrides its saved value. Returning to the form discards text edits.</p>'+button("backForm","Return to form")+'</div>'+
      select("missing","Missing required values",[["stop","Stop and show missing records"],["complete_pairs","Use complete pairs"],["available_cases","Use available values"],["complete_cases","Use common complete cases"]])+
      '<details id="advanced"><summary>Inspect or edit recipe</summary>'+editor("recipe","Versioned calculation",recipe)+'</details>'+
      button("preview","Preview selection",true)+'</div><div id="execute"></div>')+'</div></div>');
  attachObservations(v);
  const missing=$("#missing"),preview=$("#preview");
  missing.disabled=preview.disabled=true;
  let revision=0;
  const population=$("#population"),execute=$("#execute"),form=$("#formChoices");
  function revoke(){
    revision++;execute.replaceChildren();form.hidden=false;
    if(population.querySelector(".counts,.notice"))population.innerHTML=sample(v.table);
  }
  await methodPicker(d,v,recipe,revoke);
  if(!missing.isConnected)return;
  missing.disabled=false;
  $("#choices").addEventListener("change",e=>{
    if(e.target.id==="designReview")revoke();
  });
  bind("#preview",async()=>{
    revoke();
    const generation=revision;
    const r=JSON.parse($("#recipe").value);
    if(r?.method!==$("#method").value)throw new Error("Choose the matching method before editing the recipe.");
    r.missing=missing.value;
    if(!$("#choices").hidden&&$("#designReview")&&!$("#designReview").checked)throw new Error("Confirm the study design first.");
    const path="/versions/"+v.id;
    const {data,tag}=await api(path+"/preview","POST",r).catch(err=>{
      if(population.isConnected&&generation===revision&&err.fault?.code==="MISSING_REQUIRED"){
        const ids=err.fault.records||[];
        population.innerHTML='<p class="notice">Missing required values. Review the highlighted records and choose how to proceed.</p>'+
          table(["Record",...v.table.schema.columns.map(c=>reviewText(c.name))],v.table.sample.map((row,i)=>[i+1,...row.map((x,j)=>sampleCell(v.table,x,j))]),i=>ids.includes(i+1));
      }
      throw err;
    });
    if(!population.isConnected||generation!==revision)return;
    const pop=data.population, ex=pop.exclusions;
    population.innerHTML=counts(pop.counts)+sample(v.table,n=>ex.outside?.includes(n)?"Outside selection":ex.missing?.includes(n)?"Missing":"Used");
    form.hidden=true;
    execute.innerHTML=reviewSelection(r,v,missing.selectedOptions[0].textContent,pop,data.estimate)+
      details("Planned computation",data.recipe)+'<div class="actions">'+button("run","Run analysis",true)+button("editSelection","Edit selection")+"</div>";
    main.focus({preventScroll:true});window.scrollTo(0,0);
    bind("#editSelection",()=>{revoke();$("#method").focus()});
    bind("#run",async event=>{
      const confirm=event.currentTarget;
      await submitJob(path+"/jobs",r,tag,d,v,r,{current:()=>requireView(confirm)});
    });
  });
}
// Plot only the diagnostic preview. The complete analysis may use many
// more rows. Keep coordinates rational until scaling into the view box.
function fitPoints(r){
  const {diagnostics:rows,estimates:e,counts}=r.result;
  const {valid,read,add,sub,multiply,print,low,high}=exactMath;
  if(!Array.isArray(rows)||!rows.length||rows.length!==Math.min(counts.used,40)||
     !valid(e.slope?.value)||!valid(e.intercept?.value))return;
  const a=read(e.intercept.value),b=read(e.slope.value),points=[];
  for(const p of rows){
    if(!Number.isSafeInteger(p?.record)||p.record<=(points.at(-1)?.record||0)||p.record>counts.total||
       ![p.x,p.y,p.fitted,p.residual].every(valid))return;
    const [x,y,fitted,residual]=[p.x,p.y,p.fitted,p.residual].map(read);
    if(sub(fitted,add(a,multiply(b,x)))[0]||sub(residual,sub(y,fitted))[0])return;
    points.push({record:p.record,x,y,fitted});
  }
  function axis(values,start,span){
    const min=values.reduce(low),max=values.reduce(high),[width,scale]=sub(max,min);
    function position(v){
      if(!width)return start+span/2;
      const [n,d]=sub(v,min);
      return start+span*Number(n*scale*1000000000n/(width*d))/1e9;
    }
    return {position,constant:!width,extent:print(min)+" to "+print(max)};
  }
  return {points,horizontal:axis(points.map(p=>p.x),82,350),
    vertical:axis(points.flatMap(p=>[p.y,p.fitted]),218,-184)};
}
function linePlot(r){
  const plot=fitPoints(r);
  if(!plot)return '<p class="notice">Check the saved diagnostics before inspecting plotted records.</p>';
  const {horizontal,vertical,points}=plot;
  const x=horizontal.position,y=vertical.position,show=exactMath.print,e=r.result.estimates;
  function ticks(wide){
    function labels(key,position){
      const across=key==="x";
      let end=-Infinity,html="";
      for(const row of points.slice().sort((a,b)=>position(a[key])-position(b[key]))){
        const p=position(row[key]),name=show(row[key]);
        if(name.length>(wide?7:3)||p<end)continue;
        const at=across?'x="'+p+'" y="258" text-anchor="middle"':'x="61" y="'+(p+5)+'" text-anchor="end"';
        html+='<text '+at+' fill="currentColor">'+esc(name)+'</text>';
        end=p+(across?70:wide?22:34);
      }
      return html;
    }
    return '<g class="'+(wide?"regularTicks":"compactTicks")+'">'+labels("x",x)+labels("y",y)+'</g>';
  }
  const byX=points.slice().sort((a,b)=>x(a.x)-x(b.x)),coord=p=>x(p.x)+","+y(p.fitted);
  const line=horizontal.constant?"":'<polyline points="'+coord(byX[0])+' '+coord(byX.at(-1))+'" stroke="var(--accent)" stroke-width="3" fill="none"/>';
  return '<figure class="observedFit"><svg role="img" viewBox="0 0 480 275" aria-label="Observed values and fitted line">'+
    '<path d="M68 18V233H450" fill="none" stroke="currentColor"/>'+ticks(true)+ticks(false)+line+
    points.map(p=>'<circle data-pair="'+p.record+'" data-fit="'+y(p.fitted)+'" cx="'+x(p.x)+'" cy="'+y(p.y)+'" r="7" fill="var(--teal)" stroke="var(--paper)" stroke-width="2"><title>Record '+
      p.record+' · '+esc(show(p.x))+' → '+esc(show(p.y))+'</title></circle>').join("")+
    '<g class="pointMarker" visibility="hidden" fill="none"><line stroke="currentColor" stroke-dasharray="4 3" stroke-width="2"/>'+
    '<circle r="11" stroke="var(--teal)" stroke-width="3"/><rect x="-5" y="-5" width="10" height="10" fill="var(--accent)" stroke="var(--paper)" stroke-width="2"/></g>'+
    '</svg><figcaption>Observed pairs in teal. '+(line?'The fitted line is orange.':'This page has one predictor value.')+
    ' Showing '+points.length+' of '+r.result.counts.used+' used rows in source order. Repeated points overlap.'+
    (points.length<r.result.counts.used?" Open Inspect diagnostic rows for other observations.":"")+
    '<br>Horizontal · '+esc(e.xUnit)+' from '+esc(horizontal.extent)+
    '<br>Vertical · '+esc(e.unit)+' from '+esc(vertical.extent)+'.</figcaption></figure>'+
    '<details id="pointReview"><summary>Inspect a plotted record</summary>'+
    select("pointRecord","Plotted observation",points.map(p=>[p.record,"Record "+p.record]))+
    '<p role="status"></p><dl>'+["Predictor","Observed · ring","Fitted · square","Residual · observed minus fitted"]
      .map(title=>'<div><dt>'+title+'</dt><dd></dd></div>').join("")+'</dl><div class="pointSource"></div></details>';
}
function attachPointReview(r,openRecord){
  const box=$("#pointReview");
  if(!box)return;
  const control=$("#pointRecord"),figure=$(".observedFit"),marker=figure.querySelector(".pointMarker");
  const dots=figure.querySelectorAll("[data-pair]");
  // A visible list lets arrow keys step through coincident observations
  // without opening a system menu over the plot.
  control.size=Math.min(5,dots.length);
  control.selectedIndex=0;
  const [line,ring,square]=marker.children;
  const e=r.result.estimates,unit=e.unit,delta=intervalUnit(unit);
  if(openRecord){
    box.querySelector(".pointSource").innerHTML=button("pointSource","Inspect record");
    bind("#pointSource",e=>openRecord(Number(control.value),r.result.diagnostics[control.selectedIndex],e.currentTarget));
  }
  function render(){
    const i=control.selectedIndex,p=r.result.diagnostics[i],dot=dots[i];
    const {read,print}=exactMath;
    const values=[p.x,p.y,p.fitted,p.residual].map((v,j)=>print(read(v))+" "+[e.xUnit,unit,unit,delta][j]);
    const n=read(p.residual)[0];
    const relation=n===0n?"on":n>0n?"above":"below";
    box.querySelector("p").textContent="Record "+p.record+" lies "+relation+" the fitted line. Residual "+values[3]+".";
    box.querySelectorAll("dd").forEach((el,j)=>el.textContent=values[j]);
    if(openRecord)$("#pointSource").textContent="Inspect record "+p.record;
    const cx=dot.getAttribute("cx"),cy=dot.getAttribute("cy"),fit=dot.dataset.fit;
    marker.setAttribute("transform","translate("+cx+" 0)");
    line.setAttribute("y1",cy);
    line.setAttribute("y2",fit);
    ring.setAttribute("cy",cy);
    square.setAttribute("transform","translate(0 "+fit+")");
  }
  control.onchange=render;
  box.ontoggle=()=>marker.setAttribute("visibility",box.open?"visible":"hidden");
  for(const dot of dots)dot.addEventListener("click",()=>{
    box.open=true;
    control.value=dot.dataset.pair;
    render();
    control.focus();
  });
  render();
}
async function result(r,d,v,fresh=false){
  const a=r.result, e=a.estimates, fit=r.recipe.method==="ols1@1.0.0";
  const match=r.verification;
  const historyWarning=earlierReplayWarning(r);
  const held=retiredMethod(r.recipe.method);
  const levelHold=r.reviewLevels||r.reviewFilter;
  const inputHold=needsPreparationReview(r)||needsPreparationReview(v);
  const outcome=inputHold?preparationNotice(r,v):historyWarning?'<p class="notice" role="alert">'+esc(historyWarning)+'</p>':
    match&&!held&&!levelHold?'<p class="'+(match.state==="exact match"&&!match.environmentChanged?"good":"notice")+'">'+(fresh?"Fresh":"Recorded")+
      ' replay · '+esc(match.state)+(match.first?" · "+esc(match.first):"")+'</p>':"";
  let referenceID;
  // Opening a saved result should not scan two files or imply that the
  // last item viewed was its intended reference. Offer a direct choice.
  if(fresh&&previous&&previous.id!==r.id&&previous.dataset===d.id&&(previous.version===v.parent||previous.version===v.id)){
    referenceID=previous.id;
  }
  const title=fit?visibleTerm(e.slope)+" "+e.slope.unit:d.title;
  const available=selectedMethods.has(r.recipe.method);
  const canCorrect=available&&fit&&d.title==="Motion"&&v.raw?.sha256===sampleFiles.motion[1]&&
    canonicalJSON(d.rights)===canonicalJSON(sampleRights)&&
    canonicalJSON(v.table.schema)===canonicalJSON(motionSchema)&&
    canonicalJSON(r.recipe)===canonicalJSON({...motionRecipe,missing:"complete_pairs"});
  const quantityNotice=previousQuantityWarning(e,r.recipe.method.split("@")[0]);
  const actions=inputHold?"":levelHold?button("again",r.reviewLevels?"Review levels":"Review filter",true):button("export","Export",true)+(available?button("verify","Replay here"):"")+button("again",held?"Review "+held.replacement:"Change choices")+
    (canCorrect?button("correct","Correct record 5"):"");
  const x=v.table.schema.columns.find(c=>c.id===r.recipe.x);
  const y=v.table.schema.columns.find(c=>c.id===r.recipe.y);
  const fitHeading=fit?esc(y.name)+" by "+esc(x.name):"";
  show('<div class="row"><div>'+heading(r.recipe.method+" · "+v.id.slice(0,8),title)+'</div><div class="actions">'+actions+'</div></div>'+
    '<div class="row"><p>Run '+esc(smallID(r.id))+' · '+esc(d.title)+' · '+dayStamp(r.created)+'</p><div class="actions">'+
      button("compareRuns","Compare runs")+button("reopen","Study history")+'</div></div>'+
    (r.reviewLevels?'<p class="notice" role="alert">Review numeric levels. This calculation could count negative and positive zero separately. Use 0.0 for their shared level, check every group and outcome, then run again. The original result is preserved for inspection.</p>':"")+
    (r.reviewFilter?thresholdNotice(r.recipe,v.table.schema.columns,true):"")+
    outcome+(match&&!held&&!inputHold&&!levelHold&&!historyWarning?replayReview(match):"")+(match?details("Verification report",match):"")+
    (quantityNotice?'<p class="notice" role="alert">'+esc(quantityNotice)+'</p>':"")+
    (!held&&!available?'<p class="notice">This method is unavailable on this installation. You can still inspect the saved calculation.</p>':"")+
    (held?'<p class="notice" role="alert">'+esc(held.reason)+' This saved result is preserved. Review the replacement before starting a new analysis.</p>':"")+
    (r.recipe.family?'<p>Hypothesis family · '+esc(r.recipe.family)+'</p>':"")+
    '<div id="comparison"></div><div class="split"><div>'+
    panel((fit?'<h2>'+fitHeading+'</h2>'+linePlot(r)+'<p>Intercept '+esc(visibleTerm(e.intercept))+' '+esc(e.intercept.unit)+' · R² '+fmt(e.r2)+' · SSE '+fmt(e.sse)+' '+esc(varianceUnit(e.unit))+'</p>':estimateView(e,r.recipe,a.diagnostics||[]))+
    details("Estimates at full precision",e)+details("Residuals and diagnostics",a.diagnostics))+'</div><div>'+
    panel('<h2>Analysis population</h2>'+counts(a.counts)+populationNotes(a)+
      membershipControl(r,v)+details("Exclusions",a.exclusions)+details("Recipe",r.recipe)+fileReceipt(v)+observationControl(v)+
      libraryReport(r.environment?.blasTargets)+details("Digests and environment",{hashes:a.hashes,environment:r.environment}))+'</div></div>'+
      diagnosis(r));
  const openRecord=attachObservations(v,r);
  if(fit)attachPointReview(r,openRecord);
  attachDiagnosticOverview(r,openRecord);
  attachAssociation(r);
  attachCountTables(countTables(e,r.recipe));
  attachCoefficientFocus(e);
  bind("#compareRuns",()=>selectReference(r));
  bind("#reopen",()=>versions(d));
  if($("#diagnose")){
    bind("#readPage",()=>{
      const pos=Number($("#position").value);
      if(!Number.isInteger(pos)||pos<1||pos>Math.max(a.counts.total,1000))throw new Error("Use a positive diagnostic position within the study.");
      return diagnosticPage(r,pos-1,null,openRecord);
    });
  }
  previous={id:r.id,dataset:r.dataset,version:r.version};
  if(inputHold)return;
  bind("#again",()=>prepare(d,v,held?{...r.recipe,method:held.replacement,floatReview:false}:r.recipe));
  if(levelHold)return;
  bind("#export",()=>exportsFor(r,d,v));
  if(available)bind("#verify",async()=>{
    const path="/runs/"+r.id+"/replays";
    const {data,tag}=await api(path+"/preview","POST");
    show(heading("Verification","Replay in this library")+
      panel("<p>Rebuild from "+esc(data.originalBytes)+" original bytes, without a cache. No export will be created.</p>"+
        (data.environmentChanged?'<p class="notice">The runtime changed. Review all differences, including numeric tolerances.</p>':"")+
        libraryPreview(data)+details("Version and recipe",{version:data.version,recipe:data.recipe})+
        '<div class="actions">'+button("localReplay","Confirm local replay",true)+button("cancelReplay","Back to run")+"</div>"));
    bind("#cancelReplay",()=>result(r,d,v));
    bind("#localReplay",()=>submitJob(path,{},tag,d,v,r.recipe,{referenceRun:r.id,reference:r.result}));
  });
  if($("#correct"))bind("#correct",()=>motion(d,v));
  if(referenceID)await loadComparison($("#comparison"),referenceID,r,true);
}
