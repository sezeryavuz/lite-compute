// SPDX-License-Identifier: Apache-2.0
"use strict";

function clearFields(){
  for(const id of ["#secret","#grantToken","#contact","#term","#recordNumber"]){
    const element=$(id);
    if(element) element.value="";
  }
}
window.addEventListener("pagehide",clearFields);

function ownerSection(name,html){
  const sections=[["providersTab","Providers",settings],["storageTab","Storage",showStorage],
    ["clientsTab","Clients",showClients]];
  show(heading("Owner settings",name)+'<nav aria-label="Settings">'+
    sections.map(([id,title])=>button(id,title)).join("")+"</nav>"+html);
  sections.forEach(([id,title,action])=>{
    bind("#"+id,()=>action());
    if(title===name)$("#"+id).setAttribute("aria-current","page");
  });
}
function humanBytes(value){
  if(value<1024)return value.toLocaleString("en")+" B";
  const i=Math.min(Math.floor(Math.log(value)/Math.log(1024)),3);
  return (value/1024**i).toLocaleString("en",{maximumFractionDigits:2})+[" B"," KiB"," MiB"," GiB"][i];
}
function utcTime(seconds){
  return seconds?new Date(seconds*1000).toISOString().replace("T"," ").slice(0,19)+" UTC":"No record";
}

function storageAlerts(alerts){
  const actions={
    LOW_DISK:"Free space is below the protected reserve. Pause writes and check the volume before restarting.",
    REPLAY_DIFFERENCE:"A saved replay differs. Open its verification report and inspect the first changed layer before relying on it.",
    REPLAY_REFUSED:"Recent replay inputs or checksums did not match. Compare the original files with a trusted receipt.",
    REPEATED_FAILURE:"Two or more jobs failed. Review the attempts and capacity before retrying.",
    BACKUP_OVERDUE:"No current backup recorded within 24 hours. Stop the service and verify a fresh snapshot."
  };
  return alerts.length?'<div class="notice" role="alert"><h2>Needs attention</h2><ul>'+
    alerts.map(code=>'<li>'+esc(actions[code]||code)+'</li>').join("")+'</ul></div>':"";
}

function workActivity(a,hours){
  const rows=a.timings.map(t=>[t.activity,t.count,(t.totalMs/t.count).toFixed(1),t.maxMs]);
  return panel('<h2>Recent work</h2><p>Requests · '+a.requests+' total · '+a.rejected+' rejected<br>'+
    'Background jobs · '+a.workers+' total · '+a.failed+' failed · '+a.cancelled+' cancelled</p>'+
    (rows.length?table(["Work","Count","Mean ms","Max ms"],rows):'<p>No completed work in the current window.</p>')+
    '<p>HTTP timings include retries. A background job is timed separately from the request that submitted it. Queue wait is excluded from job times.</p>'+
    (a.recent.length?'<h3>Latest issues</h3>'+table(["Time","Work","Code","ms"],a.recent.map(e=>[utcTime(e.time),e.activity,e.code,e.elapsedMs]))+
      '<h3>Issue totals</h3>'+table(["Code","Count"],Object.entries(a.codes)):"")+
    '<p>Local memory only · '+a.retained+' of '+a.limit+' events. Entries rotate after '+hours+' h or when the history fills. Restart clears this view. The provider ledger and saved results have separate retention.</p>');
}

async function showStorage(){
  ownerSection("Storage",'<div id="space">Reading local usage…</div>');
  const el=$("#space");
  const s=await get("/storage");
  if(!el.isConnected)return;
  const {usage:x,limits:l,queue:q}=s;
  const pct=100*x.saved/l.saved;
  const categories=[
    ["Originals",x.raw],["Prepared data",x.material],["Run diagnostics",x.detail],["Row membership",x.membership],["Catalogue",x.catalogue],
    ["Drafts",x.drafts],["Unlinked data",x.unreferenced],["Scratch",x.scratch],["Staging",x.staging],
    ["Journal",x.journal],["Cache",x.cache],["App diagnostics",x.diagnostics],
    ["Reserved for writes",x.reserved],["Remaining worker space",x.scratchReserved],["Remaining journal space",x.journalReserved],
    ["Total reserved on disk",x.physical],["Control space on disk",x.control],["Control allowance in quota",x.savedControl],["Protected reserve",l.reserve]
  ];
  el.innerHTML=storageAlerts(s.alerts)+'<div class="split"><div>'+panel(
    '<span class="kicker">'+esc(l.profile)+' profile</span><h2 class="big">'+humanBytes(x.saved)+'</h2>'+
    '<p>Saved of '+humanBytes(l.saved)+' · '+pct.toFixed(2)+'%</p>'+
    '<meter aria-label="Saved capacity" min="0" max="100" low="80" high="95" optimum="40" value="'+Math.min(pct,100)+'"></meter>'+
    (x.warning?'<p class="notice">'+esc(x.warning)+' · Check free space and review permitted exports before removing data.</p>':"")+
    '<p>'+humanBytes(Math.max(0,x.available))+' available for saved data. '+humanBytes(Math.max(0,x.diskAvailable))+' usable on disk after reservations.</p>'+
    '<p>At 80% we warn you. At 95% we reclaim eligible temporary data before writes. Saved versions and results require a separate deletion decision.</p>'+
    '<div class="actions">'+button("cleanup","Preview cleanup",true)+button("refreshSpace","Refresh")+'</div><div id="sweep"></div>')+
    panel('<h2>Recovery</h2><p>Last backup · '+utcTime(s.backup)+'<br>Last restore · '+utcTime(s.restore)+'</p>'+
    (s.recovery?'<h3>Last interrupted work</h3><p>'+utcTime(s.recovery.time)+' · observed at startup</p>'+
      table(["Item","Count"],[["Queued checks and jobs",s.recovery.queued],["Running",s.recovery.running],["Cancellation requested",s.recovery.cancelling],["Uncertain provider requests",s.recovery.requests],["Cleared work directories",s.recovery.scratch],["Interrupted uploads or writes",s.recovery.staged]])+
      '<p>Inspect the current drafts and jobs before retrying. Partial writes have a one-hour grace period.</p>':"")+
    (s.restoreAgeSeconds===null?'':'<p>Last restore was '+Math.floor(s.restoreAgeSeconds/3600)+' full hours ago.</p>')+
    '<p>Stop the service for backups. Verify each snapshot and keep its checksum and current access controls separately.</p>')+
    workActivity(s.activity,l.logHours)+
    '</div><div>'+panel('<h2>What uses space</h2>'+
    table(["Category","Size","Bytes"],categories.map(([label,n])=>[label,humanBytes(n),n]))+
    '<p>Total reserved on disk includes the space still needed for writes, active or queued workers and the journal. Worker slots reuse scratch after cleanup. Control space is separate. Active drafts expire after '+l.draftHours+' h. App diagnostics expire at '+l.logHours+' h or '+s.diagnosticMiB+' MiB. Provider cache is off.</p>'+
    details("Counts, deadlines and admission limits",l))+
    panel('<h2>Activity</h2><p>'+q.active+' active · '+q.queued+' queued · '+q.slotsUsed+' of '+l.slots+' slots in use</p>'+
    table(["Item","Count"],[["Versions",x.versions],["Attempts",x.attempts],["Failed attempts",s.failedAttempts],["Replay differences",s.replayDifferences],["Method mismatches",s.methodMismatches]]))+
    '</div></div>';
  bind("#refreshSpace",showStorage);
  bind("#cleanup",async()=>{
    const target=$("#sweep");
    const {data,tag}=await api("/storage/cleanup/preview","POST");
    if(!target.isConnected)return;
    const rows=Object.entries(data.classes).map(([k,v])=>[k,v.count,humanBytes(v.bytes)]);
    target.innerHTML='<h3>Cleanup preview</h3>'+
      (rows.length?table(["Eligible","Count","Size"],rows):"<p>No eligible items.</p>")+
      '<p>Protected · '+esc(data.protected.join(", "))+'</p>'+
      (rows.length?button("applySweep","Remove listed temporary data"):"");
    if(rows.length)bind("#applySweep",async()=>{
      await post("/storage/cleanup",{revision:data.revision},tag);
      if(target.isConnected)await showStorage();
    });
  });
}

async function deletionReview(d){
  const path="/datasets/"+d.id;
  const {data:r,tag}=await api(path+"/deletion-preview");
  const phrase="delete dataset and dependent records";
  show(heading("Review removal",d.title)+panel(
    '<p class="notice">Deletion is permanent. Dependent runs and prepared versions can span several datasets. Earlier exports and backups are separate copies.</p>'+
    table(["Record type","Count"],Object.entries(r.records))+
    '<p>'+r.objects.count+' unshared objects · '+humanBytes(r.objects.bytes)+'</p>'+
    details("Dataset IDs affected",[r.dataset,...(r.alsoAffects||[])])+
    '<p>To withdraw permission and retain the stored data, choose Withdraw. This also blocks future use of dependent records.</p>'+
    check("consentWithdrawal","I understand that withdrawal cannot be undone here.")+button("withdrawRights","Withdraw")+
    '<h3>Permanent deletion</h3><p>Type <code>'+phrase+'</code> to continue.</p>'+
    field("typedConfirmation","Deletion confirmation")+'<div class="actions">'+button("deleteDataset","Delete permanently")+button("keepDataset","Keep dataset",true)+'</div>'));
  bind("#keepDataset",()=>versions(d));
  bind("#withdrawRights",async()=>{
    if(!$("#consentWithdrawal").checked)throw new Error("Confirm the consequences of withdrawal.");
    await post(path+"/revoke");
    previous=undefined;
    await library();
  });
  bind("#deleteDataset",async()=>{
    if($("#typedConfirmation").value!==phrase)throw new Error("Enter the exact deletion confirmation.");
    await api(path,"DELETE",{revision:r.revision,confirmation:phrase},tag);
    previous=undefined;
    await library();
  });
}

async function showClients(offset=0){
  ownerSection("Clients",'<div id="clients">Reading active grants…</div>');
  const target=$("#clients");
  const {items}=await get("/clients?limit=11&offset="+offset);
  if(!target.isConnected)return;
  target.innerHTML='<div class="split"><div>'+panel('<h2>Temporary access</h2><p>Issue a bearer token to an approved client. It expires at the stated time or on service restart. Creation requires owner sign-in within the last five minutes.</p>'+
    '<p>Start with results only. Each grant expires on restart. Revoke it here before issuing a replacement. Provider access stays separate.</p>'+
    '<form id="grantSearch" class="actions"><label>Find a dataset<input type="search" name="query"></label><button>Find</button></form>'+
    '<div id="grantMatches"></div><div id="grantReview"></div>')+'</div>'+
    panel('<h2>Active grants</h2>'+(items.length?items.slice(0,10).map((item,i)=>
      '<article><h3>Client '+esc(item.id.slice(0,8))+'</h3><p>Expires '+utcTime(item.expires)+'</p>'+
      details("Access and dataset IDs",item)+button("removeClient"+i,"Revoke grant")+'</article>').join(""):"<p>No active grants on this page.</p>")+
    '<div class="actions">'+(offset?button("priorGrants","Previous"):"")+(items.length>10?button("nextGrants","Next"):"")+'</div>')+'</div>';
  if(offset)bind("#priorGrants",()=>showClients(offset-10));
  if(items.length>10)bind("#nextGrants",()=>showClients(offset+10));
  items.slice(0,10).forEach((item,i)=>bind("#removeClient"+i,async()=>{
    await api("/clients/"+item.id,"DELETE");
    await showClients();
  }));
  let search=0;
  const find=async (term,start=0)=>{
    const matches=$("#grantMatches"),request=++search;
    $("#grantReview").replaceChildren();
    matches.textContent="Searching…";
    const {items:list}=await get("/datasets?limit=7&offset="+start+"&q="+encodeURIComponent(term));
    if(!matches.isConnected||request!==search)return;
    matches.innerHTML=(list.length?list.slice(0,6).map((d,i)=>'<p>'+button("pick"+i,d.title+" · "+d.id.slice(0,8))+'</p>').join(""):"<p>No matching datasets.</p>")+
      (start?button("priorDatasets","Previous datasets"):"")+(list.length>6?button("nextDatasets","Next datasets"):"");
    if(start)bind("#priorDatasets",()=>find(term,start-6));
    if(list.length>6)bind("#nextDatasets",()=>find(term,start+6));
    list.slice(0,6).forEach((d,i)=>bind("#pick"+i,()=>reviewGrant(d)));
  };
  bind("#grantSearch",e=>find(e.target.elements.query.value),"submit");
  await find("");
}

function reviewGrant(d){
  const node=$("#grantReview");
  const profiles=[["results","Results only"]];
  if(d.rights.rows){
    profiles.push(["compute","Read rows and compute"],["import","Also import and prepare versions"]);
  }
  const eligible=d.rights.results && d.rights.metadata && d.rights.audience!=="owner";
  node.innerHTML='<h3>'+esc(d.title)+'</h3>'+details("Rights and citation",d.rights)+
    (eligible?'<p>Only share with an authorized recipient within the permitted audience.</p>'+
      select("grantMode","Access",profiles)+
      '<div id="grantScope" aria-live="polite"></div>'+
      '<div id="repeatOption" hidden>'+check("repeatGrant","Authorize recurring use for up to 5 job attempts, including replays.")+'</div>'+
      select("minutes","Minutes until expiry",[[5,5],[10,10],[30,30]])+
      check("approveGrant","I authorize these actions on this dataset within the limits shown.")+
      button("issueGrant","Issue token",true):'<p class="notice">Sharing metadata or results is restricted.</p>');
  if(!eligible)return;
  const approve=$("#approveGrant"),minutes=$("#minutes");
  const mode=$("#grantMode"),repeat=$("#repeatGrant");
  let revision=0;
  function terms(){
    const grants=["methods:read","run:read","export:result"];
    const work=mode.value!=="results",write=mode.value==="import";
    if(work)grants.push("catalog:read","data:read","run:create","run:cancel");
    if(write)grants.push("data:write");
    const recurring=work&&repeat.checked;
    const budget={requests:200,jobs:work?(recurring?5:1):0,uploadBytes:write?65536:0,recurring};
    return {grants,budget};
  }
  function describe(){
    revision++;approve.checked=false;
    $("#repeatOption").hidden=mode.value==="results";
    const {grants,budget}=terms();
    let scope="Read summaries, inspect methods and create receipts for the authorized audience.";
    if(budget.jobs)scope+=" Read all rows and diagnostics. Submit, replay or cancel jobs, including other jobs in this dataset.";
    if(budget.uploadBytes)scope+=" Save original bytes, replace draft reviews and create permanent versions.";
    $("#grantScope").innerHTML='<p>'+esc(scope)+'</p><p>200 requests · '+budget.jobs+' job attempts · '+budget.uploadBytes+' upload bytes · $0 provider spend</p>'+details("Grants",grants);
  }
  mode.onchange=()=>{repeat.checked=false;describe()};
  repeat.onchange=describe;
  describe();
  approve.onchange=()=>revision++;
  minutes.onchange=()=>{revision++;approve.checked=false};
  bind("#issueGrant",async()=>{
    if(!approve.checked)throw new Error("Confirm the permitted actions and limits.");
    const review=revision,expires=Math.floor(Date.now()/1000)+Number(minutes.value)*60;
    const {data:issued}=await api("/clients","POST",{...terms(),datasets:[d.id],expires},null,{settle:true});
    if(!approve.isConnected||!approve.checked||review!==revision){
      issued.token="";
      approve.checked=false;
      try{
        await api("/clients/"+issued.client.id,"DELETE",undefined,null,{settle:true});
      }catch{
        throw new Error("Revocation could not be confirmed. Review active grants in Settings and revoke the pending client.");
      }
      if(approve.isConnected)throw new Error("Approval changed. The pending grant was revoked.");
      return;
    }
    displayToken(issued,d);
  });
}
function displayToken(issued,d){
  show(heading("Issued once","Client "+issued.client.id.slice(0,8))+
    panel('<h2>'+esc(d.title)+' · '+esc(smallID(d.id))+'</h2><p>Dataset <code>'+esc(d.id)+'</code></p><p>Supply this token to the intended client privately. Keep it out of URLs, logs and command histories. It will disappear here after one minute.</p>'+
      label("Temporary token",'<input id="grantToken" readonly type="password" autocomplete="off" spellcheck="false">')+
      '<p>Expires '+utcTime(issued.client.expires)+'</p><div class="actions">'+
      button("revealToken","Reveal token")+button("doneToken","Done",true)+'</div>'));
  const token=$("#grantToken");
  token.value=issued.token;
  issued.token="";
  bind("#revealToken",()=>{
    token.type=token.type==="password"?"text":"password";
    $("#revealToken").textContent=token.type==="text"?"Hide token":"Reveal token";
    token.focus();token.select();
  });
  bind("#doneToken",()=>showClients());
  window.setTimeout(()=>{
    token.value="";
    if(token.isConnected)$("#revealToken").replaceWith("Display expired.");
  },60000);
}
