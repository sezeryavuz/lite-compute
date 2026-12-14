// SPDX-License-Identifier: Apache-2.0
"use strict";

const readerNames=[["csv","CSV"],["tsv","TSV"],["json","JSON array"],["jsonl","JSON Lines"],["parquet","Parquet"],["csv@1.0.0","Exact CSV · decimal millionths"]];
const readers = () => readerNames.filter(([id])=>canRead(id));
const types=[["text","Text"],["id","Identifier"],["bool","Boolean"],["int64","Signed integer"],["decimal","Exact decimal"],["float64","Binary64"],["category","Category"],["ordered","Ordered category"],["date","Date"],["timestamp","UTC timestamp"]];
function inputText(id){
  return $("#"+id).value.trim();
}
function receiptFormat(origin){
  const match=typeof origin?.fileKey==="string"&&/\.(csv|tsv|json|jsonl|parquet)$/.exec(origin.fileKey);
  return match?match[1]:"";
}

function fileReceipt(record){
  const source=record?.origin;
  if(!source)return "";
  const fields=[["Record",source.recordId],["Version DOI",source.versionDoi],
    ["File",source.fileKey],["Declared checksum",source.checksum],
    ["Local SHA-256",record.raw?.sha256],["Metadata SHA-256",source.metadataDigest]];
  const caution=String(source.checksum).startsWith("md5:")?
    "<p>MD5 is a legacy transfer check. Compare the local SHA-256 with an independent copy.</p>":"";
  return '<details id="transferEvidence"><summary>File receipt · '+esc(source.fileKey)+'</summary>'+
    '<p>Saved at transfer time. This view reads the library only. A checksum alone cannot verify authorship or permission to share.</p>'+
    '<dl>'+fields.map(([name,value])=>'<dt>'+name+'</dt><dd><code>'+esc(value)+'</code></dd>').join("")+'</dl>'+caution+'</details>';
}

function provenance(rights={}){
  return '<h2>Source and rights</h2><p>Document the permission you have for this particular version. Leave every uncertain sharing permission off.</p>'+
    '<div class="fields">'+field("creator","Creator",rights.creator)+field("source","Source",rights.source??"Local")+
      field("citation","Citation",rights.citation)+field("persistentId","Persistent identifier, if any",rights.persistentId)+
      field("edition","Source version",rights.version)+field("retrieved","Retrieved on",rights.retrieved??dayStamp(Date.now()/1000),"date")+
      field("license","License or terms",rights.license)+field("basis","Processing basis",rights.basis)+
      field("audience","Permitted audience",rights.audience??"Owner")+
      field("expires","Permission ends, local time","","datetime-local")+'</div>'+
    check("process","I may process these observations.")+check("retain","I may retain the original and derived data locally.")+
    '<h3>Additional sharing permissions</h3>'+
    '<div class="fields">'+check("shareMetadata","Source metadata")+check("shareResults","Result summaries")+
      check("shareRows","Row details and diagnostics")+check("shareOriginals","All original records")+'</div>'+
    check("confirm","I reviewed this edition and confirm the permissions above.");
}
function readRights(){
  const rights={creator:inputText("creator"),citation:inputText("citation"),version:inputText("edition"),source:inputText("source"),
    license:inputText("license"),retrieved:inputText("retrieved"),basis:inputText("basis"),audience:inputText("audience")};
  if(!Object.values(rights).every(Boolean))throw new Error("Complete the source, citation, date, version, license, processing basis and audience.");
  if(!["process","retain","confirm"].every(id=>$("#"+id).checked))throw new Error("Review processing and retention rights before you upload.");
  const end=inputText("expires");
  const expires=end?Math.floor(new Date(end).getTime()/1000):0;
  if(end&&(!Number.isSafeInteger(expires)||expires<=Date.now()/1000||expires>253402300799))throw new Error("Check when this permission expires.");
  return {...rights,expires,process:true,retain:true,confirmed:true,persistentId:inputText("persistentId"),
    metadata:$("#shareMetadata").checked,results:$("#shareResults").checked,rows:$("#shareRows").checked,originals:$("#shareOriginals").checked,fetch:false};
}

function importTable(d=null,parent=null){
  const replacement=Boolean(d&&parent);
  show(heading(replacement?"New version · "+smallID(parent.id):"Local import",d?.title||"Review a source")+
    '<div class="split sourcePage"><div>'+panel('<h2>Choose a local table</h2>'+
      (replacement?'<p>The original remains available. To change the citation or permissions, import a separate dataset.</p>':
        field("title","Study title")+field("description","Description, optional")+field("tags","Tags separated by commas, optional"))+
      '<div class="drop" id="drop">'+label("Select or drop one file",'<input type="file" id="file" accept=".csv,.tsv,.json,.jsonl,.parquet">')+
        '<p id="fileStatus">No file selected.</p></div>'+select("reader","Reader",readers())+
      '<p id="readerHelp"></p>')+
      panel('<h2>Before you continue</h2><p>Use a permitted, non-sensitive source. Only the bytes and chosen settings go to your own service. This screen does not contact data providers.</p>'+
        '<p id="availableSpace">Checking available storage…</p>')+'</div>'+
      panel((replacement?'<h2>Confirm the original rights</h2>'+details("Existing permission record",d.rights)+
        check("confirm","These permissions and this source edition still apply."):provenance())+
        button("review","Create and inspect draft",true))+'</div>');
  const control=$("#reader"),fileInput=$("#file"),drop=$("#drop"),info=$("#availableSpace");
  const consent=$("#confirm"),source=$(".sourcePage");
  let revision=0;
  function invalidate(event){
    revision++;
    if(event?.target!==consent)consent.checked=false;
  }
  source.addEventListener("input",invalidate);
  source.addEventListener("change",invalidate);
  const status=get("/storage").then(s=>{
    if(info.isConnected)info.textContent=humanBytes(s.limits.source)+" per source · "+s.limits.columns+" columns per table in this library · "+humanBytes(s.usage.available)+" currently available. Drafts expire after "+s.limits.draftHours+" h.";
    return s;
  }).catch(()=>{if(info.isConnected)info.textContent="Space unavailable. Reopen to refresh.";return null});
  let chosen;
  const help=()=>{
    $("#readerHelp").textContent=control.value==="csv@1.0.0"?
      "Use UTF-8, up to 16 numeric columns, 50,000 observations, 8 MiB and no more than six decimal places. An empty field means missing.":
      "Use UTF-8 text with unique headers or a flat JSON or Parquet table. Review the delimiter, quoted fields, missing tokens and all units before freezing.";
  };
  control.value=parent?.table.schema.format||readers()[0][0];
  if(!hasColumnar())fileInput.accept=".csv";
  control.onchange=help;
  help();
  const choose=files=>{
    invalidate();
    chosen=files.length===1?files[0]:null;
    $("#fileStatus").textContent=chosen?chosen.name+" · "+humanBytes(chosen.size):"Choose exactly one file.";
    if(!chosen)return;
    const ext=chosen.name.split(".").pop().toLowerCase();
    if(readers().some(([k])=>k===ext)&&!(ext==="csv"&&control.value==="csv@1.0.0"))control.value=ext;
    help();
  };
  fileInput.onchange=()=>choose(fileInput.files);
  drop.ondragover=e=>{e.preventDefault();drop.classList.add("over")};
  drop.ondragleave=()=>drop.classList.remove("over");
  drop.ondrop=e=>{
    e.preventDefault();drop.classList.remove("over");fileInput.value="";choose(e.dataTransfer.files);
  };
  bind("#review",async()=>{
    const file=chosen,format=control.value,review=revision;
    let created=false;
    function current(){
      requireView(fileInput);
      if(review!==revision||file!==chosen||format!==control.value||!consent.checked){
        consent.checked=false;
        const saved=created?" An empty dataset was saved. Review it in Library.":"";
        throw new Error("Import choices changed. Check the file and permissions again."+saved);
      }
    }
    if(!file||!file.size)throw new Error("Choose one non-empty file.");
    const rights=d?d.rights:readRights();
    if(!$("#confirm").checked)throw new Error("Confirm the current permissions.");
    const title=d?.title||inputText("title");
    if(!title)throw new Error("Name the study.");
    const description=d?.description||$("#description")?.value||"";
    const tags=d?d.tags:inputText("tags").split(",").map(s=>s.trim()).filter(Boolean);
    const capacity=await status;
    current();
    if(!capacity)throw new Error("Review available capacity before uploading.");
    const limit=Math.min(capacity.usage.available,capacity.limits.source,format==="csv@1.0.0"?8388608:Infinity);
    if(file.size>limit)throw new Error("The file exceeds the current source or available storage limit.");
    // Hash the selected file locally before writing metadata. Recheck
    // the same confirmation after each asynchronous boundary.
    const digest=await sourceDigest(file,current);
    current();
    const dataset=d||await post("/datasets",{title,description,tags,rights});
    created=!d;
    current();
    const {data:draft}=await api("/datasets/"+dataset.id+"/drafts","POST",file,null,{parent:parent?.id,digest});
    requireView(fileInput);
    if(review!==revision){
      consent.checked=false;
      throw new Error("The original upload was already sent. Check the saved draft in Library before trying again.");
    }
    await inspectDraft(dataset,draft,format,parent);
  });
}

async function resumeDraft(d,entry){
  show(heading("Private draft",d.title)+panel('<p id="loadingReview" role="status">Checking the latest review…</p>'));
  const loading=$("#loadingReview"),id=entry.id;
  let initial,parent=null;
  try{
    initial=await api("/drafts/"+id);
    const u=initial.data;
    // Validation may have progressed. The draft, source and parent are fixed.
    if(u?.id!==id||u.dataset!==d.id||u.raw?.sha256!==entry.sha256||
        u.raw?.bytes!==entry.bytes||u.parent!==entry.parent)
      throw new Error("The source does not match the selected draft. Check the study history.");
    if(u.parent){
      parent=await get("/versions/"+u.parent);
      if(parent?.id!==u.parent||parent.dataset!==d.id)
        throw new Error("The parent version does not match the selected draft. Check the study history.");
    }
  }catch(err){
    if(!loading.isConnected||err.abandoned)return;
    loading.outerHTML='<p>This draft could not be opened. Refresh the study to check which uploads are still available.</p>'+
      button("backToStudy","Study history");
    bind("#backToStudy",()=>versions(d));
    throw err;
  }
  if(!loading.isConnected)return;
  const u=initial.data, review=u.validation;
  const required=u.table?.schema.format||review?.schema.format||parent?.table.schema.format||receiptFormat(u.origin);
  if(required&&!canRead(required)){
    show(heading("Private draft",d.title)+panel(columnarOff+fileReceipt(u)+
      details("Current review",{raw:u.raw,parent:u.parent,review,schema:u.table?.schema})+
      button("backToStudy","Study history")));
    bind("#backToStudy",()=>versions(d));
    return;
  }
  if(u.table){
    freezeReview(d,u,u.table.schema,initial.tag,null,parent);
    return;
  }
  const state=review?.state, fault=review?.error;
  const spec=review?.schema;
  const selected=required||readers()[0][0];
  const info=state==="failed"&&fault?fault.code+" · "+fault.message:state==="cancelled"?"The last review was cancelled.":"This draft has no frozen version.";
  show(heading("Private draft",d.title)+
    panel('<h2>'+humanBytes(u.raw.bytes)+' · '+esc(smallID(u.id))+'</h2><p>'+esc(info)+'</p>'+
      fileReceipt(u)+details("Source and current review",{raw:u.raw,parent:u.parent,review})+
      select("resumeReader","Review format",readers())+
      '<div class="actions">'+button("inspectAgain","Inspect this source",true)+button("backToStudy","Study history")+'</div>'));
  $("#resumeReader").value=selected;
  bind("#inspectAgain",()=>inspectDraft(d,u,$("#resumeReader").value,parent,spec));
  bind("#backToStudy",()=>versions(d));
  if(["queued","running","cancelling"].includes(state)){
    const checked=await checkSource(id,spec,initial);
    freezeReview(d,checked.data,checked.data.table.schema,checked.tag,null,parent);
  }
}

async function inspectDraft(d,draft,format,parent=null,restore=null){
  show(heading("Private draft",d.title)+panel('<h2>Inspecting the source…</h2>'+
    '<p>Only a sample is read for suggestions. Full validation follows your review.</p>'+
    fileReceipt(draft)+details("Verified upload",draft.raw)+'<div id="retryInspection"></div>'));
  const target=$("#retryInspection");
  try{
    const result=await post("/drafts/"+draft.id+"/inspect",{format});
    if(target.isConnected){
      const cols=result.inspection.proposal.columns;
      const match=restore?.format===format&&restore.columns.length===cols.length&&restore.columns.every((c,i)=>c.name===cols[i].name);
      schemaReview(d,draft,result.inspection,parent,match?restore:null);
    }
  }catch(e){
    if(target.isConnected){
      target.innerHTML=select("otherReader","Review format",readers())+button("inspectAgain","Inspect with this reader");
      $("#otherReader").value=format;
      bind("#inspectAgain",()=>inspectDraft(d,draft,inputText("otherReader"),parent));
    }
    throw e;
  }
}

function tokenList(text){
  return text.split(/\r?\n/).filter(line=>line.length);
}
function sourcePages(q){
  if(!q.physical)return "";
  const count=(n,singular,plural)=>n+" "+(n===1?singular:plural);
  const counts=[count(q.rowGroups,"row group","row groups"),count(q.pages,"page","pages"),
    count(q.dictionaryPages,"dictionary","dictionaries"),count(q.checkedPages,"page checksum","page checksums")+" verified"].join(" · ");
  return '<h3>Parquet storage</h3><p>'+esc(counts)+'</p><p>'+
    (q.valueBytes===undefined?"Full validation checks expanded values, including reuse of dictionary entries.":
      esc(humanBytes(q.valueBytes)+" in expanded values · "+humanBytes(q.expansionLimit)+" limit"))+'</p>';
}
function physicalColumn(q,i){
  const c=q.physical?.[i];
  if(!c)return "";
  const kind=c.kind==="integer"?(c.signed?"Signed ":"Unsigned ")+c.bits+"-bit integer":
    c.kind==="decimal"?"Decimal · precision "+c.precision+" · scale "+c.scale:
    c.utc?"UTC instant · "+c.tick:c.kind;
  const storage=["BOOLEAN","INT32","INT64","","FLOAT","DOUBLE","BYTE_ARRAY","FIXED_LEN_BYTE_ARRAY"][c.storage];
  const warning=c.kind.startsWith("binary")?" Source values already have floating-point precision.":"";
  return '<p class="examplesText">Stored as '+esc(storage+" · "+kind+" · "+(c.nullable?"nullable":"required")+warning)+'</p>';
}
function columnsReview(p,exact){
  const absent=new Set((p.quality.absent||[]).map(([row,col])=>row+"."+col));
  const visible=p.proposal.columns.slice(0,24);
  return (exact?"":whitespaceNote(p.sample))+table(["Record",...visible.map(c=>reviewText(c.name))],
    p.sample.map((row,i)=>[i+1,...row.slice(0,visible.length).map((cell,j)=>{
      if(absent.has((i+1)+"."+(j+1)))return "⟨absent⟩";
      if(cell===null)return "⟨null⟩";
      if(cell==="")return exact?"⟨missing⟩":"⟨empty⟩";
      return reviewText(cell);
    })]))+
    (visible.length<p.proposal.columns.length?"<p>Showing the first 24 columns. Review other examples by column below.</p>":"")+
    (p.quality.clipped?"<p class=\"notice\">Some field previews are shortened. Full values are checked during validation.</p>":"");
}

const reasonOptions=[
  ["","Unspecified"],["structural","Structural absence"],["not_applicable","Not applicable"],
  ["failed_measurement","Failed measurement"],["left_censored","Left censored"],["right_censored","Right censored"]
];

function explainTokens(field,prefix){
  const tokens=[...new Set([...(field.blank?[""]:[]),...tokenList(field.tokens)])].slice(0,64);
  const box=$("#"+prefix+"reasons");
  box.innerHTML=tokens.map((t,i)=>select(prefix+"reason"+i,"Reason for "+(t?JSON.stringify(t):"empty text"),reasonOptions)).join("")+
    (tokens.length?"<p>Censored measures require a suitable model. Counts remain available.</p>":"");
  tokens.forEach((t,i)=>{
    const entry=$("#"+prefix+"reason"+i);
    entry.value=field.reasons.get(t)||"";
    entry.onchange=()=>{
      field.reasons.set(t,entry.value);
      $("#acceptSchema").checked=false;
    };
  });
}

function schemaReview(d,draft,peek,parent,restore){
  const {format,columns}=peek.proposal;
  const exact=format==="csv@1.0.0",json=["json","jsonl"].includes(format);
  const old=parent?.table.schema;
  const reuse=old&&old.format===format&&old.columns.length===columns.length&&columns.every((c,i)=>c.name===old.columns[i].name);
  const schema=structuredClone(restore||(reuse?old:peek.proposal));
  // A line-per-entry control cannot round-trip a line break inside a
  // token or an empty category. Keep the reviewed column as a whole.
  const preserved=c=>c.levels?.some(s=>s===""||/[\r\n]/.test(s))||
    c.nulls?.some(s=>/[\r\n]/.test(s))||/[\r\n]/.test(c.reference||"");
  const fields=schema.columns.map(c=>({...c,reasons:new Map(Object.entries(c.nullReasons||{})),blank:c.nulls?.includes("")||false,
    tokens:(c.nulls||[]).filter(Boolean).join("\n"),options:(c.levels||[]).join("\n")}));
  show(heading("Unvalidated draft · "+format,d.title)+
    panel('<h2>Review the first '+peek.sample.length+' records</h2>'+columnsReview(peek,exact)+
      '<p>Original · '+humanBytes(draft.raw.bytes)+' · '+fields.length+' columns. Angle brackets identify absent, null or empty cells.</p>'+
      fileReceipt(draft)+sourcePages(peek.quality)+details("Source SHA-256 and parser observations",{sha256:draft.raw.sha256,...peek.quality}))+
    panel('<h2>Column decisions</h2><p>'+(reuse?"Matching columns start with the previous version’s interpretation.":"Suggested types use this sample only.")+
      ' Confirm each numeric unit, including 1 for dimensionless quantities. Use an identifier to preserve codes with leading zeros.</p>'+
      '<div id="columnChoices"></div>')+
    panel('<h2>Validate every record</h2>'+
      (json?check("absent","Treat absent keys as missing. Keep absent, null and empty counts distinct.",schema.missingKeys):"")+
      (exact?"<p>Values use millionths. Empty fields are always missing.</p>":
        check("allowFloat","I have reviewed any conversion to binary64 and accept its rounding.",schema.floatReview))+
      '<details><summary>Advanced schema</summary><p>Use this only to replace the form choices with a complete schema. The server validates it against all observations.</p>'+
      button("asJson","Copy form to editor")+editor("advancedSchema","Schema JSON",schema)+check("useJson","Use this JSON instead of the form")+'</details>'+
      check("acceptSchema","I checked column types, precision, missing values, units and category order.")+
      '<div class="actions">'+button("fullCheck","Validate all rows",true)+button("cancelDraft","Leave draft")+'</div>'));
  const page=offset=>{
    const box=$("#columnChoices");
    const n=8;
    box.innerHTML=fields.slice(offset,offset+n).map((f,j)=>{
      const i=offset+j, prefix="col"+i+"-";
      if(preserved(f))return '<fieldset><legend>'+esc(i+1+" · "+reviewText(f.name))+'</legend>'+
        physicalColumn(peek.quality,i)+'<p>This column has a multiline entry or an empty category. Its settings are preserved exactly. Use Advanced schema to edit them.</p>'+
        details("Preserved column",schema.columns[i])+'</fieldset>';
      const examples=peek.sample.slice(0,3).map(row=>JSON.stringify(row[i])).join(" · ");
      const tokens=peek.quality.possibleTokens?.[i]||[];
      return '<fieldset><legend>'+esc(i+1+" · "+reviewText(f.name))+'</legend>'+physicalColumn(peek.quality,i)+'<p class="examplesText">'+esc(examples)+'</p>'+
        (tokens.length?'<p>Review possible missing tokens · <code>'+esc(tokens.map(k=>JSON.stringify(k)).join(", "))+'</code></p>':"")+
        '<div class="fields">'+(exact?'<p>Exact decimal · '+esc(f.id)+'</p>':
        field(prefix+"id","Stable ID",f.id)+select(prefix+"type","Type",types))+
        '<div id="'+prefix+'numeric">'+field(prefix+"unit","Unit",f.unit||"")+'</div>'+
        (exact?"":'<div id="'+prefix+'decimal">'+field(prefix+"scale","Fractional places",f.scale||0,"number")+'</div>')+
        '</div><div id="'+prefix+'category">'+label("Levels in order, one per line",'<textarea id="'+prefix+'options">'+esc(f.options)+'</textarea>')+
        field(prefix+"reference","Reference level",f.reference||"")+'</div>'+
        (exact?"":check(prefix+"blank","Empty text is missing",f.blank))+
        '<details '+(tokens.some(Boolean)||f.tokens?"open":"")+'><summary>Additional missing tokens</summary>'+
          label(exact?"One token":"One literal token per line",'<textarea id="'+prefix+'tokens" spellcheck="false">'+esc(f.tokens)+'</textarea>')+'</details>'+(exact?"":'<div id="'+prefix+'reasons"></div>')+'</fieldset>';
    }).join("")+pager("columns",offset,offset+n<fields.length);
    fields.slice(offset,offset+n).forEach((f,j)=>{
      if(preserved(f))return;
      const p="#col"+(offset+j)+"-";
      const render=()=>{
        $(p+"numeric").hidden=!["int64","decimal","float64"].includes(f.type);
        if(!exact)$(p+"decimal").hidden=f.type!=="decimal";
        $(p+"category").hidden=!["category","ordered"].includes(f.type);
      };
      if(!exact){
        $(p+"type").value=f.type;
        explainTokens(f,p.slice(1));
      }
      for(const key of ["id","type","unit","scale","options","reference","blank","tokens"]){
        const el=$(p+key);
        if(!el)continue;
        el.oninput=()=>{
          f[key]=el.type==="checkbox"?el.checked:el.value;
          if(!exact&&(key==="blank"||key==="tokens"))explainTokens(f,p.slice(1));
          $("#acceptSchema").checked=false;
          render();
        };
      }
      render();
    });
    turnPage("columns",offset,n,k=>{page(k);box.querySelector("input,select")?.focus()});
  };
  page(0);
  const proposal=()=>{
    const spec={format,columns:fields.map((f,i)=>{
      if(preserved(f))return schema.columns[i];
      const c={id:f.id,name:f.name,type:f.type};
      if(["int64","decimal","float64"].includes(f.type)){
        c.unit=(f.unit||"").trim();
        if(!c.unit)throw new Error("Supply the unit for column "+(i+1)+" ("+c.name+").");
      }
      if(!exact){
        if(f.type==="decimal")c.scale=Number(f.scale??0);
        if(f.type==="date")c.format="YYYY-MM-DD";
        if(f.type==="timestamp")c.format="RFC3339";
        if(["category","ordered"].includes(f.type)){c.levels=tokenList(f.options);c.reference=f.reference||""}
      }
      const tokens=tokenList(f.tokens);
      if(!exact&&f.blank)tokens.unshift("");
      if(tokens.length)c.nulls=tokens;
      if(!exact){
        const reasons=tokens.filter(t=>f.reasons.get(t)).map(t=>[t,f.reasons.get(t)]);
        if(reasons.length)c.nullReasons=Object.fromEntries(reasons);
      }
      return c;
    })};
    if($("#absent")?.checked)spec.missingKeys=true;
    if($("#allowFloat")?.checked)spec.floatReview=true;
    return spec;
  };
  bind("#asJson",()=>{$("#advancedSchema").value=JSON.stringify(proposal(),null,2);$("#useJson").checked=false});
  for(const key of ["#absent","#allowFloat","#advancedSchema","#useJson"]){
    if($(key))$(key).oninput=()=>{$("#acceptSchema").checked=false};
  }
  bind("#cancelDraft",()=>versions(d));
  bind("#fullCheck",async()=>{
    if(!$("#acceptSchema").checked)throw new Error("Confirm the schema review before validation.");
    const spec=$("#useJson").checked?JSON.parse($("#advancedSchema").value):proposal();
    if(spec.format!==format)throw new Error("Inspect this reader separately before changing formats.");
    const {data:u,tag}=await checkSource(draft.id,spec);
    if($("#fullCheck"))freezeReview(d,u,spec,tag,peek,parent);
  });
}

function freezeReview(d,draft,spec,tag,peek,parent){
  const t=draft.table, quality=t.quality;
  const countLabels={binaryRounding:"rounded to binary64",largeInteger:"integer beyond 2⁵³",offsetToUTC:"converted to UTC",
    absent:"absent",blank:"blank",sentinel:"missing token",null:"null"};
  const warnings=[];
  const rows=t.schema.columns.map((c,i)=>{
    const m=quality.missing?.[i]??{};
    const notes=typeof m==="number"?m+" missing":Object.entries(m).map(([key,count])=>count+" "+(countLabels[key]||key)).join(", ");
    if(m.binaryRounding)warnings.push(c.name+" · "+m.binaryRounding+" rounded while reading binary64. "+quality.binary64Distinct?.[c.id]+" distinct values remain. Choose decimal to preserve exact decimal input.");
    if(m.largeInteger)warnings.push(c.name+" · "+m.largeInteger+" integers outside the consecutive binary64 range. Check rounding before numerical analysis.");
    if(m.offsetToUTC)warnings.push(c.name+" · "+quality.timeBasis+" Open the saved records to inspect source offsets.");
    if(Object.values(c.nullReasons||{}).some(k=>k.endsWith("_censored")))warnings.push(c.name+" · Censoring blocks ordinary numerical analysis of this field. Review the profile or frequencies.");
    const labels=Object.values(c.nullReasons||{}).map(k=>reasonOptions.find(([id])=>id===k)?.[1]).filter(Boolean);
    return [c.id,c.name,c.type==="decimal"&&spec.format!=="csv@1.0.0"?"decimal ("+(c.scale||0)+")":c.type,c.unit||"—",[notes,...new Set(labels)].filter(Boolean).join(" · ")||"—"];
  });
  show(heading("Validated draft",d.title)+
    panel('<h2>'+t.rows.toLocaleString("en")+' observations</h2>'+
      (t.sample.length?sample(t):"<p>The first record exceeds the display limit. Review the source before freezing.</p>")+
      sourcePages(quality)+table(["ID","Name","Type","Unit","Quality counts"],rows)+
      warnings.map(w=>'<p class="notice">'+esc(w)+'</p>').join("")+
      fileReceipt(draft)+details("All checks and hashes",{source:draft.raw.sha256,typed:t.typed,schema:t.schema,quality}))+
    panel('<h2>Save this interpretation?</h2><p>Changes to the file or its interpretation require a linked version and another validation.</p>'+
      field("note","Version note",parent?"Reviewed replacement":"First reviewed version")+
      '<div class="actions">'+button("freeze","Freeze version",true)+button("editColumns","Edit interpretation")+'</div>'));
  bind("#editColumns",()=>peek?schemaReview(d,draft,peek,parent,spec):inspectDraft(d,draft,spec.format,parent,spec));
  bind("#freeze",async()=>{
    const note=inputText("note");
    if(!note)throw new Error("Name the version before freezing.");
    const v=await post("/datasets/"+d.id+"/versions",{draft:draft.id,note,parent:parent?.id||""},tag);
    await prepare(d,v);
  });
}

async function checkSource(id,schema,resume=null){
  const path="/drafts/"+id;
  const focused=document.activeElement, original=Array.from(main.children);
  const notice=document.createElement("section");
  notice.className="panel verification";
  notice.setAttribute("aria-label","Full validation");
  notice.innerHTML='<span class="kicker">Checking the complete source</span>'+
    '<h2 tabindex="-1" aria-live="polite">Submitting validation…</h2>'+
    '<p>You can reopen this import from the library. A version can be saved after all records pass.</p>'+button("cancelValidation","Cancel validation");
  const title=notice.querySelector("h2"),stop=notice.querySelector("button");
  stop.disabled=true;
  const prior=original.filter(el=>!el.inert);
  prior.forEach(el=>el.inert=true);
  main.prepend(notice);
  title.focus();
  const ensureView=()=>{
    if(!notice.isConnected)throw Object.assign(new Error("Review changed."),{abandoned:true});
  };
  try{
    const {data}=resume||await api(path+"/schema","PUT",schema);
    const review=data.validation?.id;
    if(!review)throw new Error("A validation job is required. Check the service version.");
    let state=data.validation.state;
    stop.disabled=false;
    stop.onclick=async()=>{
      stop.disabled=true;
      try{await post(path+"/validation/cancel",{validation:review})}
      catch(err){if(notice.isConnected){stop.disabled=false;notify(err.message)}}
    };
    const start=performance.now();
    let delay=40;
    for(;;){
      ensureView();
      if(performance.now()-start>3600000)throw new Error("Review the current draft status before retrying.");
      const label=state==="queued"?"Waiting for a free worker…":state==="cancelling"?"Stopping validation…":"Validating every record…";
      if(state==="cancelling")stop.disabled=true;
      if(title.textContent!==label)title.textContent=label;
      await new Promise(done=>setTimeout(done,delay));
      ensureView();
      delay=Math.min(500,delay*1.5);
      const checked=await api(path);
      ensureView();
      const validation=checked.data.validation;
      if(!validation||validation.id!==review)throw new Error("This review was replaced. Review the latest interpretation.");
      state=validation.state;
      if(state==="succeeded"&&checked.data.table)return checked;
      if(state==="cancelled")throw new Error("Validation cancelled. No version was created.");
      if(state==="failed"){
        const f=validation.error;
        if(!f)throw new Error("Validation stopped. Review the source and try again.");
        throw Object.assign(new Error(f.code+" · "+f.message+(f.records?" Records "+f.records.join(", "):"")+(f.column?" · "+f.column:"")),{fault:f});
      }
      if(!["queued","running","cancelling"].includes(state))throw new Error("Unknown validation status. Check the service version.");
    }
  }finally{
    notice.remove();
    prior.forEach(el=>el.inert=false);
    if(focused?.isConnected)focused.focus({preventScroll:true});
  }
}
