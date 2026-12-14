// SPDX-License-Identifier: Apache-2.0
"use strict";

const assaySchema={format:"csv",columns:[column("sample","sample","id"),column("arm","arm","text"),
  {...column("level","level","decimal","mixed"),nulls:["","NA"]},column("unit","unit","text"),column("role","role","text")]};
const assaySteps=[
  {op:"recode",column:"arm",mapping:{"B ":"B"},levels:["A","B"],reference:"A"},
  {op:"convert",column:"level",to:"mg/L",scale:3,unitColumn:"unit"}
];
const independentDesign={kind:"independent",unitKey:"sample",allocation:"specimen",independent:true};
const assayRecipe={method:"welch@1.0.2",response:"level",group:"arm",contrast:["B","A"],design:independentDesign,
  missing:"stop",where:[{column:"role",op:"eq",value:"specimen"}],alternative:"two-sided",confidence:"0.95",floatReview:true};
const factorSchema={format:"csv",columns:[column("sample","sample","id"),column("x","x","int64","1"),
  column("z","z","int64","1"),column("y","y","int64","mV")]};
const factorRecipe={method:"linear@1.0.4",response:"y",predictors:["x","z"],design:independentDesign,missing:"stop",floatReview:true};
function factorial(){
  const lines=["sample,x,z,y\n"];
  for(let i=0;i<120000;i++){
    const x=(i&4)?1:-1,z=(i&2)?1:-1,e=(i&1)?1:-1;
    lines.push([i+1,x,z,10+2*x-3*z+e].join(",")+"\n");
  }
  return encoder.encode(lines.join(""));
}
async function workedExample(kind){
  const assay=kind==="Assay";
  const screen=main.firstElementChild;
  const name=assay?"assay":"factorial";
  const bytes=await verifiedSample(name);
  if(screen!==main.firstElementChild)return;
  const schema=assay?assaySchema:factorSchema;
  show(heading("Synthetic · CC0",kind)+
    '<div class="split">'+panel('<h2>Study design</h2><p>'+(assay?
      "Ten entries include nine independent specimens and one control. Preserve the three-digit IDs. Review both missing-value tokens before comparing arms.":
      "120,000 coded observations repeat all eight combinations of two settings and an error term. The simulated independent-error assumption is for testing only.")+
    '</p><pre>'+esc(decoder.decode(bytes.slice(0,200)))+'</pre>'+sampleDownload(name))+
    panel('<h2>Review before import</h2><p>Local processing, retention and sharing with the lab are permitted for this demonstration.</p>'+
    details("Rights and citation",sampleRights)+details("Column types and units",schema)+button("review","Confirm rights and validate",true))+'</div>');
  enableSampleDownload(name,bytes);
  bind("#review",()=>ingest(kind,bytes,schema,sampleRights));
}

function initialRecipe(d,v) {
  const cols=v.table.schema.columns;
  if(v.table.schema.format==="csv@1.0.0"){
    const first=cols.find(c=>c.unit!=="K");
    if(!first&&cols.length>1)return {method:"ols1@1.0.0",x:cols[0].id,y:cols[1].id,missing:"stop"};
    return {method:"summary@1.0.0",y:first?.id||cols[0].id,missing:"stop"};
  }
  return {method:"profile@1.0.1",columns:cols.map(c=>c.id),design:{kind:"unknown"},missing:"stop"};
}
function template(m,v) {
  const cols=v.table.schema.columns;
  if(m.id==="summary@1.0.0")return initialRecipe(null,v);
  const ordinal=["mann_whitney","kruskal","spearman"].includes(m.id.split("@")[0]);
  const numeric=cols.filter(c=>isMeasure(c)||ordinal&&c.type==="ordered").map(c=>c.id);
  const labels=cols.filter(c=>["text","category","ordered","bool"].includes(c.type));
  const key=cols.find(c=>c.type==="id")?.id||"";
  const group=labels[0]?.id||"";
  const k=m.id.split("@")[0];
  const response=["wilson","fisher","chi_square","frequency"].includes(k)?
    (labels.at(-1)?.id||numeric.at(-1)||cols.at(-1).id):(numeric.at(-1)||"");
  const columns=k==="profile"?cols.map(c=>c.id):["holm","bh"].includes(k)?numeric.slice(-1):numeric.slice(0,16);
  const defaults={response,group:group===response?"":group,columns,
    contrast:["",""],predictors:[],x:numeric[0]||"",y:numeric.at(-1)||"",
    commonVariance:false,event:"",null:"0",nullUnit:cols.find(c=>c.id===response)?.unit||"",
    fixedMargins:false,symmetry:false,precision:6,distribution:"norm",operation:"cdf",
    parameters:{location:0,scale:1},hypotheses:[],family:"",dependence:"",
    design:{kind:m.design,allocation:"",unitKey:key,independent:false}};
  if(m.design==="paired")defaults.design.visit=defaults.group;
  const r={method:m.id,missing:"stop"};
  for(const name of m.required)r[name]=defaults[name];
  if(k==="holm"||k==="bh"){r.columns=[];r.inputKind=""}
  if(needsFloat(m))r.floatReview=false;
  return r;
}
const variancePairs = new Map([
  ["linear@1.0.4","hc3@1.0.4"],["hc3@1.0.4","linear@1.0.4"],
  ["student@1.0.2","welch@1.0.2"],["welch@1.0.2","student@1.0.2"],
  ["anova@1.0.3","welch_anova@1.0.3"],["welch_anova@1.0.3","anova@1.0.3"]
]);
function varianceDraft(previous,method){
  if(variancePairs.get(previous?.method)!==method.id)return null;
  // Copy the form, never unconfirmed edits in the manual JSON field.
  const draft=structuredClone(previous);
  draft.method=method.id;
  draft.floatReview=false;
  if(draft.design)draft.design.independent=false;
  if(method.required.includes("commonVariance"))draft.commonVariance=false;
  else delete draft.commonVariance;
  return draft;
}
async function methodPicker(d,v,recipe,invalidate){
  const el=$("#picker");
  const {items}=await get("/methods?limit=200&version="+v.id);
  if(!el.isConnected)return;
  const exact=v.table.schema.format==="csv@1.0.0";
  const matching=items.filter(m=>(m.category==="C0")===exact);
  el.innerHTML=field("methodSearch","Find a method","","search")+
    label("Method",'<select id="method"></select>')+'<div id="assumptions" aria-live="polite"></div>'+
    (exact||!hasColumnar()?"":button("transform","Prepare table"))+'<div id="choices"></div>';
  if(!exact&&hasColumnar())bind("#transform",()=>transformView(d,v,[]));
  const selectMethod=$("#method");
  const drafts=new Map([[recipe.method,structuredClone(recipe)]]);
  let current=recipe.method;
  function update(id){
    const m=matching.find(x=>x.id===id);
    invalidate();
    $("#preview").disabled=!m?.available;
    $("#assumptions").innerHTML=m?describeWork(m):"<p>No matching methods. Clear the search to see all methods for this table.</p>";
    $("#choices").replaceChildren();
    for(const box of [$("#missing").parentElement,$("#advanced"),$("#preview")])box.hidden=!m?.available;
    $("#manual").hidden=true;
    if(!m?.available)return;
    if(!drafts.has(id)&&!$("#choices").hidden){
      const draft=varianceDraft(drafts.get(current),m);
      if(draft){
        drafts.set(id,draft);
        $("#assumptions").insertAdjacentHTML("beforeend",'<p class="notice">Review the same measurements and filters with a different variance assumption. Confirm the sampling design and conversion again. Mark the comparison exploratory if you chose it after seeing the data.</p>');
      }
    }
    if(!drafts.has(id)){
      const r=template(m,v);
      const old=drafts.get(current);
      if(old?.where&&!["holm","bh"].includes(m.id.split("@")[0]))r.where=structuredClone(old.where);
      if(old?.design){
        r.design={...r.design,...structuredClone(old.design)};
        if(m.design!=="descriptive")r.design.independent=false;
        if(m.design==="paired")r.design.visit=r.group;
        else if(r.design.visit&&r.design.kind!=="paired")delete r.design.visit;
      }
      drafts.set(id,r);
    }
    current=id;
    const other=matching.find(x=>x.id===variancePairs.get(id)&&x.available);
    const alternate=other&&{
      label:(drafts.has(other.id)?"Return to ":"Review ")+other.name,
      show:()=>{
        $("#methodSearch").value="";
        filter(other.id);
        selectMethod.focus();
      }
    };
    analysisChoices(m,v,drafts.get(id),invalidate,alternate);
  }
  function filter(id){
    const query=$("#methodSearch").value.trim().toLowerCase();
    const found=matching.filter(m=>[m.name,m.id,m.category,m.design,m.assumptions,m.question,m.units,m.eligibility].join(" ").toLowerCase().includes(query));
    selectMethod.replaceChildren(...found.map(m=>new Option(m.name+(m.blocked?" · unavailable":""),m.id)));
    if(found.some(m=>m.id===id))selectMethod.value=id;
    update(selectMethod.value);
  }
  selectMethod.onchange=()=>update(selectMethod.value);
  $("#methodSearch").oninput=()=>filter(selectMethod.value||current);
  filter(recipe.method);
}
