// SPDX-License-Identifier: Apache-2.0
"use strict";

// A job can finish while its history row or cancellation is in flight.
// Its identity, source and submitted choices cannot change.
const jobStates=new Map([
  ["queued","Queued"],["running","Running"],["cancelling","Cancelling"],
  ["cancelled","Cancelled"],["failed","Failed"],["succeeded","Succeeded"]
]);
const jobFinished=state=>["succeeded","cancelled","failed"].includes(state);
const jobMethod=j=>j.recipe?.method??j.method;
function jobEntry(j,d){
  return studyID(j?.id)&&j.dataset===d.id&&studyID(j.version)&&
    studyNumber(j.created)&&j.created<=8640000000000&&jobStates.has(j.state)&&
    typeof jobMethod(j)==="string"&&jobMethod(j).length>0&&
    (j.state==="succeeded"?studyID(j.run):!j.run);
}
function jobDetails(j,d,entry){
  if(!jobEntry(j,d)||!j.recipe||typeof j.recipe.method!=="string"||
     !studyNumber(j.progress)||j.progress>100||jobFinished(j.state)!==(j.progress===100))return false;
  if(!entry)return true;
  if(j.id!==entry.id||j.version!==entry.version||j.created!==entry.created||
     jobMethod(j)!==jobMethod(entry))return false;
  if(jobFinished(entry.state)&&(j.state!==entry.state||(j.run||"")!==(entry.run||"")))return false;
  if(entry.state==="running"&&j.state==="queued"||
     entry.state==="cancelling"&&["running","queued"].includes(j.state))return false;
  return !entry.recipe||(canonicalJSON(j.recipe)===canonicalJSON(entry.recipe)&&
    j.referenceRun===entry.referenceRun&&j.diagnosticDraft===entry.diagnosticDraft&&
    canonicalJSON(j.reference?.hashes)===canonicalJSON(entry.reference?.hashes));
}

async function jobPage(d,offset=0){
  const box=$("#attempts");
  const page=await studyEntries(box,"/jobs?dataset="+d.id+"&limit=6&offset="+offset,
    "Jobs",()=>jobPage(d,offset),({items})=>uniqueEntries(items,6)&&items.every(j=>jobEntry(j,d)));
  if(!page||!box.isConnected)return;
  const rows=page.items.slice(0,5);
  box.innerHTML=(rows.length?rows.map((j,i)=>'<article><h3>'+esc(jobMethod(j))+'</h3>'+
    '<p>'+esc(jobStates.get(j.state))+(j.error?' · '+esc(j.error):'')+
    ' · Version '+esc(smallID(j.version))+' · '+dayStamp(j.created)+'</p>'+
    button("job"+i,"Review job "+smallID(j.id))+'</article>').join(""):"<p>No calculation jobs yet.</p>")+
    pager("jobs",offset,page.items.length>5)+button("reloadJobs","Refresh jobs");
  rows.forEach((j,i)=>bind("#job"+i,()=>reviewJob(d,j)));
  bind("#reloadJobs",()=>jobPage(d,offset));
  turnPage("jobs",offset,5,n=>jobPage(d,n));
}

async function submitJob(path,body,tag,d,v,recipe,{current,referenceRun,reference}={}){
  let j;
  try{
    const reply=await api(path,"POST",body,tag);
    if(current)current();
    j=reply.data;
    if(reply.status!==202||!jobDetails(j,d)||reply.location!=="/api/v1/jobs/"+j.id||
      j.version!==v.id||v.dataset!==d.id||canonicalJSON(j.recipe)!==canonicalJSON(recipe)||
      j.referenceRun!==referenceRun||j.diagnosticDraft!==body.diagnosticDraft||
      canonicalJSON(j.reference?.hashes)!==canonicalJSON(reference?.hashes))
      throw new Error("Unrecognized submission reply.");
  }catch(err){
    if(err.abandoned||err.status>=400&&err.status<500&&err.fault?.code!=="UNCERTAIN")throw err;
    // A broken connection or invalid confirmation can follow a real commit.
    // Remove the submission control to avoid issuing a second operation key.
    show(heading("Check the submission",d.title)+panel(
      "<p>The service may already have saved this request. Inspect jobs before submitting it again.</p>"+
      button("submittedHistory","Study history",true)));
    bind("#submittedHistory",()=>versions(d));
    throw new Error("The submitted job could not be confirmed.");
  }
  return reviewJob(d,j,v);
}

async function reviewJobInput(j,d,version){
  const v=version||await get("/versions/"+j.version);
  if(v?.id!==j.version||v.dataset!==d.id)
    throw new Error("The version does not match this job. Check the study history.");
  return prepare(d,v,structuredClone(j.recipe));
}

async function openJobResult(j,d,version){
  const [run,v]=await Promise.all([get("/runs/"+j.run),version||get("/versions/"+j.version)]);
  if(run?.id!==j.run||run.job!==j.id||run.version!==j.version||run.dataset!==d.id||
    v?.id!==j.version||v.dataset!==d.id||canonicalJSON(run.recipe)!==canonicalJSON(j.recipe)||
    Boolean(run.verification)!==Boolean(j.reference))
    throw new Error("The result does not match this job. Check the study history.");
  return result(run,d,v,Boolean(version));
}

async function reviewJob(d,entry,version=null){
  // Only a newly submitted calculation follows progress automatically.
  // Opening an older job is a single read. No command repeats a submission.
  const live=Boolean(version),path="/jobs/"+entry.id;
  show(heading("Job "+smallID(entry.id),d.title)+panel(
    '<p class="kicker">Version '+esc(smallID(entry.version))+'</p><h2>'+esc(jobMethod(entry))+'</h2>'+
    '<p id="jobs" role="status"><strong id="jobState">Checking…</strong></p>'+
    '<div id="jobNote"></div><div id="jobActions" class="actions"></div>'+
    '<div id="jobRecipe"></div>')+button("jobHistory","Study history"));
  bind("#jobHistory",()=>versions(d));
  const box=$("#jobActions"),status=$("#jobState"),note=$("#jobNote"),review=$("#jobRecipe");
  let record=entry;
  const retry=()=>check(false);
  function render(j){
    status.textContent=jobStates.get(j.state);
    const finished=jobFinished(j.state);
    const action=j.state==="succeeded"?button("openJobRun","Open saved result",true):
      finished?(!j.reference&&selectedMethods.has(jobMethod(j))?button("jobChoices","Review choices"):""):
      (live?"":button("checkJob","Check job",true))+
      (j.state==="cancelling"?"":button("cancel","Cancel job"));
    if(j.state==="failed")note.textContent=j.error?
      j.error.code+" · "+j.error.message+(j.error.column?" Column "+j.error.column+".":"")+
      (j.error.records?.length?" Records "+j.error.records.join(", ")+".":""):
      "Review the original request. No result was saved.";
    else if(j.state==="cancelled")note.textContent="No result was saved for this calculation.";
    else if(j.state==="succeeded")note.textContent="Saved run "+smallID(j.run)+".";
    else if(j.state==="cancelling")note.textContent="Cancellation requested. Check the final status.";
    else note.textContent=live?"You can return through Study history and Inspect jobs.":"Check again to see whether the calculation finished.";
    if(!review.hasChildNodes())review.innerHTML=details("Submitted recipe",j.recipe);
    box.innerHTML=action;
    if($("#checkJob"))bind("#checkJob",retry);
    if($("#cancel"))bind("#cancel",()=>check(true));
    if($("#openJobRun"))bind("#openJobRun",()=>openJobResult(j,d,null));
    if($("#jobChoices"))bind("#jobChoices",()=>reviewJobInput(j,d,version));
  }
  async function check(cancel){
    const current=beginRead(box);
    if(cancel){
      box.replaceChildren();
      status.textContent="Requesting cancellation…";
    }
    let first=true;
    try{
      while(current()){
        const j=cancel&&first?await post(path+"/cancel"):await get(path);
        if(!current())return;
        if(!jobDetails(j,d,record))
          throw new Error("The reply does not match this job. Check the saved status before continuing.");
        if(live&&j.state==="succeeded"){
          box.replaceChildren();
          status.textContent="Opening the saved result…";
          await openJobResult(j,d,version);
          return;
        }
        if(first||record.state!==j.state)render(j);
        record=j;
        if(!live||jobFinished(j.state))return;
        first=false;
        await new Promise(resolve=>setTimeout(resolve,100));
      }
    }catch(err){
      if(!current()||err.abandoned)return;
      status.textContent="Status unavailable";
      note.textContent="Check this job again. This will not submit another calculation.";
      box.innerHTML=button("checkJob","Check job",true);
      bind("#checkJob",retry);
      throw err;
    }
  }
  await retry();
}
