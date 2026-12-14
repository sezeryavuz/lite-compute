// SPDX-License-Identifier: Apache-2.0
"use strict";

function probabilityGuide(operation,discrete){
  switch(operation){
    case "pmf":return "Probability of exactly the input count";
    case "pdf":return "Density at the input. A density can exceed one";
    case "cdf":return "Lower tail · P(X ≤ input)";
    case "sf":return "Upper tail · P(X > input)";
    case "ppf":return discrete?"Smallest count with lower tail at least the input probability":
      "Quantile at the input probability";
  }
  return operation;
}

const evaluationSize=20;
const unresolvedEvaluation="Tail unresolved at this precision";
const evaluationRange="Below normal binary64 range";
const evaluationLabels={
  both:"Input and result",input:"Input only",output:"Result only",
  unresolved:"Result unresolved",reference_only:"Reference only",current_only:"Current only"
};

function evaluationReview(diff){
  if(diff.methods?.length!==2||!diff.methods.every(x=>x==="distribution@1.0.5"))return "";
  const [a,b]=diff.recipes;
  const compatible=comparableSummaries(diff,["distribution@1.0.5"])&&diff.before.unit===diff.after.unit&&
    Array.isArray(diff.diagnosticDigests)&&diff.diagnosticDigests.length===2&&
    !a.design?.unitKey&&a.design?.kind!=="paired";
  if(!compatible){
    const options=r=>Object.entries(r.parameters).map(([k,v])=>k+" = "+v).join(", ");
    return '<h3>Distribution settings</h3><p class="notice">Read these evaluations separately. Check the settings, input definitions and computation history.</p>'+
      responsiveTable("Distribution settings",["Setting","Reference","Current"],[
        ["Family",families[a.distribution][0],families[b.distribution][0]],
        ["Operation",a.operation,b.operation],["Parameters",options(a),options(b)],
        ["Output unit",diff.before.unit,diff.after.unit]
      ]);
  }
  const ref=diff.before,cur=diff.after;
  const guide=probabilityGuide(ref.operation,["binom","pois"].includes(ref.distribution));
  const name=reviewText(measureName(diff,a.response));
  const samePreview=diff.differences.includes("diagnostics")&&
    canonicalJSON(ref.values)===canonicalJSON(cur.values)&&ref.n===cur.n;
  return '<h3>Compare distribution evaluations</h3><p>'+esc(families[a.distribution][0])+' · '+esc(guide)+
    '. Input · '+esc(name)+'. Output unit · '+esc(ref.unit)+'.</p>'+
    (samePreview?'<p class="notice">The preview values agree, but the full diagnostic records differ.</p>':"")+
    '<p>Check all '+ref.n+' reference and '+cur.n+' current evaluations by source position. A different observation can occupy the same position. Check the row order.</p>'+
    '<div id="evaluationReport">'+button("findEvaluations","Find changed evaluations")+'</div>';
}

function validEvaluation(row,index,recipe){
  if(!row||row.record!==index||!Number.isFinite(row.input))return false;
  const exact=keys=>Object.keys(row).length===3+keys.length&&keys.every(k=>Object.hasOwn(row,k));
  const discrete=["binom","pois"].includes(recipe.distribution);
  const supported=x=>Number.isFinite(x)&&(
    discrete?Number.isInteger(x)&&x>=0&&x<=2**53:
    !["f","chisq"].includes(recipe.distribution)||x>=0
  );
  if(recipe.operation==="quantile")
    return exact([])&&row.input>0&&row.input<1&&supported(row.value);
  if(!supported(row.input))return false;
  const y=row.value,log=row.logValue;
  if(y===null){
    if(row.reason===unresolvedEvaluation)return exact(["reason"]);
    return row.reason===evaluationRange&&Number.isFinite(log)&&log<=Math.log(2**-1022)&&exact(["reason","logValue"]);
  }
  const density=recipe.operation==="density"&&!discrete;
  if(!Number.isFinite(y)||y<0||!density&&y>1)return false;
  if(y===0)return row.boundary===true&&exact(["boundary"]);
  return exact([])||exact(["logValue"])&&Number.isFinite(log)&&(density||log<=0);
}

// A late response must belong to these two runs, this choice of reference
// and this page. Reject inconsistent totals and ambiguous absence markers.
function validEvaluationPage(p,diff,ids,currentHash,offset,previous){
  const req=diff.recipes[0],used=diff.counts.map(c=>c.used);
  const same=(a,b)=>canonicalJSON(a)===canonicalJSON(b);
  if(!p||!same(p.runs,ids)||!same(p.versions,diff.versions)||!same(p.evaluated,used)||
     p.alignment!=="ordinal"||p.method!==req.method||p.distribution!==req.distribution||
     p.operation!==req.operation||p.unit!==diff.before.unit||!Array.isArray(p.sha256)||p.sha256.length!==2||
     !p.sha256.every(x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x))||p.sha256[1]!==currentHash||!same(p.sha256,diff.diagnosticDigests)||
     (p.sha256[0]!==p.sha256[1])!==diff.differences.includes("diagnostics")||
     p.limit!==evaluationSize||p.offset!==offset||!Array.isArray(p.items))return false;
  const keys=["shared","inputChanges","outputChanges","unresolved","referenceOnly","currentOnly","total"];
  if(keys.some(k=>!naturalCount(p[k]))||used.some((n,i)=>!naturalCount(n)||n<1||n>10000||n!==[p.referenceOnly,p.currentOnly][i]+p.shared)||
     p.inputChanges>p.shared||p.outputChanges+p.unresolved>p.shared)return false;
  if(p.sha256[0]===p.sha256[1]&&(p.inputChanges||p.outputChanges||p.referenceOnly||p.currentOnly))return false;
  const both=p.total-p.referenceOnly-p.currentOnly;
  if(both<Math.max(p.inputChanges,p.outputChanges+p.unresolved)||both>Math.min(p.shared,p.inputChanges+p.outputChanges+p.unresolved)||
     p.items.length!==Math.min(p.limit,Math.max(0,p.total-offset))||offset&&offset>=p.total)return false;
  if(previous&&(!same(p.sha256,previous.sha256)||keys.some(k=>p[k]!==previous[k])))return false;
  if(previous?.offset+p.limit===offset&&p.items[0]?.record<=previous.items.at(-1)?.record)return false;
  if(previous?.offset===offset+p.limit&&previous.items[0]?.record<=p.items.at(-1)?.record)return false;
  const counted=Object.fromEntries(keys.map(k=>[k,0]));
  let last=0;
  for(const item of p.items){
    if(!item||!Number.isSafeInteger(item.record)||item.record<=last)return false;
    const {record,before:a,after:b,change}=item;
    last=record;
    if([a,b].some((r,i)=>r!==null&&(record>diff.counts[i].total||!validEvaluation(r,record,req))))return false;
    if(a===null||b===null){
      if(a===b||change!==(a===null?"current_only":"reference_only"))return false;
      counted[a===null?"currentOnly":"referenceOnly"]++;
      continue;
    }
    const input=a.input!==b.input;
    if(input)counted.inputChanges++;
    counted.shared++;
    if(a.reason===unresolvedEvaluation||b.reason===unresolvedEvaluation){
      if(change!=="unresolved")return false;
      counted.unresolved++;
      continue;
    }
    const output=["value","logValue","reason","boundary"].some(k=>a[k]!==b[k]);
    if(output)counted.outputChanges++;
    if(!input&&!output||change!==(input?(output?"both":"input"):"output"))return false;
  }
  const complete=p.items.length===p.total;
  return keys.filter(k=>k!=="total").every(k=>counted[k]<=p[k]&&(!complete||k==="shared"||counted[k]===p[k]));
}

function evaluationAmount(row){
  if(row.boundary===true)return "0 (exact boundary)";
  if(row.value!==null)return String(row.value);
  if(row.reason===evaluationRange&&Number.isFinite(row.logValue))return "Positive, below normal range";
  return "Unresolved at this precision";
}
function evaluationValue(row){
  if(!row)return "Not evaluated";
  return String(row.input)+" → "+evaluationAmount(row)+
    (row.logValue===undefined?"":"\nNatural log "+row.logValue);
}

function evaluationContent(p){
  const end=p.offset+p.items.length;
  const number=1+p.offset/p.limit,pages=Math.ceil(p.total/p.limit);
  const report=p.shared+" positions evaluated in both runs. Inputs changed at "+p.inputChanges+
    ". Resolved results changed at "+p.outputChanges+".";
  const oneSided="Reference only · "+p.referenceOnly+" · Current only · "+p.currentOnly+".";
  const uncertainty=p.unresolved?'<p class="notice">'+p.unresolved+
    ' shared positions have an unresolved value. They are listed separately and omitted from the count of changed results.</p>':"";
  const nav=pages>1?'<div class="countNav">'+
    (number>1?button("evalBack","Previous page"):"")+
    (number<pages?button("evalNext","Next page"):"")+
    '<label>Page of '+pages+'<input type="number" id="evalNumber" value="'+number+'" min="1" max="'+pages+'" step="1"></label>'+
    button("evalGo","Go to page")+'</div><p id="evalProblem" role="status"></p>':"";
  const rows=p.items.map(item=>[item.record,evaluationValue(item.before),evaluationValue(item.after),evaluationLabels[item.change]]);
  const title=p.total?"Listed positions "+(p.offset+1)+"–"+end+" of "+p.total:"No changed or unresolved evaluations";
  return '<h3 tabindex="-1" id="evalHeading">'+title+'</h3><p>'+report+' '+oneSided+'</p>'+uncertainty+nav+
    (rows.length?responsiveTable("Distribution changes",["Position","Reference input → result","Current input → result","Change"],rows):"")+
    details("Evaluation sources",{runs:p.runs,versions:p.versions,diagnosticSHA256:p.sha256});
}

function attachEvaluationChanges(container,diff,reference,current){
  const box=container.querySelector("#evaluationReport");
  if(!box||!diff)return;
  const ids=[reference,current.id];
  const currentHash=current.result.hashes.diagnostics;
  let previous;
  async function page(offset){
    const ticket=Symbol();
    box.request=ticket;
    const active=()=>box.isConnected&&box.request===ticket;
    box.setAttribute("aria-busy","true");
    box.innerHTML='<p role="status">Checking both complete evaluation files…</p>';
    try{
      if(!ids.every(id=>typeof id==="string"&&/^[A-Z2-7]{26}$/.test(id)))throw new Error();
      const p=await get("/runs/"+ids[0]+"/diagnostics/changes?with="+ids[1]+"&limit="+evaluationSize+"&offset="+offset);
      if(!active())return;
      if(!validEvaluationPage(p,diff,ids,currentHash,offset,previous))throw new Error();
      box.innerHTML=evaluationContent(p);
      previous=p;
      const back=box.querySelector("#evalBack"),next=box.querySelector("#evalNext");
      if(back)back.onclick=()=>page(offset-evaluationSize);
      if(next)next.onclick=()=>page(offset+evaluationSize);
      const field=box.querySelector("#evalNumber");
      if(field){
        const jump=()=>{
          const n=field.valueAsNumber;
          if(!Number.isSafeInteger(n)||n<1||n>Number(field.max)){
            box.querySelector("#evalProblem").textContent="Choose a whole page from 1 to "+field.max+". The displayed rows are unchanged.";
            field.focus();
            return;
          }
          page((n-1)*evaluationSize);
        };
        field.onkeydown=event=>{if(event.key==="Enter"){event.preventDefault();jump()}};
        box.querySelector("#evalGo").onclick=jump;
      }
      const heading=box.querySelector("#evalHeading");
      heading.focus({preventScroll:true});
      heading.scrollIntoView({block:"start"});
    }catch(error){
      if(!active()||error?.abandoned)return;
      const reason=error.status===429?"The library is busy. Retry after the current work finishes.":
        error.status===403||error.status===401||error.status===404?"Access to these runs is no longer available.":
        "The complete comparison could not be verified. Check the two saved runs and their settings.";
      box.innerHTML='<p role="alert" class="notice" tabindex="-1">'+reason+'</p>'+button("evalRetry","Retry comparison");
      box.querySelector("#evalRetry").onclick=()=>page(offset);
      box.querySelector("p").focus();
    }finally{if(active())box.removeAttribute("aria-busy")}
  }
  box.querySelector("#findEvaluations").onclick=()=>page(0);
}
