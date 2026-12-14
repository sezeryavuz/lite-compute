// SPDX-License-Identifier: Apache-2.0
"use strict";
// Sort object names by UTF-16 code units, exactly as the manifest serializer.
// Comparing with the original UTF-8 rejects duplicate keys and lossy numbers.
const isolatedSurrogate=/[\ud800-\udfff]/u;
function canonicalJSON(value,depth=0) {
  if(typeof value==="string"&&isolatedSurrogate.test(value))throw new Error("Invalid Unicode text.");
  if(depth>16)throw new Error("Nested metadata exceeds the limit.");
  if(Array.isArray(value))return "["+value.map(x=>canonicalJSON(x,depth+1)).join(",")+"]";
  if(value!==null&&typeof value==="object")return "{"+Object.keys(value).sort()
    .map(k=>canonicalJSON(k,depth+1)+":"+canonicalJSON(value[k],depth+1)).join(",")+"}";
  if(typeof value==="number"&&!Number.isFinite(value))throw new Error("Invalid numeric metadata.");
  return JSON.stringify(value);
}
function reviewableReceipts(m){
  if(!Object.hasOwn(m,"fileReceipts"))return true;
  const entries=m.fileReceipts;
  if(!["recipe","full"].includes(m.mode)||!Array.isArray(entries)||!entries.length||entries.length>64)return false;
  let last=0;
  for(const item of entries){
    if(!exactFields(item,["source","bytes","sha256","origin"]))return false;
    const {source,bytes,sha256,origin:o}=item;
    if(!Number.isSafeInteger(source)||source<=last||source>64||!Number.isSafeInteger(bytes)||bytes<=0||bytes>128*2**20||
      typeof sha256!=="string"||!/^[a-f0-9]{64}$/.test(sha256)||
      !exactFields(o,["recordId","versionDoi","fileKey","checksum","metadataDigest"])||
      !Object.values(o).every(value=>typeof value==="string")||
      !/^[1-9][0-9]{0,17}$/.test(o.recordId)||!/^10[.][0-9]{4,9}\/[a-zA-Z0-9_.-]{1,128}$/.test(o.versionDoi)||
      !/^[A-Za-z0-9_][A-Za-z0-9 ._-]{0,199}$/.test(o.fileKey)||o.fileKey.includes("..")||!receiptFormat(o)||
      !/^[a-f0-9]{64}$/.test(o.metadataDigest)||
      (o.checksum!=="sha256:"+sha256&&!/^md5:[a-f0-9]{32}$/.test(o.checksum)))return false;
    last=source;
  }
  return true;
}

function listedReceipts(m,fromSender){
  if(!m.fileReceipts)return "";
  const info=fromSender?"These receipts are the sender’s record of acquisition. Replay checks the original bytes locally. It makes no provider request and records no new acquisition.":
    "These acquisition details will be visible to the recipient. Older readers may require a new export with this option off.";
  return '<section id="receiptList"><h3>File receipts</h3><p>'+info+'</p>'+
    m.fileReceipts.map(({source,bytes,sha256,origin})=>
      '<h4>Source '+esc(source)+' · '+esc(reviewText(origin.fileKey))+' · '+esc(humanBytes(bytes))+'</h4>'+
      responsiveTable("File receipt for source "+source,["Evidence","Declaration"],[["Record",origin.recordId],["Version DOI",origin.versionDoi],
        ["Declared checksum",origin.checksum],["Source SHA-256",sha256],["Metadata SHA-256",origin.metadataDigest]]))
      .join("")+'</section>';
}

async function exportsFor(r,d,v){
  const modes=[],rights=d.rights;
  if(rights.results){
    modes.push(["receipt","Receipt"]);
    if(rights.metadata){
      modes.push(["recipe","Recipe"]);
      if(rights.rows&&rights.originals)modes.push(["full","Full"]);
    }
  }
  show(heading("Sharing review","What travels?")+
    panel('<p>Audience · '+esc(d.rights.audience)+'</p>'+
    table(["Mode","Includes","Replay"],[["Receipt","Approved summaries","No"],["Recipe","Recipe, hashes, environment","Bring matching inputs"],["Full","All original rows, even excluded ones, and available diagnostic records","From supplied files"]])+
    '<p>Original files may contain spreadsheet formulas. Open only in a safe viewer. Verify checksums through a trusted channel.</p>'+
    (modes.length?'<p>Available modes depend on all contributing sources. Review files to check their current permissions.</p>'+
      select("mode","Export mode",modes)+
      (rights.metadata&&(v.origin||v.inputs?.length)?
        '<div id="receiptOption" hidden>'+check("includeReceipts","Include available provider records, file names and checksums.")+'</div>':"")+
      button("examine","Review files"):
      '<p class="notice">No sharing permission. You can still replay this study in the library.</p>')+
    '<div id="package"></div>')+button("back","Back to run"));
  bind("#back",()=>result(r,d,v));
  if(!modes.length)return;
  const choice=$("#mode"),target=$("#package"),path="/runs/"+r.id+"/exports";
  let selection=0;
  const opt=$("#includeReceipts");
  const clearReview=()=>{selection++;target.replaceChildren()};
  if(opt)opt.onchange=clearReview;
  choice.onchange=()=>{
    if(opt){
      opt.checked=false;
      $("#receiptOption").hidden=choice.value==="receipt";
    }
    clearReview();
  };
  bind("#examine",async()=>{
    const mode=choice.value,intent={mode,audience:rights.audience},ticket=++selection;
    if(mode!=="receipt"&&opt?.checked)intent.fileReceipts=true;
    target.replaceChildren();
    const preview=await api(path+"/preview","POST",intent);
    const digest=await hash(encoder.encode(canonicalJSON(preview.data)));
    if(!target.isConnected||ticket!==selection)return;
    const m=preview.data;
    if(m.mode!==mode||m.audience!==intent.audience||m.format!=="litecompute@1"||!reviewableReceipts(m)||
       (m.fileReceipts&&!intent.fileReceipts)||
       (intent.fileReceipts&&v.origin&&(!Array.isArray(m.fileReceipts)||m.fileReceipts.length!==1||
        canonicalJSON(m.fileReceipts[0])!==canonicalJSON({source:1,bytes:v.raw.bytes,sha256:v.raw.sha256,origin:v.origin}))))
      throw new Error("This preview differs from your sharing options. Review the study and permissions.");
    const payload=preview.data.parts.reduce((n,p)=>n+p.bytes,0);
    target.innerHTML='<h2>Review '+esc(mode)+' · '+humanBytes(payload)+' of payloads</h2>'+
      (mode==="full"?'<p class="notice">This includes every permitted original, including unselected and excluded rows.</p>':"")+
      (intent.fileReceipts&&!m.fileReceipts?"<p>No provider file receipts are available for this study.</p>":listedReceipts(m,false))+
      table(["File","Bytes"],preview.data.parts.map(p=>[p.label,p.bytes]))+
      '<p>Send the manifest SHA-256 separately through a trusted channel.</p><code id="manifestDigest">'+digest+'</code>'+
      details("Manifest and individual SHA-256 digests",preview.data)+button("save","Confirm and save",true)+
      '<p id="downloadState" role="status"></p>';
    bind("#save",async()=>{
      const ex=await post(path,intent,preview.tag);
      if(!target.isConnected||ticket!==selection)return;
      if(canonicalJSON(ex.manifest)!==canonicalJSON(preview.data))throw new Error("Sharing details changed. Review the export again.");
      const a=document.createElement("a");
      a.href="/api/v1/exports/"+encodeURIComponent(ex.id)+"/bundle";
      a.download=mode+".lcr";
      a.click();
      $("#downloadState").textContent="Check your browser for the download. Inspect the saved file in Replay to verify its integrity.";
    });
  });
}

const metadataLimit=2**20;
function damaged(message="Check the files and their SHA-256 digests."){
  throw new Error("CORRUPT · "+message);
}
function replayCapacity(message="Check source size and remaining storage."){
  throw new Error("BLOCKED · "+message);
}
function exactFields(value,keys){
  return value!==null&&typeof value==="object"&&!Array.isArray(value)&&
    Object.keys(value).length===keys.length&&keys.every(k=>Object.hasOwn(value,k));
}
function readControl(bytes){
  try{
    const text=decoder.decode(bytes),value=JSON.parse(text);
    if(bytes[0]===123&&canonicalJSON(value)===text)return value;
  }catch{
    // A syntax error can quote private file content. Show a fixed diagnostic.
  }
  damaged("Use canonical UTF-8 JSON metadata.");
}
function sourceName(index,item){
  return "source-"+String(index+1).padStart(2,"0")+"."+item.schema.format.split("@")[0];
}

// Inspect headers with fixed reads before parsing control JSON or hashing
// inputs. Every original and diagnostic stays a slice of the selected file.
async function bundleFrames(file,limits,current){
  if(!file.size||file.size>limits.saved+2*metadataLimit)replayCapacity("The bundle is empty or exceeds this profile.");
  const files=new Map();
  let pos=0,control=0,data=0;
  while(pos<file.size){
    current();
    const bytes=new Uint8Array(await file.slice(pos,pos+101).arrayBuffer());
    const end=bytes.indexOf(10);
    if(end<1||bytes.subarray(0,end).some(c=>c<32||c>126))damaged("Invalid part header.");
    const match=/^(manifest\.json|recipe\.json|result\.json|environment\.json|diagnostics\.jsonl|checksums\.sha256|source-\d\d\.(?:csv|tsv|json|jsonl|parquet)) ([1-9][0-9]{0,10})$/.exec(decoder.decode(bytes.subarray(0,end)));
    if(!match||files.size>=70||files.has(match[1]))damaged("Check part labels and lengths.");
    const name=match[1],size=Number(match[2]);
    pos+=end+1;
    if(size>file.size-pos)damaged("A part is truncated.");
    if(name.startsWith("source-")||name==="diagnostics.jsonl"){
      data+=size;
      if(size>limits.source||data>limits.saved)replayCapacity();
    }else{
      control+=size;
      if(control>metadataLimit)replayCapacity("The combined metadata exceeds 1 MiB.");
    }
    files.set(name,file.slice(pos,pos+size));
    pos+=size;
  }
  const labels=[...files.keys()];
  if(labels[0]!=="manifest.json"||labels.at(-1)!=="checksums.sha256"||labels.length<3)damaged("Missing manifest or checksums.");
  return {files,labels};
}
async function checkFile(file,name,expected,current){
  const digest=await fileDigest(file,(n,total)=>{
    current();
    $("#status").textContent="Checking "+name+" · "+Math.floor(100*n/total)+"%";
  });
  current();
  return digest===expected;
}
async function inspectBundle(file,trusted,limits,current){
  const {files,labels}=await bundleFrames(file,limits,current);
  const bytes=new Uint8Array(await files.get("manifest.json").arrayBuffer());
  const digest=await hash(bytes);
  if(trusted&&digest!==trusted)damaged("The manifest differs from the supplied SHA-256.");
  const m=readControl(bytes);
  const fields=["format","mode","audience","parts"];
  if(m&&Object.hasOwn(m,"fileReceipts")){
    if(!reviewableReceipts(m))damaged("Invalid file receipt list.");
    fields.push("fileReceipts");
  }
  if(!exactFields(m,fields)||typeof m.audience!=="string"||!m.audience.trim()||
    !Array.isArray(m.parts)||m.parts.length!==files.size-2)damaged("Invalid manifest.");
  if(m.format!=="litecompute@1"||!["full","recipe","receipt"].includes(m.mode))replayCapacity("Use a compatible bundle reader.");
  const expected=m.mode==="receipt"?["result.json"]:["recipe.json","result.json","environment.json"];
  const names=labels.slice(1,-1);
  if(names.slice(-expected.length).join()!==expected.join()||
    (m.mode!=="full"&&names.length!==expected.length))damaged("Unexpected payloads for this mode.");
  let sums=digest+"  manifest.json\n";
  for(const [i,p] of m.parts.entries()){
    if(!exactFields(p,["label","bytes","sha256"])||p.label!==names[i]||p.bytes!==files.get(p.label).size||
      typeof p.sha256!=="string"||!/^[a-f0-9]{64}$/.test(p.sha256))damaged("A length, label or digest is invalid.");
    sums+=p.sha256+"  "+p.label+"\n";
  }
  const lines=new Uint8Array(await files.get("checksums.sha256").arrayBuffer());
  if(lines.length!==sums.length||lines.some((x,i)=>sums.charCodeAt(i)!==x))damaged("Check the checksum list.");
  const values=new Map();
  for(const p of m.parts){
    current();
    const blob=files.get(p.label);
    if(expected.includes(p.label)){
      const content=new Uint8Array(await blob.arrayBuffer());
      if(await hash(content)!==p.sha256)damaged();
      values.set(p.label,readControl(content));
    }else if(!await checkFile(blob,p.label,p.sha256,current))damaged();
  }
  const reference=values.get("result.json");
  if(m.mode==="receipt"){
    if(!exactFields(reference,["run","method","counts","estimates","warnings","reproducible"])||
      reference.reproducible!==false||typeof reference.method!=="string"||typeof reference.run!=="string"||
      !exactFields(reference.counts,["total","selected","used"])||
      !Object.values(reference.counts).every(x=>Number.isSafeInteger(x)&&x>=0)||
      reference.counts.used>reference.counts.selected||reference.counts.selected>reference.counts.total||
      !reference.estimates||typeof reference.estimates!=="object"||Array.isArray(reference.estimates)||
      !(reference.warnings===null||Array.isArray(reference.warnings)))damaged("Invalid summary receipt.");
    return {digest,m,reference};
  }
  const plan=values.get("recipe.json"),environment=values.get("environment.json");
  const req={manifest:m,plan,reference,environment,checksums:sums};
  current();
  const review=await post("/replays/inspect",req);
  return {digest,m,reference,req,review,files};
}

function filePicker(index,item){
  return '<h3>Source '+(index+1)+' · '+esc(item.rights.citation)+'</h3>'+
    '<p>'+esc(item.rights.creator)+' · '+esc(item.rights.license)+' · version '+esc(item.rights.version)+'</p>'+
    '<p>Original SHA-256</p><code>'+esc(item.sha256)+'</code>'+
    label("Matching bytes for "+sourceName(index,item),'<input type="file" id="match'+index+'">');
}

function libraryPreview(review){
  return review.blasPending?"<p>OpenBLAS selects its targets during calculation. Replay will compare the recorded environment after the worker finishes.</p>":"";
}
function referenceBytes(bundle){
  if(!bundle.review.environmentChanged&&!bundle.review.blasPending)return 0;
  return bundle.files.get("diagnostics.jsonl")?.size||0;
}
function bundleSummary(bundle,trusted){
  const {digest,m,reference}=bundle;
  const intro='<h2>'+esc(m.mode[0].toUpperCase()+m.mode.slice(1))+' · '+esc(m.audience)+'</h2>'+
    '<p>All '+m.parts.length+' payload digests agree with the manifest.</p>'+
    '<p>'+(trusted?"The supplied SHA-256 agrees.":"Verify this SHA-256 independently. Internal consistency cannot establish origin.")+'</p><code>'+digest+'</code>'+
    details("Manifest and payload sizes",m);
  if(m.mode==="receipt"){
    const n=reference.counts;
    return intro+'<p class="notice">Read only · This receipt cannot reproduce the calculation.</p>'+
      '<h3>'+esc(reference.method)+'</h3>'+table(["Present","Selected","Used"],[[n.total,n.selected,n.used]])+
      '<h3>Reported estimates</h3><pre>'+pretty(reference.estimates)+'</pre>'+details("Receipt and warnings",reference);
  }
  const {review,req:{plan}}=bundle;
  const stage=referenceBytes(bundle);
  const environment=review.environmentChanged?"The calculation environment differs. Inspect the two records after replay.":
    review.blasPending?"The known installation settings match.":"The reported calculation environment matches this library.";
  const sources=plan.sources.flatMap((item,i)=>item.transform?[]:[[i,item]]);
  return intro+'<p>'+esc(plan.recipe.method)+' · '+sources.length+' original files · '+plan.sources.length+' versions</p>'+
    '<p>'+environment+'</p>'+libraryPreview(review)+libraryReport(bundle.req.environment.blasTargets)+
    (stage?'<p>Replay will store '+humanBytes(stage)+' of reference diagnostics as a temporary draft to compare any changed values.</p>':"")+
    listedReceipts(m,true)+details("Source rights and recipe",plan)+details("Reference environment",bundle.req.environment)+
    (m.mode==="recipe"?'<p>Obtain all originals independently. Select each matching file before authorizing a new import. No source bytes are included.</p>'+
      sources.map(([i,item])=>filePicker(i,item)).join(""):'<p>Originals · '+humanBytes(review.originalBytes)+' including any reference diagnostics.</p>')+
    '<p>Replay creates new datasets and rebuilds every preparation step. If a later step fails, check the library for saved inputs and drafts before retrying.</p>'+
    check("permit","I verified the source, audience and permissions. I approve storing and processing these inputs and any required reference diagnostics in this library.")+
    button("recompute","Import and replay",true);
}

// Verify the complete set of independently supplied files before creating
// even the first dataset. The server verifies each part again on upload.
async function matchingFiles(bundle,current){
  const {req,files,m}=bundle;
  const {limits,usage}=await get("/storage");
  current();
  const originals=new Map();
  let total=referenceBytes(bundle);
  for(const [i,item] of req.plan.sources.entries()){
    if(item.transform)continue;
    const name=sourceName(i,item);
    const blob=m.mode==="recipe"?$("#match"+i).files[0]:files.get(name);
    if(!blob)throw new Error("INCOMPLETE · Supply "+name+" before replay.");
    const receipt=m.fileReceipts?.find(row=>row.source===i+1);
    if(receipt&&blob.size!==receipt.bytes)throw new Error("DIFFERENT · Check the file length for source "+(i+1)+".");
    total+=blob.size;
    if(!blob.size||blob.size>limits.source||total>limits.saved)replayCapacity();
    originals.set(i,blob);
  }
  if(total>Math.min(usage.available,usage.diskAvailable))replayCapacity("The inputs exceed the available storage. Review Storage before retrying.");
  if(m.mode==="recipe"){
    for(const [i,blob] of originals){
      const item=req.plan.sources[i];
      if(!await checkFile(blob,sourceName(i,item),item.sha256,current)){
        throw new Error("DIFFERENT · Check the original bytes for source "+(i+1)+".");
      }
    }
  }
  current();
  const review=await post("/replays/inspect",req);
  current();
  if(review.environmentChanged!==bundle.review.environmentChanged||review.blasPending!==bundle.review.blasPending)
    replayCapacity("The environment changed. Inspect this bundle again.");
  return originals;
}
async function rebuildStudy(bundle,current){
  const originals=await matchingFiles(bundle,current),rebuilt=[];
  const {req,files}=bundle;
  for(const [i,item] of req.plan.sources.entries()){
    current();
    let d,v;
    if(item.transform){
      const parents=item.inputs.map(index=>rebuilt[index]);
      d=parents[0].d;
      const path="/versions/"+parents[0].v.id+"/transforms";
      const transform={...item.transform,right:parents[1]?.v.id||"",note:"Rebuilt for replay"};
      const {tag}=await api(path+"/preview","POST",transform);
      current();
      v=await post(path,transform,tag);
    }else{
      d=await post("/datasets",{title:"Replay · source "+(i+1),rights:item.rights});
      current();
      const u=await post("/datasets/"+d.id+"/drafts",originals.get(i));
      current();
      const {data,tag}=await checkSource(u.id,item.schema);
      current();
      if(data.table.typed!==item.typed)throw new Error("DIFFERENT · Typed values differ for source "+(i+1)+".");
      v=await post("/datasets/"+d.id+"/versions",{draft:u.id},tag);
    }
    if(v.table.typed!==item.typed)throw new Error("DIFFERENT · Rebuilt values differ at version "+(i+1)+".");
    rebuilt.push({d,v});
  }
  current();
  const {d,v}=rebuilt.at(-1),request={...req,version:v.id};
  if(referenceBytes(bundle)){
    const draft=await post("/datasets/"+d.id+"/drafts",files.get("diagnostics.jsonl"));
    current();
    request.diagnosticDraft=draft.id;
  }
  const {tag}=await api("/replays/preview","POST",request);
  current();
  await submitJob("/replays",request,tag,d,v,req.plan.recipe,{current,reference:req.reference});
}

function receive(){
  show(heading("Offline verification","Replay a study")+
    panel('<p>Read a summary receipt, match independently acquired files to a recipe, or replay a full study. A bundle never fetches data or installs a runtime.</p>'+
      label("Bundle",'<input type="file" accept=".lcr" id="bundle">')+
      label("Manifest SHA-256 from a trusted channel (optional)",'<input id="trusted" type="text" autocomplete="off" spellcheck="false">')+
      button("inspect","Inspect bundle",true)+'<div id="transfer"></div>'));
  const target=$("#transfer"),input=$("#bundle"),trusted=$("#trusted");
  let sequence=0;
  const reset=()=>{sequence++;target.replaceChildren();notify("")};
  input.onchange=trusted.oninput=reset;
  bind("#inspect",async()=>{
    reset();
    const id=sequence,f=input.files[0],expected=trusted.value.trim().toLowerCase();
    const current=()=>{
      if(!target.isConnected||sequence!==id)throw Object.assign(new Error("Review changed."),{abandoned:true});
    };
    if(!f)throw new Error("Choose a bundle to inspect.");
    if(expected&&!/^[a-f0-9]{64}$/.test(expected))throw new Error("Supply all 64 hexadecimal digits of the manifest SHA-256.");
    const {limits}=await get("/storage");
    current();
    const bundle=await inspectBundle(f,expected,limits,current);
    current();
    target.innerHTML=bundleSummary(bundle,expected);
    if(bundle.m.mode==="receipt")return;
    const permit=$("#permit");
    target.querySelectorAll('input[type="file"]').forEach(el=>el.onchange=()=>{permit.checked=false;notify("")});
    bind("#recompute",async()=>{
      if(!permit.checked)throw new Error("Confirm rights first.");
      const fields=[input,trusted,$("#inspect"),...target.querySelectorAll("input")];
      fields.forEach(el=>el.disabled=true);
      try{await rebuildStudy(bundle,current)}
      finally{fields.forEach(el=>el.disabled=false)}
    });
  });
}
