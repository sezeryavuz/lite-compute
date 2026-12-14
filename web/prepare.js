// SPDX-License-Identifier: Apache-2.0
"use strict";

// New controls are generated from a closed vocabulary. Nothing in a table,
// operator name or literal is interpreted as an executable expression.
const stepNames=[
  ["project","Choose columns"],["sort","Sort rows"],["rename","Rename a column"],["cast","Change type"],
  ["convert","Convert units"],["recode","Recode labels"],["filter","Filter rows"],["derive","Calculate a column"],
  ["group","Summarise by group"],["long","Stack columns to rows"],["wide","Spread rows to columns"],["join","Join another version"]
];
const treeNames=[
  ["column","Column"],["decimal","Decimal number"],["text","Text value"],["bool","Boolean value"],
  ["add","Add"],["sub","Subtract"],["mul","Multiply"],["div","Divide"],["abs","Absolute value"],["pow","Integer power"],
  ["sqrt","Square root"],["log","Natural logarithm"],["exp","Exponential"],...filterTypes.slice(1),
  ["and","Both conditions"],["or","Either condition"],["if","If condition"]
];
const targetUnits=["m","cm","mm","s","ms","min","V","mV","uV","µV","g/L","mg/L","ug/L","µg/L","K","°C","deltaC","deltaK"];
const hasFloat=(ui,s)=>ui.toggle("stepFloat","I accept binary64 arithmetic and its rounding for this step.",s.floatReview,on=>{s.floatReview=on});
const leaf=()=>({column:""});
function expression(op){
  if(op==="column")return leaf();
  if(op==="decimal")return {type:op,literal:"",unit:"1"};
  if(op==="text"||op==="bool")return {type:op,literal:op==="bool"?false:""};
  const count=op==="if"?3:["abs","sqrt","log","exp","pow","isNull","notNull"].includes(op)?1:2;
  return {op,args:Array.from({length:count},leaf),...(op==="pow"?{power:2}:{})};
}
// Keep the visual tree while editing. Preorder encoding preserves each
// operand without nesting a large tree inside the replay manifest.
function encodeStep(step){
  const root=step.expr;
  if(!root||root.prefix||!["filter","derive"].includes(step.op))return step;
  const prefix=[];
  let deepest=0;
  function append(node,depth){
    if(depth>8||prefix.length===64)throw new Error("Use at most 64 expression nodes and eight levels.");
    if(!node||typeof node!=="object"||Array.isArray(node))throw new Error("Use a typed expression.");
    const {args,...token}=node;
    deepest=Math.max(deepest,depth);
    prefix.push(token);
    if(args!==undefined){
      if(!Array.isArray(args)||!node.op||args.length!==expression(node.op).args?.length)
        throw new Error("Check the number of operands.");
      for(const child of args)append(child,depth+1);
    }else if(node.op)throw new Error("Supply every operand.");
  }
  append(root,1);
  return deepest>=5?{...step,expr:{prefix}}:step;
}
function treeEditor(ui,cols,root){
  let nodes=0;
  function size(node){return 1+(node.args||[]).reduce((n,a)=>n+size(a),0)}
  const total=size(root);
  function build(node,name,depth){
    const id="node"+nodes++,kind=node.op||node.type||"column";
    const items=treeNames.filter(([op])=>{
      const next=expression(op);
      return !next.args||op===kind||depth<8&&total-size(node)+size(next)<=64;
    });
    let out=ui.choose(id+"Op",name,items,kind,op=>{
      for(const key of Object.keys(node))delete node[key];
      Object.assign(node,expression(op));
    },true);
    if(kind==="column")out+=ui.choose(id+"Column","Use column",[explicitChoice,...numbered(cols)],node.column,v=>{node.column=v});
    if(kind==="bool")out+=ui.toggle(id+"Bool","True",node.literal,on=>{node.literal=on});
    if(kind==="decimal"||kind==="text")out+=ui.input(id+"Literal","Literal value",node.literal,v=>{node.literal=v});
    if(kind==="decimal")out+=ui.input(id+"Unit","Unit or 1",node.unit,v=>{node.unit=v});
    if(kind==="pow")out+=ui.choose(id+"Power","Power",labelsOf([-3,-2,-1,0,1,2,3]),node.power,v=>{node.power=Number(v)});
    const labels=kind==="if"?["Test","When true","When false"]:node.args?.length===1?["Operand"]:["Left","Right"];
    return '<div class="operand">'+flow(out)+(node.args||[]).map((child,i)=>build(child,labels[i],depth+1)).join("")+"</div>";
  }
  return fieldset("Typed expression",'<p>Use matching units for comparisons and addition. Division, logs, roots and negative powers require explicit binary64 review. Subtract two temperatures in the same scale to get a difference. Use deltaC or deltaK for temperature changes. Missing inputs propagate.</p>'+
    "<p>"+total+" of 64 nodes · maximum depth 8</p>"+build(root,"Operation",1));
}
function newStep(op){
  const initial={
    sort:{keys:[]},project:{columns:[]},rename:{column:"",name:""},cast:{column:"",type:"text"},
    convert:{column:"",to:"",scale:0},recode:{column:"",pairs:[["",""]]},
    filter:{expr:expression("eq")},derive:{id:"",name:"",expr:leaf(),scale:0},
    group:{keys:[],aggregates:[{fn:"count",column:"",id:"n"}],missing:"stop"},
    long:{columns:[],variable:"measure",value:"reading"},wide:{keys:[],levels:[],variable:"",value:""},
    join:{pairs:[["",""]],how:"left",cardinality:"1:1",prefix:"ref_"}
  };
  return {op,...initial[op]};
}
function requestStep(step){
  const {pairs,...fields}=step;
  if(!pairs)return fields;
  const join=step.op==="join";
  if(new Set(pairs.map(p=>p[0])).size!==pairs.length)
    throw new Error("Use each source label or left key only once.");
  if(join&&pairs.some(pair=>pair.some(v=>!v)))throw new Error("Choose both sides of each key.");
  return {...fields,[join?"keys":"mapping"]:Object.fromEntries(pairs)};
}
function pairedFields(ui,s,cols,right){
  const join=s.op==="join";
  return s.pairs.map((pair,i)=>{
    const id="pair"+i;
    const fields=pair.map((value,j)=>{
      const label=(join?(j?"Right key":"Left key"):(j?"Replace with":"Original label"))+" "+(i+1);
      const edit=v=>{pair[j]=v};
      return join?ui.choose(id+"key"+j,label,[explicitChoice,...numbered(j?right:cols)],value,edit):
        ui.input(id+"key"+j,label,value,edit);
    }).join("");
    return flow(fields)+(s.pairs.length>1?ui.action(id+"remove","Remove pair "+(i+1),()=>{
      s.pairs.splice(i,1);return "addPair";
    }):"");
  }).join("")+(s.pairs.length<128?ui.action("addPair",join?"Add key":"Add label mapping",()=>{
    s.pairs.push(["",""]);return "pair"+(s.pairs.length-1)+"key0";
  }):"");
}

function operationControls(ui,s,cols,right){
  const keys=numbered(cols);
  const col=id=>cols.find(c=>c.id===id);
  const target=(key,name)=>ui.input("step"+key,name,s[key],v=>{s[key]=v});
  const choose=(key,name,items=keys)=>ui.choose("step"+key,name,[explicitChoice,...items],s[key],v=>{
    s[key]=v;
    if(s.op==="convert"&&key==="column"){
      if(col(v)?.unit==="mixed"){
        s.unitColumn="";
        s.keepUnitLabels=true;
      }else{
        delete s.unitColumn;
        delete s.keepUnitLabels;
      }
    }
    if(s.op==="cast"&&key==="column"&&["decimal","int64","float64"].includes(s.type))s.unit=col(v)?.unit||"";
  },key==="column");
  const scale=()=>ui.input("stepScale","Exact fractional places (0–38)",s.scale,v=>{s.scale=v===""?null:Number(v)},"number");
  const set=(key,name)=>ui.set("step"+key,name,keys,s[key],ids=>{s[key]=ids});
  const levels=()=>ui.lines("stepLevels","Levels in order, one per line",s.levels.join("\n"),v=>{s.levels=splitLines(v)})+
    target("reference","Reference level");
  const typeChoice=()=>ui.choose("stepType","Interpret as",types,s.type,v=>{
    for(const k of ["unit","format","levels","reference","scale","floatReview"])delete s[k];
    s.type=v;
    if(["int64","decimal","float64"].includes(v))s.unit=col(s.column)?.unit||"";
    if(v==="decimal")s.scale=0;
    if(isFactor(s)){s.levels=[];s.reference=""}
    if(v==="date"||v==="timestamp")s.format=v==="date"?"YYYY-MM-DD":"RFC3339";
  },true);
  switch(s.op){
    case "project":return set("columns","Keep in selection order");
    case "sort":return set("keys","Stable keys in selection order")+ui.toggle("descending","Descending order",s.descending,on=>{s.descending=on})+
      "<p>Missing values sort last. Original positions break ties.</p>";
    case "rename":return choose("column","Column")+target("name","New display name")+"<p>The stable column ID stays the same.</p>";
    case "cast":return choose("column","Column")+typeChoice()+
      ("unit" in s?target("unit","Unit or 1"):"")+(s.type==="decimal"?scale():"")+
      (s.type==="float64"?hasFloat(ui,s):"")+(isFactor(s)?levels():"")+
      (s.format?"<p>Values must follow "+esc(s.format)+".</p>":"");
    case "recode":return choose("column","Labels",numbered(cols.filter(c=>["id","text","category","ordered"].includes(c.type))))+
      "<p>Whitespace is significant. Labels without a mapping remain unchanged.</p>"+pairedFields(ui,s,cols,[])+
      ui.toggle("stepCategories","Set category levels and a reference",!!s.levels,on=>{
        if(on){s.levels=[];s.reference=""}else{delete s.levels;delete s.reference}
      },true)+(s.levels?levels():"");
    case "convert":return choose("column","Measurement",numbered(cols.filter(c=>isMeasure(c)||c.unit==="mixed")))+
      ("unitColumn" in s?choose("unitColumn","Unit in each row",numbered(cols.filter(c=>["text","category","ordered"].includes(c.type))))+
        (cols.some(c=>c.id!==s.column&&c.unit==="mixed")?
          '<p>Keeping the source labels. Another measurement still has mixed units and may need the same labels.</p>':
          ui.toggle("keepUnitLabels","Keep the original unit labels",s.keepUnitLabels,on=>{s.keepUnitLabels=on},true)+
          (s.keepUnitLabels?'<p>The label column will describe the input. Read the new measurement unit in the output schema.</p>':
            '<p class="notice">Every row label will change to the target unit, including rows with zero or missing readings. Only do this for a dedicated unit column.</p>')):"")+
      choose("to","Convert to",labelsOf(targetUnits))+scale()+
      "<p>Use matching dimensions. Absolute temperatures and temperature differences use separate conversion rules.</p>";
    case "derive":
    case "filter":return (s.op==="derive"?flow(target("id","New stable ID")+target("name","Column title"))+scale():"<p>Keep only rows where the expression is true. False and missing results are excluded from this version.</p>")+
      treeEditor(ui,cols,s.expr)+hasFloat(ui,s);
    case "join":return "<p>Match on exact keys, such as an identifier or a scaled decimal. Every right key must be unique. Missing keys never match. Blank text cannot identify a match. Both versions and their permissions remain linked.</p>"+
      ui.choose("joinHow","Join", [["left","Keep all left rows"],["inner","Keep matched rows"]],s.how,v=>{s.how=v})+
      ui.choose("joinSize","Expected cardinality",[["1:1","One to one"],["m:1","Many to one"]],s.cardinality,v=>{s.cardinality=v})+
      target("prefix","Prefix for right columns")+(right?pairedFields(ui,s,cols,right):"<p>Load a right version below to choose the join keys.</p>");
    case "long":return set("columns","Stack these matching columns")+
      target("variable","New label column ID")+target("value","New measurement column ID")+
      "<p>Each selected column creates a row per source observation, in the chosen order.</p>";
    case "wide":return set("keys","One output row per key")+choose("variable","Column with new names")+choose("value","Measurement")+
      ui.lines("stepLevels","All level IDs in order, one per line",s.levels.join("\n"),v=>{s.levels=splitLines(v)})+
      "<p>Choose complete, exact keys in one unit. Missing keys, blanks and duplicate combinations stop the pivot. Missing measurements stay missing. New names must be valid stable IDs.</p>";
    case "group":return set("keys","Group by up to four keys")+
      s.aggregates.map((a,i)=>{
        const id="summary"+i;
        return fieldset("Output "+(i+1),ui.choose(id+"Fn","Summary",
          [["count","Count present"],["missing","Count missing"],["sum","Sum"],["mean","Mean"],["median","Median"],["min","Minimum"],["max","Maximum"],
           ["sd","Standard deviation"],["variance","Variance"],["quantile","Quantile"],["iqr","Interquartile range"],["mad","Median absolute deviation"]],
          a.fn,v=>{a.fn=v;delete a.probability;delete a.ddof;if(v==="quantile")a.probability=0.5;if(["sd","variance"].includes(v))a.ddof=1},true)+
          ui.choose(id+"Value","Source column",[explicitChoice,...keys],a.column,v=>{a.column=v})+
          (a.fn==="quantile"?ui.input(id+"Probability","Probability (0 to 1, linear interpolation)",a.probability,v=>{a.probability=v.trim()===""?null:Number(v)}):"")+
          (["sd","variance"].includes(a.fn)?ui.choose(id+"Divisor","Divisor",[[1,"Sample · n − 1"],[0,"Population · n"]],a.ddof??1,v=>{a.ddof=Number(v)}):"")+
          ui.input(id+"Id","Output ID",a.id,v=>{a.id=v})+
          (s.aggregates.length>1?ui.action(id+"Remove","Remove output",()=>{s.aggregates.splice(i,1);return "addSummary"}):""));
      }).join("")+(s.aggregates.length<32?ui.action("addSummary","Add output",()=>{
        s.aggregates.push({fn:"count",column:"",id:""});return "summary"+(s.aggregates.length-1)+"Fn";
      }):"")+ui.choose("stepMissing","Missing measures",[["stop","Stop on missing values"],["available_cases","Use available measures"]],s.missing,v=>{s.missing=v})+
      "<p>Add a count for each measure to track its denominator. Missing group keys are retained as a separate group. Median absolute deviation is unscaled.</p>"+hasFloat(ui,s);
  }
  throw new Error("Select a supported step.");
}
function stepLabel(step){
  const title=stepNames.find(([op])=>op===step.op)?.[1]||step.op;
  return [title,step.column,step.to||step.name].filter(Boolean).join(" · ");
}
function stepReview(data){
  const t=data.table;
  const audit=t.quality.history;
  const budget=data.estimate;
  const fmt=n=>n.toLocaleString("en");
  return panel('<h2>After · '+t.rows+' rows</h2>'+
    table(["Step","Before","After","Changed","Changed records (first 64)"],audit.map(h=>[
      h.op,h.before,h.after,h.changedCount??"See lineage",(h.changed||[]).join(", ")]))+
    audit.filter(h=>h.op==="convert").map(h=>{
      const step=data.recipe.steps[h.step-1];
      const labels=h.unitLabels==="source"?" keeps the input units.":h.unitLabels==="target"?" now lists the target unit.":"";
      return '<p><b>Step '+h.step+' · '+esc(step.column)+' in '+esc(step.to)+'</b>'+
        (labels?' · '+esc(h.unitColumn)+labels:"")+'</p>'+
        table(["Input unit","Multiply by","Add","Divide by"],Object.entries(h.conversion).map(([unit,rule])=>
          [unit,rule.factor,rule.offset,rule.divisor]));
    }).join("")+
    audit.filter(h=>h.annotationRule==="field-annotations@1").map(h=>
      '<p>Step '+h.step+(h.op==="cast"?' · Preserve the written time offset alongside the UTC instant.':
        ' · Copy the source field with its missing reasons and any recorded time offsets.')+'</p>').join("")+
    audit.filter(h=>h.op==="sort").map(h=>'<p>'+h.movedCount+' records moved. Values are unchanged. '+esc(h.order)+'.</p>').join("")+
    audit.filter(h=>h.op==="filter").map(h=>'<p>'+h.excludedCount+' records excluded at step '+h.step+'.</p>').join("")+
    audit.filter(h=>h.op==="join").map(h=>'<p>Unmatched left rows · '+h.unmatched+
      ' · Unmatched lookup rows · '+h.rightUnmatched+' · Null keys on left · '+h.leftNullKeys+' · Null keys on right · '+h.rightNullKeys+'</p>').join("")+
    audit.filter(h=>h.op==="wide").map(h=>{
      const step=data.recipe.steps[h.step-1];
      return '<p>Step '+h.step+' · Matching keys verified · '+esc(step.keys.join(", "))+
        '. Each key is complete. A missing measurement cannot create a new match.</p>';
    }).join("")+
    audit.filter(h=>h.op==="group"&&h.missingByMeasure).map(h=>'<h3>Review the grouped measures</h3>'+
      '<p>'+esc(h.convention)+' '+esc(h.order)+'</p>'+
      table(["Source","Missing readings"],Object.entries(h.missingByMeasure))+
      (Object.keys(h.undefinedGroups).length?table(["Output","Groups with no defined value"],Object.entries(h.undefinedGroups)):"")+
      '<p>'+esc(h.missingKeys)+' observations have a missing group key.</p>').join("")+
    sample(t)+
    '<h3>Work and storage</h3><p>'+fmt(budget.steps)+' of 32 steps · '+fmt(budget.joins)+' of 2 joins · '+
    fmt(budget.derived)+' of 16 derived columns, including saved steps on both inputs.</p>'+
    '<p>This preview used '+fmt(t.quality.evaluations)+' scalar evaluations. Adding '+fmt(budget.upstream)+
    ' upstream gives '+fmt(t.quality.evaluations+budget.upstream)+' of 1,000,000,000.</p>'+
    '<details><summary>How much space is reserved?</summary><p>The estimate allows up to '+fmt(budget.evaluations)+
    ' evaluations and '+fmt(budget.rowsWritten)+' rows written across the new steps. Peak dimensions include the inputs.</p>'+
    table(["Capacity","Reserved or estimated"],[["Peak rows",fmt(budget.peakRows)],["Peak columns",fmt(budget.peakColumns)],
      ["Output cap",humanBytes(budget.savedBytes)],["Record lists",humanBytes(budget.membershipBytes)],["Scratch including spills",humanBytes(budget.scratchBytes)]])+
    '<p>A filter can retain every row. To use the smaller count for later steps, freeze the filtered version first.</p></details>'+
    details("Lineage and quality",t.quality)+details("Output schema",t.schema)+
    '<div class="actions">'+button("derive","Freeze prepared version",true)+button("extend","Keep steps and add another")+'</div>');
}

function transformView(d,v,initial=[],after=null){
  let steps=structuredClone(initial),active=null,cols=v.table.schema.columns,right=null;
  let revision=0,manual=false;
  const path="/versions/"+v.id+"/transforms";
  show(heading("New derived version","Prepare observations")+
    '<div class="split sourcePage"><div>'+panel('<h2>Before · '+v.table.rows+' rows</h2>'+sample(v.table)+
      details("Input columns",v.table.schema.columns)+button("returnTable","Back to analysis"))+'</div>'+
    panel('<h2>Review steps</h2><p>Changes create a new version. The original remains available. Review each step before adding another.</p>'+
      '<div id="ordered"></div><div id="formSteps">'+select("newOp","Next operation",[["","Choose a step…"],...stepNames])+
      '<div id="operation"></div><div id="joinInput" hidden></div></div>'+
      field("changeNote","Reason for changes","Reviewed preparation")+
      '<details id="editSteps"><summary>Inspect ordered transformations</summary>'+
      editor("steps","Steps in this version",steps)+
      check("manualSteps","Use edited steps. The form will be ignored.")+'</details>'+
      button("reviewSteps","Preview changes",true))+'</div><div id="changes"></div>');
  const changed=$("#changes"),operation=$("#operation"),joinBox=$("#joinInput"),newOp=$("#newOp");
  function invalidate(){revision++;changed.replaceChildren()}
  function review(){
    invalidate();
    if(!manual){
      let proposed;
      try{proposed=active?[...steps,requestStep(active)]:steps}
      catch{proposed=null}
      $("#steps").value=proposed?JSON.stringify(proposed,null,2):"";
    }
  }
  function render(){
    const ordered=$("#ordered");
    ordered.innerHTML=steps.length?steps.map((s,i)=>details((i+1)+" · "+stepLabel(s),s)).join("")+
      button("dropStep","Remove last step"):"";
    if(steps.length)bind("#dropStep",()=>{
      steps.pop();active=null;newOp.value="";
      if(!steps.some(s=>s.op==="join"))right=null;
      cols=steps.length?null:v.table.schema.columns;
      render();
      if(!cols)notify("Preview the shortened sequence before adding another step.");
    });
    newOp.disabled=!cols||steps.length>=32;
    const ui=controls(operation,review,render);
    operation.innerHTML=active?operationControls(ui,active,cols,right?.table.schema.columns):"";
    joinBox.hidden=active?.op!=="join";
    if(!joinBox.hidden){
      if(right){
        joinBox.innerHTML=fieldset("Right version","<p>"+esc(right.id)+" · "+right.table.rows+" observations</p>"+
          sample(right.table)+(steps.some(s=>s.op==="join")?"":button("otherTable","Choose another version")));
        if($("#otherTable"))bind("#otherTable",()=>{
          active.pairs=[["",""]];right=null;render();
        });
      }else searchTables();
    }
    review();
  }
  function searchTables(){
    joinBox.innerHTML=fieldset("Right input",field("findTitle","Search by study or creator")+
      button("findRight","Find studies")+'<div id="joinResults"></div>');
    const list=$("#joinResults");
    async function findStudies(query,offset=0){
      const params=new URLSearchParams({q:query,limit:"21",offset:String(offset)});
      const {items}=await get("/datasets?"+params);
      if(!list.isConnected)return;
      list.innerHTML=(items.length?
        select("rightStudy","Study",items.slice(0,20).map(z=>[z.id,z.title+" · "+smallID(z.id)]))+
        button("listVersions","Find eligible versions"):"<p>No matching study.</p>")+
        pager("joinStudy",offset,items.length>20)+'<div id="rightVersions"></div>';
      turnPage("joinStudy",offset,20,n=>findStudies(query,n));
      if(!items.length)return;
      const current=$("#rightStudy");
      current.onchange=()=>$("#rightVersions").replaceChildren();
      async function showVersions(study,start=0){
        const target=$("#rightVersions");
        const {items:rows,nextOffset}=await get("/datasets/"+study+"/versions?view=summary&limit=20&offset="+start);
        if(!target.isConnected||current.value!==study)return;
        const options=rows.filter(w=>w.id!==v.id&&w.prepared&&!needsPreparationReview(w));
        target.innerHTML=(options.length?select("right","Right version",options.map(w=>[
          w.id,[w.note,dayStamp(w.created),smallID(w.id),w.rows+" rows"].filter(Boolean).join(" · ")]))+
          button("useRight","Use right version"):"<p>No other typed version is available on this page.</p>")+
          pager("joinVersion",start,nextOffset!=null);
        turnPage("joinVersion",start,20,n=>showVersions(study,n));
        if(options.length)bind("#useRight",async()=>{
          const field=$("#right"),selected=field.value;
          const chosen=await get("/versions/"+selected);
          if(!field.isConnected||field.value!==selected||current.value!==study)return;
          right=chosen;
          render();
          $("#pair0key0").focus();
        });
      }
      bind("#listVersions",()=>showVersions(current.value));
    }
    bind("#findRight",()=>findStudies($("#findTitle").value.trim()));
  }
  bind("#returnTable",()=>prepare(d,v));
  newOp.onchange=()=>{
    active=newOp.value?newStep(newOp.value):null;
    render();
  };
  $("#manualSteps").onchange=()=>{
    manual=$("#manualSteps").checked;
    $("#formSteps").hidden=$("#ordered").hidden=manual;
    review();
  };
  $("#steps").oninput=()=>{
    $("#manualSteps").checked=true;
    $("#manualSteps").onchange();
  };
  $("#changeNote").oninput=invalidate;
  bind("#reviewSteps",async()=>{
    invalidate();
    const generation=revision;
    const proposed=manual?JSON.parse($("#steps").value):active?[...steps,requestStep(active)]:steps;
    if(!Array.isArray(proposed)||!proposed.length)throw new Error("Choose an operation first.");
    const join=proposed.some(s=>s.op==="join");
    if(join&&!right)throw new Error("Choose a right version using the Join form.");
    const req={steps:structuredClone(proposed.map(encodeStep)),right:join?right.id:"",note:$("#changeNote").value.trim()};
    const {data,tag}=await api(path+"/preview","POST",req);
    if(!changed.isConnected||generation!==revision)return;
    changed.innerHTML=stepReview(data);
    $("#derive").focus();
    bind("#derive",async()=>{
      const w=await post(path,req,tag);
      if(changed.isConnected&&generation===revision)await prepare(d,w,after);
    });
    bind("#extend",()=>{
      steps=req.steps;cols=data.table.schema.columns;active=null;
      if(!join)right=null;
      newOp.value="";
      $("#manualSteps").checked=false;
      $("#manualSteps").onchange();
      $("#editSteps").open=false;
      render();
      newOp.focus();
    });
  });
  render();
}
