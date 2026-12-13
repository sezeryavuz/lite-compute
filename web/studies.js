// SPDX-License-Identifier: Apache-2.0
"use strict";

const assaySchema={format:"csv",columns:[column("sample","sample","id"),column("arm","arm","text"),
  {...column("level","level","decimal","mixed"),nulls:["","NA"]},column("unit","unit","text"),column("role","role","text")]};
const assaySteps=[
  {op:"recode",column:"arm",mapping:{"B ":"B"},levels:["A","B"],reference:"A"},
  {op:"convert",column:"level",to:"mg/L",scale:3,unitColumn:"unit"}
];
const independentDesign={kind:"independent",unitKey:"sample",allocation:"specimen",independent:true};
const assayRecipe={method:"welch@1.0.0",response:"level",group:"arm",contrast:["B","A"],design:independentDesign,
  missing:"stop",where:[{column:"role",op:"eq",value:"specimen"}],alternative:"two-sided",confidence:"0.95",floatReview:true};
const factorSchema={format:"csv",columns:[column("sample","sample","id"),column("x","x","int64","1"),
  column("z","z","int64","1"),column("y","y","int64","mV")]};
const factorRecipe={method:"linear@1.0.1",response:"y",predictors:["x","z"],design:independentDesign,missing:"stop",floatReview:true};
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
  const bytes=assay?new Uint8Array(await (await fetch("/examples/assay.csv")).arrayBuffer()):factorial();
  const schema=assay?assaySchema:factorSchema;
  show(heading("Synthetic · CC0",kind)+
    '<div class="split">'+panel('<h2>Study design</h2><p>'+(assay?
      "Ten entries include nine independent specimens and one control. Preserve the three-digit IDs. Review both missing-value tokens before comparing arms.":
      "120,000 coded observations repeat all eight combinations of two settings and an error term. The simulated independent-error assumption is for testing only.")+
    '</p><pre>'+esc(decoder.decode(bytes.slice(0,200)))+'</pre>')+
    panel('<h2>Review before import</h2><p>Local processing, retention and sharing with the lab are permitted for this demonstration.</p>'+
    details("Rights and citation",sampleRights)+details("Column types and units",schema)+button("review","Confirm rights and validate",true))+'</div>');
  bind("#review",()=>ingest(kind,bytes,schema,sampleRights));
}

function transformView(d,v,steps,after){
  show(heading("Derived version","Prepare observations")+
    '<div class="split"><div>'+panel('<h2>Before · '+v.table.rows+' rows</h2>'+sample(v.table))+'</div>'+
    panel('<h2>Review steps</h2><p>Changes create a new version. The original remains available.</p>'+
      editor("steps","Ordered transformations",steps)+field("right","Right version ID for a join")+
      button("reviewSteps","Preview changes",true))+'</div><div id="changes"></div>');
  bind("#reviewSteps",async()=>{
    const path="/versions/"+v.id+"/transforms";
    const req={steps:JSON.parse($("#steps").value),right:$("#right").value,note:"Reviewed preparation"};
    const {data,tag}=await api(path+"/preview","POST",req);
    const t=data.table;
    $("#changes").innerHTML=panel('<h2>After · '+t.rows+' rows</h2>'+
      table(["Step","Before","After","Changed records (first 64)"],t.quality.history.map(h=>[h.op,h.before,h.after,h.changed.join(", ")]))+
      sample(t)+details("Lineage and quality",t.quality)+button("derive","Freeze prepared version",true));
    $("#derive").focus();
    bind("#derive",async()=>prepare(d,await post(path,req,tag),after));
  });
  for(const key of ["#right","#steps"])$(key).oninput=()=>$("#changes").replaceChildren();
}
function initialRecipe(d,v) {
  const cols=v.table.schema.columns;
  if(v.table.schema.format==="csv@1.0.0")
    return {method:"summary@1.0.0",y:cols[0].id,missing:"stop"};
  return {method:"profile@1.0.0",columns:cols.map(c=>c.id),design:{kind:"unknown"},missing:"stop"};
}
function template(m,v) {
  const cols=v.table.schema.columns;
  const numeric=cols.filter(isMeasure).map(c=>c.id);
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
  if(needsFloat(m))r.floatReview=false;
  return r;
}
async function methodPicker(d,v,recipe,invalidate){
  const el=$("#picker");
  const {items}=await get("/methods?limit=200&version="+v.id);
  if(!el.isConnected)return;
  const exact=v.table.schema.format==="csv@1.0.0";
  const matching=items.filter(m=>(m.category==="C0")===exact);
  el.innerHTML=field("methodSearch","Find a method","","search")+
    label("Method",'<select id="method"></select>')+'<div id="assumptions" aria-live="polite"></div>'+
    (exact?"":button("transform","Prepare table"))+'<div id="choices"></div>';
  if(!exact)bind("#transform",()=>transformView(d,v,[]));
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
    if(!drafts.has(id)){
      const r=template(m,v);
      const old=drafts.get(current);
      if(old?.where)r.where=structuredClone(old.where);
      if(old?.design){
        r.design={...r.design,...structuredClone(old.design)};
        if(m.design!=="descriptive")r.design.independent=false;
      }
      drafts.set(id,r);
    }
    current=id;
    analysisChoices(m,v,drafts.get(id),invalidate);
  }
  function filter(id){
    const query=$("#methodSearch").value.trim().toLowerCase();
    const found=matching.filter(m=>(m.name+" "+m.category+" "+m.id+" "+m.design+" "+m.assumptions).toLowerCase().includes(query));
    selectMethod.replaceChildren(...found.map(m=>new Option(m.name+(m.blocked?" · unavailable":""),m.id)));
    if(found.some(m=>m.id===id))selectMethod.value=id;
    update(selectMethod.value);
  }
  selectMethod.onchange=()=>update(selectMethod.value);
  $("#methodSearch").oninput=()=>filter(selectMethod.value||current);
  filter(recipe.method);
}
function estimateView(e){
  if(e.coefficients){
    const points=e.coefficients;
    const bound=Math.max(...points.flatMap(p=>(p.interval||[p.estimate]).map(Math.abs)))||1;
    const px=x=>255+185*x/bound;
    const h=points.length*52+44;
    const chart='<svg viewBox="0 0 470 '+h+'" role="img" aria-label="Coefficient estimates and marginal intervals">'+
      '<path d="M255 8V'+(h-30)+'" stroke="currentColor" stroke-dasharray="4 4"/>'+
      points.map((p,i)=>{
        const y=26+52*i;
        const ci=p.interval?'<path d="M'+px(p.interval[0])+' '+y+'H'+px(p.interval[1])+'" stroke="var(--accent)" stroke-width="4"/>':"";
        return '<text x="2" y="'+(y+4)+'" fill="currentColor">'+esc(p.term.slice(0,8))+'</text>'+ci+
         '<circle cx="'+px(p.estimate)+'" cy="'+y+'" r="5" fill="var(--teal)"/>';
      }).join("")+'<text x="255" y="'+(h-7)+'" text-anchor="middle" fill="currentColor">0</text></svg>';
    return '<h2>Coefficients</h2><figure>'+chart+'<figcaption>'+esc(e.intervalType)+'. Axis zero is dashed. Short intervals may fall inside the markers.</figcaption></figure>'+
      table(["Term","Estimate","Unit","SE","95% interval"],points.map(p=>[p.term,fmt(p.estimate),p.unit,fmt(p.se),p.interval?.map(fmt).join(" to ")||p.reason]))+
      '<p>R² '+fmt(e.r2)+' · RMSE '+fmt(e.rmse)+' '+esc(e.unit)+' · residual df '+e.residualDf+'</p>';
  }
  if(e.interval&&e.groups&&e.direction){
    const [a,b]=e.interval;
    const lo=Math.min(a,0),hi=Math.max(b,0),x=v=>36+(v-lo)/(hi-lo||1)*395;
    return '<h2>'+esc(e.direction)+'</h2><div class="big">'+fmt(e.estimate)+' '+esc(e.unit)+'</div>'+
    '<figure><svg viewBox="0 0 470 94" role="img" aria-label="Difference and 95 percent interval">'+
    '<path d="M'+x(0)+' 6V62" stroke="currentColor" stroke-dasharray="4 3"/>'+
    '<path d="M'+x(a)+' 24v24m0 -12H'+x(b)+'m0 -12v24" stroke="var(--accent)" stroke-width="3"/>'+
    '<circle cx="'+x(e.estimate)+'" cy="36" r="7" fill="var(--teal)"/>'+
    [a,b].map(v=>'<text x="'+x(v)+'" y="80" text-anchor="middle" fill="currentColor">'+v.toFixed(2)+'</text>').join("")+
    '</svg><figcaption>95% interval in '+esc(e.unit)+'. The dashed line marks zero.</figcaption></figure>'+
    table(["Group","n","Mean","Variance"],Object.entries(e.groups).map(([g,t])=>[g,t.n,fmt(t.mean),fmt(t.variance)]))+
    '<p>SE '+fmt(e.se)+' · df '+fmt(e.df)+' · two-sided p '+fmt(e.p)+'</p>';
  }
  if(e.groups)return '<h2>Descriptive statistics</h2>'+table(["Group","n","Mean","SD","Median"],Object.entries(e.groups).map(([g,t])=>[g,t.n,fmt(t.mean),fmt(t.sd),fmt(t.median)]));
  return '<h2>Estimates</h2><pre>'+pretty(e)+'</pre>';
}
