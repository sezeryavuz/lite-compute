// SPDX-License-Identifier: Apache-2.0
"use strict";

// Keep the recipe as the single source of truth. A control changes only the
// field it names. Browsing an existing result must not rewrite its choices.
const fieldset=(name,body)=>"<fieldset><legend>"+esc(name)+"</legend>"+body+"</fieldset>";
const flow=html=>'<div class="fields">'+html+'</div>';
const typeLabel=c=>[reviewText(c.name),c.unit,c.type].filter(Boolean).join(" · ");
const isMeasure=c=>["decimal","int64","float64"].includes(c.type)&&c.unit!=="mixed";
const isFactor=c=>["ordered","category"].includes(c.type);
const numbered=cols=>cols.map(c=>[c.id,typeLabel(c)]);
const labelsOf=values=>values.map(v=>[v,reviewText(v)]);
const explicitChoice=["","Choose…"];
const splitLines=value=>value===""?[]:value.replace(/\r\n/g,"\n").replace(/\n$/,"").split("\n");
function controls(container,changed,refresh){
  const bindings=new Map();
  function register(id,action,redraw){
    if(bindings.has(id))throw new Error("Ambiguous control.");
    bindings.set(id,{action,redraw});
    return id;
  }
  function input(id,name,value,action,type="text"){
    // A single-line input strips line breaks. Keep the stored string
    // intact until the user deliberately replaces it.
    if(typeof value==="string"&&/[\r\n]/.test(value)){
      return label(name+" · exact text",'<input type="text" readonly id="'+id+'" value="'+esc(reviewText(value))+'">')+
        button(register(id+"Clear",()=>{action("");return id},true),"Clear "+name.toLowerCase());
    }
    return field(register(id,action,false),name,value??"",type);
  }
  function lines(id,name,value,action){
    return label(name,'<textarea autocomplete="off" spellcheck="false" id="'+register(id,action,false)+'">'+esc(value)+'</textarea>');
  }
  function choose(id,name,items,value,action,redraw=false){
    if(!items.some(([v])=>String(v)===String(value??"")))
      items=[[value??"",value||"Choose…"],...items];
    return label(name,'<select id="'+register(id,action,redraw)+'">'+items.map(([v,t])=>
      '<option value="'+optionValue(v)+'"'+(String(v)===String(value??"")?" selected":"")+'>'+esc(t)+'</option>').join("")+"</select>");
  }
  function toggle(id,name,checked,action,redraw=false){
    return check(register(id,action,redraw),name,checked);
  }
  function action(id,title,fn){
    return button(register(id,fn,true),title);
  }
  function set(id,title,options,values,fn,redraw=false){
    return fieldset(title,options.map(([key,name],i)=>toggle(id+i,name,values.includes(key),on=>{
      values=on?[...values,key]:values.filter(k=>k!==key);
      fn(values);
    },redraw)).join("")||"<p>No eligible columns.</p>");
  }
  function apply(event){
    const el=event.target,entry=bindings.get(el.id);
    if(!entry||el.disabled||((event.type==="click")!==(el.tagName==="BUTTON")))return;
    const next=entry.action(el.type==="checkbox"?el.checked:el.value);
    changed(el.id);
    if(entry.redraw){
      const open=Array.from(container.querySelectorAll("details[open]>summary")).map(s=>s.textContent);
      refresh();
      for(const s of container.querySelectorAll("details>summary"))if(open.includes(s.textContent))s.parentElement.open=true;
      const target=container.querySelector("#"+(next||el.id))||container.querySelector("input,select,button");
      target?.closest("details")?.setAttribute("open","");
      target?.focus({preventScroll:true});
    }
  }
  container.oninput=container.onclick=apply;
  return {input,lines,choose,toggle,action,set};
}
const filterTypes=[["between","Between, inclusive"],["eq","Equal to"],["ne","Different from"],
  ["lt","Less than"],["le","Less than or equal"],["gt","Greater than"],["ge","Greater than or equal"],
  ["isNull","Is missing"],["notNull","Is present"]];
function selectionControls(ui,r,cols,exact,sample=[]){
  const max=exact?4:32;
  const rules=r.where||[];
  const col=id=>cols.find(c=>c.id===id);
  function fresh(column,op){
    const f={column,op};
    if(!["isNull","notNull"].includes(op)){
      if(col(column)?.unit)f.unit=col(column).unit;
      if(op==="between")f.bounds=["",""];
      else f.value="";
    }
    return f;
  }
  const fields=rules.map((f,i)=>{
    const id="filter"+i;
    const bounds=f.op==="between",none=["isNull","notNull"].includes(f.op);
    const unit=f.unit?" ("+f.unit+")":"";
    const index=cols.findIndex(c=>c.id===f.column);
    const textColumn=["id","category","ordered","text"].includes(cols[index]?.type);
    // Only full, short values from the stored prefix are eligible. Use
    // an ordinal in the control, never its display string as the filter.
    const options=textColumn?sample.map(row=>row[index]):[];
    const choices=options.flatMap((v,j)=>typeof v==="string"&&v.length<=256&&options.indexOf(v)===j?
      [[String(j+1),"Record "+(j+1)+" · "+reviewText(v)]]:[]);
    const offer=choices.some(([n])=>reviewText(options[n-1])!==options[n-1]);
    function literal(key,title,value,change){
      const input=ui.input(key,title,value,change);
      if(!offer)return input;
      return input+'<details id="'+key+'Source"><summary>Copy '+esc(title.toLowerCase())+
        ' from the sample · filter '+(i+1)+'</summary><div class="actions">'+
        choices.map(([n,text])=>ui.action(key+"Record"+n,text,()=>{
          change(options[Number(n)-1]);
          return key;
        })).join("")+'</div></details>';
    }
    return '<div class="rule">'+flow(ui.choose(id+"Key","Column "+(i+1),numbered(cols),f.column,v=>{
      rules[i]=fresh(v,f.op);
    },true)+ui.choose(id+"Op","Select if",exact?filterTypes.slice(0,1):filterTypes,f.op,v=>{
      rules[i]=fresh(f.column,v);
    },true))+(none?"":bounds?flow(
      literal(id+"Lo","From"+unit,f.bounds[0],v=>{f.bounds[0]=v})+
      literal(id+"Hi","Through"+unit,f.bounds[1],v=>{f.bounds[1]=v})):
      literal(id+"Value","Literal value"+unit,f.value,v=>{f.value=v}))+
      ui.action(id+"Remove","Remove filter "+(i+1),()=>{
        rules.splice(i,1);
        if(!rules.length)delete r.where;
        return "addFilter";
      })+"</div>";
  }).join("");
  return fieldset("Selection",'<p>'+(rules.length?"Keep rows that pass every filter. Changing a column clears its bounds.":"All rows enter selection. Missing values are reviewed separately.")+"</p>"+fields+
    (rules.length<max?ui.action("addFilter","Add filter",()=>{
      rules.push(fresh(cols[0].id,exact||isMeasure(cols[0])?"between":"eq"));
      r.where=rules;
      return "filter"+(rules.length-1)+"Key";
    }):""));
}
const designs=[["unknown","Unknown"],["descriptive","Row description"],["independent","Independent units"],
  ["paired","Paired measurements"],["repeated","Repeated observations"],["clustered","Clustered observations"],
  ["weighted","Weighted design"],["series","Ordered series"]];
function designControls(ui,r,m,cols){
  const required=m.design!=="descriptive"||r.inference;
  const d=r.design||{};
  function change(k,v){
    if(!r.design)r.design={kind:"unknown"};
    if(v===""||v===false)delete r.design[k];
    else r.design[k]=v;
  }
  const paired=m.design==="paired";
  const studyTypes=[["unknown","Unknown"],["observational","Observational"],["assigned","Assigned groups"]];
  const flags=[["replicate","Replicates"],["block","Blocks"],["cluster","Clustering"],["weight","Sampling weights"],
    ["ordered","Time or order dependence"],["dependent","Other dependence"],["censoring","Censored observations"]];
  const text=[["frame","Sampling frame"],["target","Target population"],["assignment","Assignment process"],
    ["confounders","Possible confounders"],["bias","Selection bias"],["influence","Influential observations"],["extrapolation","Limits to extrapolation"]];
  const blocked=required&&((paired?"paired":"independent")!==d.kind||flags.some(([k])=>d[k]));
  const body=(required?"<p>Identify the sampling or assignment unit. A missing or blank key cannot identify a participant. "+(paired?"Choose a subject key and a visit column. Confirm independence across subjects.":"Choose one key per independent unit. Duplicate keys will stop the analysis.")+"</p>":
    "<p>Row descriptions carry no population inference. Choose a unit key to distinguish observations from units.</p>")+
    ui.choose("studyType","How were groups formed?",studyTypes,d.studyType||"unknown",v=>{change("studyType",v)})+
    flow(ui.choose("designKind","Study design",designs,d.kind||"unknown",v=>{change("kind",v);change("independent",false);if(v!=="paired")change("visit","")},true)+
      ui.choose("unitKey","Sampling unit key",[["","Unidentified"],...numbered(cols)],d.unitKey,v=>{change("unitKey",v)}))+
    (required?ui.input("allocation","What is one unit?",d.allocation,v=>{change("allocation",v.trim())})+
      (paired||d.visit?ui.choose("visit","Visit column",[["","No visit"],...numbered(cols)],d.visit,v=>{change("visit",v)},true):"")+
      ui.toggle("independent","These sampling units are independent.",d.independent,on=>{change("independent",on)}):"")+
    (r.inference?ui.toggle("normalPairs","Bivariate normal sampling is justified.",d.bivariateNormal,on=>{change("bivariateNormal",on)}):"")+
    '<details><summary>Dependence and censoring</summary>'+flags.map(([k,title])=>ui.toggle("flag"+k,title,d[k],on=>{change(k,on)},true)).join("")+"</details>"+
    '<details><summary>Scope and possible bias</summary>'+text.map(([k,title])=>ui.input("design"+k,title,d[k],v=>{change(k,v)})).join("")+"</details>"+
    (required?fieldset("Analysis intent",
      ui.toggle("exploratory","This comparison was chosen after seeing the data.",r.exploratory,on=>{r.exploratory=on})+
      ui.input("testFamily","Family of hypotheses, if applicable",r.family,v=>{
        if(v.trim())r.family=v.trim();else delete r.family;
      })+"<p>Use a named family for related ordinary tests. Adjust all raw probabilities together in Holm or Benjamini–Hochberg. Intervals here are marginal.</p>"):"")+
    (blocked?'<p class="notice">This design does not support the selected inference. You can still inspect a profile or frequency table.</p>':"");
  return required||m.id.startsWith("profile@")?fieldset("Sampling design",body):
    '<details><summary>Sampling design · '+esc(d.kind||"unknown")+"</summary>"+body+"</details>";
}

const families={norm:["Normal","location","scale"],t:["Student t","df"],chisq:["Chi-square","df"],
  f:["F","df1","df2"],binom:["Binomial","n","probability"],pois:["Poisson","mean"]};
function mathControls(ui,r){
  const keys=families[r.distribution]?.slice(1)||[];
  return fieldset("Distribution",flow(
    ui.choose("distribution","Family",Object.entries(families).map(([v,z])=>[v,z[0]]),r.distribution,v=>{
      r.distribution=v;r.parameters={};delete r.quantileUnit;
    },true)+ui.choose("operation","Return",[["density","Density or mass"],["cdf","Lower tail"],["survival","Upper tail"],["quantile","Quantile"]],r.operation,v=>{
      r.operation=v;delete r.quantileUnit;
    },true))+
    "<p>Supply positive scales and degrees of freedom. Quantiles take dimensionless probabilities strictly between 0 and 1. Discrete distributions require integer observations.</p>"+
    flow(keys.map(k=>ui.input("dist"+k,k,r.parameters[k],v=>{r.parameters[k]=v})).join("")+
      (r.distribution==="norm"&&r.operation==="quantile"?ui.input("quantileUnit","Output unit",r.quantileUnit||"1",v=>{r.quantileUnit=v}):"")));
}
function termControls(ui,r,cols){
  const terms=[];
  const predictors=cols.filter(c=>c.id!==r.response&&(isMeasure(c)||isFactor(c)));
  const fields=ui.set("predictor","Predictors in addition order",numbered(predictors),r.predictors,ids=>{
    r.predictors=ids;
    if(r.squares)r.squares=r.squares.filter(i=>ids.includes(i));
    if(r.references)for(const k of Object.keys(r.references))if(!ids.includes(k))delete r.references[k];
    delete r.interactions;
  },true);
  const active=r.predictors.map(id=>cols.find(c=>c.id===id)).filter(Boolean);
  const controls=active.map(c=>{
    if(!isFactor(c)){terms.push([c.id,c.name]);return ""}
    const base=r.references?.[c.id];
    if(base)for(const level of c.levels)if(level!==base)terms.push([c.id+"["+level+"]",c.name+" · "+level]);
    return ui.choose("base"+cols.indexOf(c),"Reference level for "+c.name,[explicitChoice,...labelsOf(c.levels)],base,v=>{
      if(v)r.references={...r.references,[c.id]:v};
      else if(r.references)delete r.references[c.id];
      delete r.interactions;
    },true);
  }).join("");
  const squares=active.filter(isMeasure);
  for(const k of r.squares||[])terms.push([k+"^2",k+"²"]);
  const interactions=r.interactions||[];
  const products=interactions.map((pair,i)=>flow(pair.map((v,j)=>ui.choose("term"+i+"by"+j,
    (j?"Times ":"Interaction ")+(i+1),[explicitChoice,...terms],v,key=>{pair[j]=key})).join(""))+
    ui.action("removeTerm"+i,"Remove interaction "+(i+1),()=>{interactions.splice(i,1);return "addInteraction"})).join("");
  return fields+controls+'<details'+(interactions.length||r.squares?.length?" open":"")+'><summary>Squares and interactions</summary>'+
    '<p>Include the lower-order terms. Changing predictors, references or squares clears interactions. Changing the response starts a new model.</p>'+
    (squares.length?ui.set("square","Squared terms",numbered(squares),r.squares||[],ids=>{
      r.squares=ids;delete r.interactions;
    },true):"")+products+
    (terms.length>=2&&terms.length+interactions.length<31?ui.action("addInteraction","Add interaction",()=>{
      interactions.push(["",""]);r.interactions=interactions;return "term"+(interactions.length-1)+"by0";
    }):"")+"</details>";
}
function variableControls(ui,r,m,cols){
  const k=m.id.split("@")[0];
  const required=t=>m.required.includes(t);
  const column=id=>cols.find(c=>c.id===id);
  const ordinal=["mann_whitney","kruskal","spearman"].includes(k);
  const measures=numbered(cols.filter(c=>isMeasure(c)&&!(k==="summary"&&c.unit==="K")||ordinal&&c.type==="ordered"));
  const all=numbered(cols.filter(c=>c.unit!=="mixed"));
  const probabilities=k==="holm"||k==="bh";
  const cat=["frequency","fisher","wilson","chi_square"].includes(k);
  let body=ordinal?"<p>For ordered categories the declared level sequence sets the ranks. Review it before proceeding. Nominal categories have no rank.</p>":"";
  if(required("x"))body+=ui.choose("x","Predictor or first vector",measures,r.x,v=>{r.x=v});
  if(required("y"))body+=ui.choose("y",k==="dot"?"Second vector":"Response",measures,r.y,v=>{r.y=v});
  if(required("response")){
    body+=ui.choose("response",k==="distribution"?"Input values":"Response",cat?all:measures,r.response,v=>{
      r.response=v;
      if(required("event"))r.event="";
      if(required("nullUnit")){r.nullUnit=column(v)?.unit||"";r.null=""}
      if(required("predictors")){r.predictors=[];delete r.references;delete r.squares;delete r.interactions}
    },true);
  }
  if(required("group")||["frequency","moments","describe","profile"].includes(k)){
    const items=all.filter(([id])=>id!==r.response);
    body+=ui.choose("group",m.design==="paired"?"Visit label":"Group",
      [required("group")?explicitChoice:["","All observations"],...items],r.group,v=>{
        if(!v)delete r.group;else r.group=v;
        if(m.design==="paired")r.design.visit=v;
        if(required("contrast"))r.contrast=["",""];
      },true);
  }
  if(column(r.group)?.type==="float64"||cat&&column(r.response)?.type==="float64"){
    body+='<p id="numericLevels">Positive and negative numeric zero share one level, <code>0.0</code>. Use that spelling for a floating-point group or event. Import names as text to keep different spellings distinct.</p>';
  }
  function level(id,name,c,value,update){
    const levels=c?.type==="bool"?["false","true"]:c?.levels;
    return levels?.length?ui.choose(id,name,[explicitChoice,...labelsOf(levels)],value,update):ui.input(id,name,value,update);
  }
  if(required("contrast")){
    const hint=k==="fisher"?"The odds ratio compares event odds in the first group with the second.":k==="mann_whitney"?
      "The probability compares a first-group observation with a second-group observation, splitting ties.":"The estimated direction is the first level minus the second.";
    body+="<p>"+hint+" Spelling and spaces matter.</p>"+flow([0,1].map(i=>level("level"+i,i?"Second level":"First level",column(r.group),r.contrast[i],v=>{r.contrast[i]=v})).join(""));
  }
  if(required("event"))body+=level("event","Outcome counted as the event",column(r.response),r.event,v=>{r.event=v});
  if(required("null"))body+=flow(ui.input("null","Comparison value",r.null,v=>{r.null=v})+ui.input("nullUnit","Comparison unit",r.nullUnit,v=>{r.nullUnit=v}));
  if(required("columns")){
    if(probabilities){
      const probability=measures.filter(([id])=>column(id)?.unit==="1");
      body+=ui.choose("inputKind","Source of probabilities",[explicitChoice,["ordinary","Ordinary, unadjusted tests"],
        ["simultaneous","Already simultaneous or adjusted"],["unknown","Uncertain"]],r.inputKind??"ordinary",v=>{r.inputKind=v},true)+
        (r.inputKind&&r.inputKind!=="ordinary"?'<p class="notice">Stop. These inputs are ineligible. Check the original tests before continuing.</p>':"")+
        ui.choose("pvalue","Raw probability column",[explicitChoice,...probability],r.columns[0],v=>{
          r.columns=[v];
          if(r.marginal)for(const side of ["lower","upper"])if(r.marginal[side]===v)r.marginal[side]="";
        },true)+
        ui.input("family","Predeclared family name",r.family,v=>{r.family=v.trim()})+
        ui.lines("hypotheses","Hypothesis IDs in row order, one per line",r.hypotheses.join("\n"),v=>{r.hypotheses=splitLines(v)})+
        "<p>Include every eligible test in the family. Use unadjusted p-values from ordinary tests only.</p>";
      body+=ui.toggle("marginal","I have a marginal 95% interval for every hypothesis.",!!r.marginal,on=>{
        if(on)r.marginal={lower:"",upper:"",level:"0.95"};else delete r.marginal;
      },true);
      if(r.marginal){
        const bounds=[explicitChoice,...measures.filter(([id])=>id!==r.columns[0])];
        body+=flow(ui.choose("lower","Lower bound",bounds,r.marginal.lower,v=>{r.marginal.lower=v})+
          ui.choose("upper","Upper bound",bounds,r.marginal.upper,v=>{r.marginal.upper=v}))+
          "<p>Supply separate columns in the same unit. The adjustment applies only to probabilities. Each interval still covers a single effect.</p>";
      }
      if(k==="bh")body+=ui.choose("dependence","Dependence assumption",[explicitChoice,["independent","Independent"],["positive","Positive dependence"]],r.dependence,v=>{r.dependence=v});
    }else body+=ui.set("variable","Variables",k==="profile"?numbered(cols):measures,r.columns,ids=>{r.columns=ids});
  }
  if(k==="moments"||k==="describe"){
    body+=ui.choose("divisor","Variance divisor",[["1","Sample · n − 1"],["0","Population · n"]],r.ddof??1,v=>{r.ddof=Number(v)});
    if(k==="describe")body+=ui.input("quantiles","Quantile probabilities, separated by commas",(r.quantiles||[0.25,0.5,0.75]).join(", "),v=>{r.quantiles=v.split(",").map(s=>s.trim())});
  }
  if(k==="pearson")body+=ui.toggle("inference","Request inference for one pair of variables.",r.inference,on=>{r.inference=on},true);
  if(required("predictors"))body+=termControls(ui,r,cols);
  if(k==="distribution")body+=mathControls(ui,r);
  return body;
}
function requiredReview(ui,r,m){
  let html="";
  for(const [k,text] of [["commonVariance","A common variance is justified independently of these results."],
    ["fixedMargins","Both margins were fixed by design."],["symmetry","The differences are symmetric."]]){
    if(m.required.includes(k))html+=ui.toggle(k,text,r[k],on=>{r[k]=on});
  }
  if(m.required.includes("precision"))html+=ui.input("precision","Decimal places for ranking differences (0–15)",r.precision,v=>{r.precision=v===""?null:Number(v)},"number");
  if(needsFloat(m))html+=ui.toggle("binary64","I reviewed binary64 conversion and possible decimal rounding.",r.floatReview,on=>{r.floatReview=on});
  return html;
}
function needsFloat(m){
  return m.precision==="binary64"&&!["fisher","wilson","chi_square"].includes(m.id.split("@")[0]);
}
function allowedMissing(m){
  const k=m.id.split("@")[0];
  if(["profile","holm","bh"].includes(k))return [null,k==="profile"?"Include missing records in the profile":"Require every probability"];
  if(["summary","describe","moments","frequency","wilson"].includes(k))return ["available_cases","Use available values"];
  if(m.design==="paired"||k==="ols1")return ["complete_pairs","Use complete pairs"];
  return ["complete_cases","Use common complete cases"];
}

// Compare decimal spellings without converting the requested value first.
// The service independently checks the stored schema and every bound.
function decimalIdentity(value){
  const m=/^([+-]?)([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]{1,3}))?$/.exec(value);
  if(!m)return;
  const places=m[3]||"";
  const digits=(m[2]+places).replace(/^0+/,"");
  if(!digits)return "0";
  const significant=digits.replace(/0+$/,"");
  const power=Number(m[4]||0)-places.length+digits.length-significant.length;
  return (m[1]==="-"?"-":"")+significant+"e"+power;
}
function roundedLimits(r,cols){
  const rows=[];
  for(const f of r.where||[]){
    const col=cols.find(c=>c.id===f.column);
    if(col?.type!=="float64")continue;
    const inputs=f.op==="between"?f.bounds:[f.value];
    inputs.forEach((raw,i)=>{
      if(typeof raw!=="string"||raw.length>128)return;
      const key=decimalIdentity(raw);
      if(!key)return;
      const rounded=Number(raw);
      if(!Number.isFinite(rounded)||rounded===0||decimalIdentity(String(rounded))===key)return;
      const edge=f.op==="between"?(i?"upper":"lower"):filterTypes.find(([key])=>key===f.op)?.[1]||f.op;
      rows.push([col.name+" · "+edge,raw,String(rounded)]);
    });
  }
  return rows;
}
function thresholdNotice(r,cols,recorded=false){
  const rows=roundedLimits(r,cols);
  if(!recorded&&!rows.length)return "";
  const text=recorded?
    "An earlier calculation used a rounded threshold. Keep this result for inspection. Review the original records and choose a new limit before running again.":
    "This threshold would change the selection limit. Choose a reviewed limit or use an exact decimal column. Check the selected records.";
  return '<p class="notice"'+(recorded?' role="alert"':'')+'><b>Review filter precision.</b> '+text+'</p>'+
    (rows.length?responsiveTable("Rounded thresholds",["Column and comparison","Entered","Binary64 limit"],rows):"");
}
function analysisChoices(m,v,r,invalidate,alternate){
  const root=$("#choices"),json=$("#recipe"),missing=$("#missing");
  const cols=v.table.schema.columns;
  const exact=m.category==="C0";
  const changed=id=>{
    invalidate();
    const review=$("#designReview");
    if(review&&id&&!id.startsWith("filter"))review.checked=false;
    json.value=JSON.stringify(r,null,2);
    const limits=$("#filterLimits");
    if(limits)limits.innerHTML=thresholdNotice(r,cols);
  };
  function render(){
    const ui=controls(root,changed,render);
    const family=["holm","bh"].includes(m.id.split("@")[0]);
    root.innerHTML='<h3>Measurements</h3>'+variableControls(ui,r,m,cols)+
      (family?"":selectionControls(ui,r,cols,exact,v.table.sample||[])+'<div id="filterLimits" aria-live="polite">'+thresholdNotice(r,cols)+'</div>')+(exact?"":designControls(ui,r,m,cols)+requiredReview(ui,r,m))+
      (m.design!=="descriptive"||r.inference?check("designReview","I reviewed the design and assumptions for this analysis."):"")+
      (alternate?'<div class="actions">'+button("switchVariance",alternate.label)+'</div>':"");
    if(alternate)bind("#switchVariance",alternate.show);
  }
  function load(){
    const [key,title]=allowedMissing(m);
    missing.replaceChildren(new Option(key?"Stop and show missing records":title,"stop"));
    if(key)missing.add(new Option(title,key));
    missing.value=r.missing||"stop";
    root.hidden=false;
    $("#manual").hidden=true;
    $("#advanced").open=false;
    render();
    changed();
  }
  load();
  json.oninput=()=>{
    root.hidden=true;
    $("#manual").hidden=false;
    invalidate();
  };
  $("#backForm").onclick=load;
  missing.onchange=()=>{
    invalidate();
    if(root.hidden)return;
    r.missing=missing.value;changed();
  };
}
function describeWork(m){
  const cost={S:"Bounded scan",K:"Finite categories",V:"Vector projection",X:"Design matrix"};
  const what=m.cost.split("/").map(c=>cost[c]||c).join(" · ");
  const limits=m.limits,items=[];
  const names={rows:"Source records",vectorRows:"Vector rows",designRows:"Design rows",designColumns:"Columns including intercept",
    cells:"Numeric cells",rowsUsed:"Eligible records",variables:"Variables",groups:"Groups",categories:"One-way categories",
    patterns:"Displayed patterns",tableRows:"Cross-table rows",tableColumns:"Cross-table columns",
    hypotheses:"Hypotheses",evaluations:"Evaluations",quantiles:"Quantile probabilities",deadlineSeconds:"Time limit (s)"};
  for(const [key,title] of Object.entries(names)){
    if(!limits[key]||key==="designRows"&&m.cost!=="X"||key==="vectorRows"&&!m.cost.includes("V")||
      key==="cells"&&m.cost!=="X"&&!m.cost.includes("V"))continue;
    items.push([title,limits[key].toLocaleString("en-US")]);
  }
  const policy={available_cases:"Only use available values after review.",complete_pairs:"Review incomplete pairs together.",
    complete_cases:"Use one common complete-case mask after review.",include_missing:"Keep missing observations in the profile.",
    stop:"Every probability must resolve."};
  return '<h3>'+esc(m.question)+'</h3>'+
    '<p><b>'+esc(m.design)+'</b> · '+esc(m.precision)+'</p><p>'+esc(m.assumptions)+'</p>'+
    (m.blocked?'<p class="notice">'+esc(m.blocked)+'</p>':"")+
    '<p>'+esc(m.eligibility)+'</p><p class="cost">'+esc(what)+'</p>'+
    '<details><summary>Sampling, units and exclusions</summary><p>'+esc(m.samplingUnit)+'</p><p>'+esc(m.units)+'</p>'+
    '<p>'+esc(policy[m.missingChoice])+'</p></details>'+
    '<details><summary>Method version and inputs</summary><p>'+esc(m.id)+'</p><p>'+esc(m.required.join(", "))+'</p>'+
    table(["Admission limit","Maximum"],items)+
    '<p>Preview checks the selected population. Some checks, including numerical rank, require a fit.</p>'+
    '<h4>Reference tests in the source tree</h4><ul>'+m.references.map(file=>"<li><code>"+esc(file)+"</code></li>").join("")+"</ul></details>";
}

function filterDescriptions(r,col){
  return (r.where||[]).map(f=>{
    const op=filterTypes.find(([k])=>k===f.op)?.[1]||f.op;
    if(f.op==="between")return col(f.column)+" from "+reviewText(f.bounds[0])+" to "+reviewText(f.bounds[1])+(f.unit?" "+f.unit:"")+", inclusive";
    const val=f.value==null?"":reviewText(f.value);
    return [col(f.column),op.toLowerCase(),val,f.unit].filter(s=>s!==""&&s!=null).join(" ");
  });
}

function reviewSelection(r,v,policy,pop,estimate){
  const col=id=>v.table.schema.columns.find(c=>c.id===id)?.name||id;
  const filters=filterDescriptions(r,col);
  const terms=[["Predictor",r.x],["Response",r.y||r.response],["Group",r.group],["Unit key",r.design?.unitKey]]
    .filter(([,id])=>id).map(([title,id])=>[title,col(id)]);
  if(r.design?.studyType)terms.push(["Group assignment",r.design.studyType]);
  if(r.family)terms.push(["Hypothesis family",r.family]);
  if(r.hypotheses){
    terms.push(["Declared tests",String(r.hypotheses.length)],["Input","Unadjusted probabilities"]);
    if(r.dependence)terms.push(["Dependence",r.dependence]);
    if(r.marginal)terms.push(["Marginal 95% limits",col(r.marginal.lower)+" and "+col(r.marginal.upper)]);
  }
  if(r.exploratory)terms.push(["Analysis intent","Exploratory"]);
  if(r.columns)terms.push(["Variables",r.columns.map(col).join(", ")]);
  if(r.predictors)terms.push(["Predictors",r.predictors.map(col).join(", ")]);
  if(r.contrast)terms.push(["Ordered levels",r.contrast.map(operandText).join(" then ")]);
  return '<h2>'+esc($("#method").selectedOptions[0].textContent)+'</h2>'+
    (terms.length?table(["Role","Column or level"],terms):"")+
    '<h3>Selection</h3><p>'+esc(filters.join(" and ")||"All records")+'</p>'+
    '<h3>Missing required values</h3><p>'+esc(policy)+'</p>'+
    '<p>'+esc(pop.counts.used)+' of '+esc(pop.counts.total)+' records contribute. Review the counts and exclusions before running.</p>'+
    (r.hypotheses?details("Hypothesis IDs in row order",r.hypotheses):"")+
    (pop.exclusions.byGroup?details("Counts by group",pop.exclusions.byGroup):"")+
    (pop.exclusions.unknownGroup?details("Records with no group label",pop.exclusions.unknownGroup):"")+
    '<p class="cost">'+esc(r.method)+' · '+esc(estimate.deadlineSeconds)+' s limit<br>'+
    'Worker memory limit · '+esc(estimate.memoryMiB)+' MiB'+
    (estimate.bufferMiB?' including a query buffer up to '+esc(estimate.bufferMiB)+' MiB':'')+
    '<br>Scratch space limit · '+esc(humanBytes(estimate.scratchBytes))+'</p>';
}
