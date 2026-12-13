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

function transformView(d,v,steps){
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
    bind("#derive",async()=>prepare(d,await post(path,req,tag)));
  });
  for(const key of ["#right","#steps"])$(key).oninput=()=>$("#changes").replaceChildren();
}
function initialRecipe(d,v) {
  const cols=v.table.schema.columns;
  if(v.table.schema.format==="csv@1.0.0")
    return cols.length===2&&cols[0].name==="time"&&cols[1].name==="distance"?motionRecipe:
      {method:"summary@1.0.0",y:cols[0].id,missing:"stop"};
  if(d.title==="Assay"&&cols[2]?.unit==="mg/L")return assayRecipe;
  if(d.title==="Factorial"&&cols[3]?.unit==="mV")return factorRecipe;
  return {method:"profile@1.0.0",columns:cols.map(c=>c.id),design:{kind:"unknown"},missing:"stop"};
}
function template(m,v) {
  const cols=v.table.schema.columns;
  const numeric=cols.filter(c=>["int64","decimal","float64"].includes(c.type)).map(c=>c.id);
  const labels=cols.filter(c=>["text","category","ordered"].includes(c.type));
  const key=cols.find(c=>c.type==="id")?.id||"";
  const group=labels[0]?.id||"";
  const defaults={response:numeric.at(-1)||cols[0].id,group,columns:numeric.length?numeric:cols.map(c=>c.id),
    contrast:labels[0]?.levels?.slice(0,2)||["",""],predictors:numeric.slice(0,-1),x:numeric[0]||"",y:numeric.at(-1)||"",
    commonVariance:false,event:"",null:"0",nullUnit:"1",fixedMargins:false,symmetry:false,precision:6,
    distribution:"norm",operation:"cdf",parameters:{location:0,scale:1},hypotheses:[],family:"",dependence:"",
    design:{kind:m.design,allocation:"",unitKey:key,independent:false}};
  if(m.design==="paired")defaults.design.visit=group;
  const r={method:m.id,missing:"stop"};
  for(const k of m.required)r[k]=defaults[k];
  if(m.precision==="binary64")r.floatReview=false;
  return r;
}
async function methodPicker(d,v,recipe){
  const el=$("#picker");
  const {items}=await get("/methods?version="+v.id);
  if(!el.isConnected)return;
  const exact=v.table.schema.format==="csv@1.0.0";
  const matching=items.filter(m=>(m.category==="C0")===exact);
  el.innerHTML=field("methodSearch","Find a method","","search")+
    label("Method",'<select id="method"></select>')+'<div id="assumptions"></div>'+
    (exact?"":button("transform","Prepare table"));
  if(!exact)bind("#transform",()=>transformView(d,v,[{op:"sort",keys:[v.table.schema.columns[0].id]}]));
  const selectMethod=$("#method");
  function update(id){
    const m=matching.find(x=>x.id===id);
    $("#execute").replaceChildren();
    $("#preview").disabled=!m?.available;
    $("#assumptions").innerHTML=m?'<p><b>'+esc(m.design)+'</b> · '+esc(m.cost)+' · '+esc(m.precision)+'</p><p>'+esc(m.assumptions)+'</p>'+
      '<p>Required fields · '+esc(m.required.join(", "))+'</p>'+(m.blocked?'<p class="notice">'+esc(m.blocked)+'</p>':""):"No matching methods.";
    if(m){
      $("#recipe").value=JSON.stringify(m.id===recipe.method?recipe:template(m,v),null,2);
      $("#missing").value=m.id===recipe.method?recipe.missing||"stop":"stop";
      $("#advanced").open=m.id!==recipe.method||!exact;
    }
  }
  function filter(id){
    const query=$("#methodSearch").value.toLowerCase();
    const found=matching.filter(m=>(m.name+" "+m.category+" "+m.id).toLowerCase().includes(query));
    selectMethod.replaceChildren(...found.map(m=>new Option(m.name+(m.blocked?" · unavailable":""),m.id)));
    if(found.some(m=>m.id===id))selectMethod.value=id;
    update(selectMethod.value);
  }
  selectMethod.onchange=()=>update(selectMethod.value);
  $("#methodSearch").oninput=()=>filter(selectMethod.value);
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
