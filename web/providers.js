// SPDX-License-Identifier: Apache-2.0
"use strict";
const zen="/settings/providers/zenodo",online="/providers/zenodo";
const utcStamp=ms=>ms&&Number.isFinite(new Date(ms).getTime())?new Date(ms).toISOString():"—";

function providerMessage(code){
  return ({
    "":"Ready for review",complete:"Completed",
    OPERATOR_OFFLINE:"Operator has disabled public requests",DISCONNECTED:"Connect for this session first",
    COOLDOWN:"The provider paused requests. Check the next release before retrying.",
    CLOCK:"Verify the clock and ledger before sending.",LEDGER:"Check accounting and disk space.",
    UPSTREAM_LIMIT:"A lower provider allowance applies. Check the release time.",
    METADATA_LIMIT:"Wait for metadata capacity or review a lower local setting.",
    TRANSFER_LIMIT:"Wait for file capacity or review a lower local setting.",
    BYTE_LIMIT:"Review file size and the remaining byte allowance.",
    PREFLIGHT_LIMIT:"The required record refresh needs another metadata attempt.",
    SEARCH_LIMIT:"Review page size and the remaining attempts for this search.",
    IN_FLIGHT:"Review concurrency and any pending request.",PACING:"Wait for the next shared start.",
    GLOBAL_RATE:"Wait for global provider capacity.",SEARCH_RATE:"Wait for search capacity.",
    REVIEW_EXPIRED:"An operator must review the current terms and clock.",
    FREE_POLICY:"The zero-fee route needs verification.",
    SYNTHETIC_TEST_ONLY:"Disconnect the test credential to choose public reads.",
    METADATA:"Review the public record, license and eligible file types.",
    SOURCE_CHANGED:"Review the current source version again before transferring.",
    UNAVAILABLE:"Check connectivity before considering a new request.",
    RESPONSE:"The response was unexpected. Review provider compatibility.",
    INTEGRITY:"Check the advertised file type and checksum at the source.",
    FILE_FORMAT:"The reader could not inspect this file. Review the source and its declared format.",
    LENGTH:"Verify the current file size and version.",
    RIGHTS:"Review processing, storage and acquisition rights.",
    INTERRUPTED:"Check usage and drafts before deciding whether to retry."
  })[code]||"Review the connection and recorded limits before retrying.";
}

const preferenceNames={paceMs:"Minimum start interval (ms)",concurrent:"Requests in flight",pageSize:"Results per page",
  searchAttempts:"Metadata attempts per search",metadataAttempts24h:"Daily metadata attempts",transfers24h:"Daily transfers",
  bytes24h:"Daily file bytes",cacheMiB:"Cache capacity (MiB)",cacheHours:"Cache lifetime (hours)"};
const poolNames={metadata:"Metadata attempts",transfers:"File attempts",bytes:"File bytes",concurrency:"In flight",
  paceMs:"Pace (ms)",pageSize:"Results per page",searchAttempts:"Per search",cacheMiB:"Cache MiB",cacheHours:"Cache hours"};

const missingUsage="Usage is unknown. Provider requests are blocked until accounting can be verified.";
function publicRequests(p){
  if(!p.usageKnown)return p.connected?'<p>Disconnect to clear this session and its credentials.</p>'+
    button("disconnect","Disconnect")+(p.handle?button("remove","Delete token"):""):"";
  if(!p.connected)return p.allowed?button("connect","Enable for this session",true):
    '<p>Public reads are unavailable under the current policy.</p>';
  return '<p>Session expires · '+utcStamp(p.expires*1000)+'</p>'+
    '<div class="actions">'+button("test","Preview test")+button("disconnect","Disconnect")+'</div>'+
    '<p>Disconnect stops active transfers, removes session credentials and blocks clients from using this connection. Requests already sent still count.</p>'+
    (p.credential?'<p>The synthetic credential authorizes only a simulated test.</p>':
      '<h3>Search public records</h3>'+
      label("Public search words",'<input id="term" autocomplete="off" spellcheck="false" maxlength="160">')+
      '<details><summary>Optional public contact</summary>'+
      '<p>Zenodo can receive a public address in the User-Agent header for this search page. Leave this empty to search anonymously under the same limits.</p>'+
      label("Public contact for this page",'<input type="email" id="contact" maxlength="254" autocomplete="off" spellcheck="false">')+
      check("identify","Include this contact in this search request.")+'</details>'+
      button("find","Preview search",true)+
      '<h3>Open a specific version</h3>'+
      label("Zenodo record number",'<input id="recordNumber" autocomplete="off" inputmode="numeric" maxlength="18">')+
      button("lookup","Preview record"));
}
function budgetFigures(p){
  if(!p.usageKnown)return '<h2>Provider accounting</h2><p class="notice" role="status">'+missingUsage+'</p>'+
    '<p>Local files and studies remain available. Preserve the library and recovery controls. Ask the operator to check the ledger and disk space before reconnecting.</p>'+
    details("Configured limits",{requested:p.requested,operator:p.operator,effective:p.effective});
  const u=p.usage;
  const rows=["metadata","transfers","bytes"].map(k=>{
    const x=p.capacity[k];
    return [poolNames[k],x.used,x.reserved,x.effective,x.remaining,utcStamp(x.nextReleaseMs)];
  });
  const blocked=Object.entries(p.blocked).map(([op,reason])=>[op,providerMessage(reason),utcStamp(p.earliestMs[op])]);
  const windows=[
    ["All requests · minute",u.minute,p.windows.globalMinute,u.minuteReleaseMs],
    ["All requests · hour",u.hour,p.windows.globalHour,u.hourReleaseMs],
    ["Searches · minute",u.searchMinute,p.windows.searchMinute,u.searchReleaseMs]
  ];
  const last=p.lastCode?'<p>Last operation · '+esc(p.lastCode)+' · '+utcStamp(p.lastAt*1000)+'<br>'+esc(providerMessage(p.lastCode))+'</p>':"";
  return '<h2>Rolling 24 hours</h2>'+responsiveTable("Rolling allowances",["Pool","Used","Reserved","Limit","Left","Next release (UTC)"],rows)+
    '<p>'+p.localRemaining.metadata+' of '+p.effective.metadataAttempts24h+' local metadata attempts left. Provider daily allowance unknown.</p>'+
    '<p>'+u.pending+' in flight · '+u.reservedBytes+' bytes reserved · USD 0 payable</p>'+
    (p.transfer?'<p>Last file · '+p.transfer.received+' of '+p.transfer.expected+' bytes received.</p>':"")+
    '<p>Attempts return 24 hours after dispatch. File bytes return 24 hours after the response ends, including partial transfers.</p>'+
    last+responsiveTable("Operation availability",["Operation","Availability","Check again (UTC)"],blocked)+
    '<details><summary>Rate windows</summary>'+
    responsiveTable("Provider rate windows",["Period","Including reserved","Limit","Left","Next release (UTC)"],windows.map(([k,n,l,t])=>[k,n,l,Math.max(0,l-n),utcStamp(t)]))+
    '<p>Shared start interval · '+p.effective.paceMs+' ms. Searches · '+Math.max(p.effective.paceMs,p.windows.searchPaceMs)+' ms.</p>'+
    '<p>Observed upstream balance · '+esc(p.providerRemaining)+' · reset '+utcStamp(u.observed.untilMs)+
    '. A lower observed allowance can delay the next request. Other users on the same IP can also use this capacity.</p></details>'+
    '<details><summary>How limits are applied</summary>'+
    responsiveTable("Effective provider limits",["Pool","Requested","Operator","Effective","Bound by"],Object.entries(p.capacity).map(([k,v])=>[poolNames[k],v.requested,v.operator,v.effective,v.binding]))+
    '<p>Times indicate the next known release. File transfer also needs a metadata check. Each search page uses its original search allowance. Metadata cache off · no retained pages or files.</p></details>'+
    details("Policy, remaining capacity and rate windows",{policy:p.registry,capacity:p.capacity,usage:u,windows:p.windows});
}
function usagePanel(p){
  const fields=Object.entries(p.requested).map(([k,v])=>field("pref-"+k,preferenceNames[k],v,"number")).join("");
  return panel('<div id="budgetFigures">'+budgetFigures(p)+'</div>'+
    '<p id="limitStatus" role="status" tabindex="-1"></p>'+
    '<fieldset id="limitEdits" aria-label="Usage and limits">'+button("refreshBudget","Refresh local usage")+
    '<p id="budgetCheck" role="status"></p>'+
    '<details><summary>Change preferences</summary>'+
    '<p>Stricter limits win. Changing settings retains earlier consumption. Zero disables the corresponding allowance. The minimum interval always applies.</p>'+
    '<div class="fields">'+fields+'</div>'+
    '<div class="actions">'+button("apply","Save limits")+button("reset","Review defaults")+'</div><div id="resetPreview"></div></details></fieldset>');
}

const poolPreferences={metadata:"metadataAttempts24h",transfers:"transfers24h",bytes:"bytes24h",concurrency:"concurrent",
  paceMs:"paceMs",pageSize:"pageSize",searchAttempts:"searchAttempts",cacheMiB:"cacheMiB",cacheHours:"cacheHours"};
function providerStatus(p){
  if(p?.provider!=="zenodo"||p.payable!==0||p.currency!=="USD"||p.persistence!==false||
     p.cache!=="off"||typeof p.revision!=="string"||!/^[a-f0-9]{64}$/.test(p.revision)||
     ![p.simulated,p.connected,p.allowed,p.usageKnown].every(x=>typeof x==="boolean"))return false;
  if(p.connected){
    if(!studyNumber(p.expires)||typeof p.credential!=="boolean"||
       (p.credential?(!p.simulated||!studyID(p.handle)):p.handle!==""))return false;
  }else if(p.handle||p.credential)return false;
  if(![p.requested,p.effective,p.operator].every(a=>
      exactFields(a,Object.keys(preferenceNames))&&Object.values(a).every(studyNumber)))return false;
  const u=p.usage,left=p.localRemaining,caps=p.capacity;
  if(!p.usageKnown)return !p.allowed&&[u,left,caps,p.earliestMs].every(v=>exactFields(v,[]));
  if(!consistentCapacity(caps)||!Object.entries(poolPreferences).every(([pool,k])=>
    ["requested","operator","effective"].every(name=>caps[pool][name]===p[name][k])))return false;
  if(!exactFields(left,["metadata","files","bytes"])||!u||
    ![u.pending,u.reservedBytes,u.pendingFiles,u.metadata,u.transfers,u.bytes].every(studyNumber)||
    u.pendingFiles>u.pending||u.pending!==caps.concurrency.reserved||
    u.pendingFiles!==caps.transfers.reserved||u.reservedBytes!==caps.bytes.reserved||
    u.pending-u.pendingFiles!==caps.metadata.reserved||!u.observed||!p.windows||!p.blocked||!p.earliestMs)return false;
  if(p.transfer&&(!studyNumber(p.transfer.received)||!studyNumber(p.transfer.expected)||
     p.transfer.received>p.transfer.expected))return false;
  return ["metadata","transfers","bytes"].every(k=>u[k]===caps[k].used+caps[k].reserved&&
    left[k==="transfers"?"files":k]===caps[k].remaining);
}

// If a local status read is incomplete, do not keep an earlier confirmation
// or interpolate its fields. Recovery uses only fixed local endpoints.
function invalidSettings(el){
  el.innerHTML=panel('<p class="notice" role="alert">Check the local provider settings. The usage or connection details could not be verified. No public request is available.</p>'+
    '<div class="actions">'+button("refreshBudget","Refresh local usage")+button("disconnect","Disconnect")+'</div>');
  bind("#refreshBudget",()=>settings());
  bind("#disconnect",async()=>{
    await post(zen+"/disconnect");
    if(el.isConnected)await settings();
  });
}

async function settings(receipt=null){
  ownerSection("Providers",'<div id="providers">Reading local settings…</div>');
  const el=$("#providers");
  const {data:p,tag}=await api("/settings/providers");
  if(!el.isConnected)return;
  if(!providerStatus(p)||tag!==JSON.stringify(p.revision))return invalidSettings(el);
  el.innerHTML='<div class="split"><div>'+panel('<span class="kicker">'+(p.simulated?"Local simulation":"Public guest reads")+'</span><h2>Zenodo</h2>'+
    '<p>'+(p.connected?"Connected for this session":"Local only")+' · USD 0 provider fees · '+esc(providerMessage(p.reason))+'</p>'+
    (p.simulated?'<p>All requests stay in the local fixture. Enter synthetic values only.</p>':
      '<p>Only explicit tests, public search words, record IDs and approved file requests can leave this installation. Zenodo sees the IP address and product name. Use only for permitted non-military purposes.</p>')+
    '<p>Policy reviewed '+esc(p.reviewed)+' · '+esc(p.profile)+'. Check file rights separately. No account or key is needed for a public read.</p>'+
    publicRequests(p)+'<div id="confirmRemote"></div>')+
    (p.simulated&&p.usageKnown?panel('<h2>Synthetic credential test</h2><p>Use a generated fake value only, with 16 to 512 visible ASCII characters and no spaces. Host operators can observe process memory. Session storage expires on sign-out or restart. Disconnect locally and revoke real grants separately at the provider.</p>'+
      '<p>'+(p.credential?"Configured · masked":"No credential stored")+'</p>'+
      label("Synthetic token",'<input type="password" id="secret" autocomplete="off" spellcheck="false" minlength="16" maxlength="512">')+
      '<div class="actions">'+button("credential",p.credential?"Replace token":"Add fake token")+
        (p.credential?button("remove","Delete token"):"")+button("cancelEntry","Clear entry")+'</div>'):"")+
    '</div><div>'+usagePanel(p)+'</div></div><div id="hits"></div>';
  const remote=$("#confirmRemote");
  remote.dataset.revision=p.revision;
  remote.dataset.destination=p.simulated?"local fixture":"zenodo.org";
  remote.dataset.access=p.credential?"synthetic session token":"anonymous";
  const refresh=async action=>{await action;if(el.isConnected)await settings()};
  el.addEventListener("input",discardRemote);
  el.addEventListener("change",discardRemote);
  if($("#connect"))bind("#connect",()=>refresh(post(zen+"/connect",{confirm:true})));
  if(p.connected){
    bind("#disconnect",()=>refresh(post(zen+"/disconnect")));
    if($("#test"))bind("#test",()=>previewRemote({operation:"test"}));
    if($("#find")){
      bind("#find",()=>{
        const action={operation:"search",term:inputText("term"),page:1,size:p.effective.pageSize};
        const value=inputText("contact"),identify=$("#identify").checked;
        $("#contact").value="";
        $("#identify").checked=false;
        if(Boolean(value)!==identify)throw new Error("Enter and approve the public contact together, or leave both blank.");
        if(identify)Object.assign(action,{identify,contact:value});
        return previewRemote(action);
      });
      bind("#lookup",()=>previewRemote({operation:"lookup",recordId:inputText("recordNumber")}));
    }
  }
  if(p.simulated&&p.usageKnown){
    bind("#cancelEntry",()=>{$("#secret").value="";$("#secret").focus()});
    bind("#credential",async()=>{
      const input=$("#secret"),secret=input.value;input.value="";
      await refresh(api(zen+"/credentials"+(p.handle?"/"+p.handle:""),p.handle?"PUT":"POST",{secret}));
    });
  }
  if(p.handle)bind("#remove",()=>refresh(api(zen+"/credentials/"+p.handle,"DELETE")));
  const edits=$("#limitEdits"),review=$("#resetPreview"),message=$("#limitStatus");
  const clearReview=()=>{review.replaceChildren();message.textContent=""};
  edits.addEventListener("input",clearReview);
  // A pending answer can replace this panel. Keep all related controls
  // together until the same panel is ready or the owner leaves it.
  const editing=action=>async()=>{
    if(edits.disabled)return;
    edits.disabled=true;
    try{await action()}finally{edits.disabled=false}
  };
  const commitLimits=async(action,notice)=>{
    clearReview();
    const saved=await action;
    if(el.isConnected)await settings({tag:saved.tag,notice});
  };
  bind("#refreshBudget",editing(async()=>{
    const {data:q,tag:revision}=await api("/settings/providers");
    if(!el.isConnected)return;
    if(!providerStatus(q)||revision!==JSON.stringify(q.revision))return invalidSettings(el);
    // Keep a pending review available while checking local capacity.
    if(q.revision!==p.revision||q.usageKnown!==p.usageKnown){await settings();return}
    $("#budgetFigures").innerHTML=budgetFigures(q);
    $("#budgetCheck").textContent=!q.usageKnown?missingUsage:q.localRemaining.metadata+" metadata attempts, "+q.localRemaining.files+" transfers and "+humanBytes(q.localRemaining.bytes)+" remaining. "+q.usage.pending+" in flight.";
  }));
  bind("#apply",editing(async()=>{
    const prefs={};
    for(const k of Object.keys(p.requested)){
      const v=inputText("pref-"+k);
      if(!/^[0-9]+$/.test(v)||!Number.isSafeInteger(Number(v)))throw new Error("Use a whole nonnegative number for "+preferenceNames[k]+".");
      prefs[k]=Number(v);
    }
    await commitLimits(api(zen+"/limits","PUT",prefs,tag),"Limits saved. Previous usage still counts.");
  }));
  bind("#reset",editing(async()=>{
    clearReview();
    const preview=await api(zen+"/reset","POST");
    if(!el.isConnected)return;
    if(!tag||preview.tag!==tag)throw new Error("Settings changed. Refresh local usage before reviewing defaults.");
    review.innerHTML='<p tabindex="-1">Resetting disconnects the provider and discards any session credential. Recorded usage and saved research stay in place.</p>'+
      details("Defaults and consequences",preview.data)+button("resetYes","Reset and disconnect");
    review.querySelector("p").focus();
    bind("#resetYes",editing(()=>commitLimits(api(zen+"/reset","POST",{},preview.tag),
      "Defaults restored and provider disconnected. Previous usage still counts.")));
  }));
  if(receipt){
    message.textContent=tag&&receipt.tag===tag?receipt.notice:
      "Settings changed again. Review the current limits.";
    message.focus();
  }
  return el;
}

function showPublicRecords(records,searchId,headingText,next){
  const target=$("#hits");
  target.innerHTML=panel('<h2 tabindex="-1">'+esc(headingText)+'</h2>'+
    (records.length?records.map((v,i)=>'<article><h3>'+esc(v.title)+'</h3><p>Record '+esc(v.recordId)+' · '+esc(v.versionDoi)+' · '+esc(v.license)+'</p>'+
      details("Version, sizes and checksums",v)+
      '<div class="actions">'+(searchId?button("lookup"+i,"Preview version "+v.recordId):"")+
      (hasColumnar()?v.files.map((f,j)=>button("hit-"+i+"-"+j,"Review "+f.key+" · "+humanBytes(f.size))).join(""):'<p>File transfers need the columnar component. You can still inspect the metadata above.</p>')+'</div></article>').join(""):
      '<p>No eligible public files on this page.</p>')+
    (next?button("next","Review next page"):""));
  records.forEach((v,i)=>{
    if(searchId)bind("#lookup"+i,()=>previewRemote({operation:"lookup",recordId:v.recordId,searchId}));
    if(hasColumnar())v.files.forEach((f,j)=>bind("#hit-"+i+"-"+j,()=>reviewFile(v,f,searchId)));
  });
  if(next)bind("#next",()=>previewRemote(next));
  target.querySelector("h2").focus();
}

// A slow destination save and a new preview share this panel. Only the
// last choice may present a confirmation, even if a save has completed.
function discardRemote(){
  const target=$("#confirmRemote");
  const current=beginRead(target);
  target.replaceChildren();
  return current;
}

// Check the arithmetic in the same snapshot that supplies the review.
// Settings may have refreshed since the preview was requested.
function consistentCapacity(caps){
  const upper={metadata:40,transfers:2,bytes:128*2**20,concurrency:1,pageSize:10,searchAttempts:4,cacheMiB:0,cacheHours:6};
  if(!exactFields(caps,Object.keys(poolNames)))return false;
  const base=["requested","operator","effective","binding"];
  const fields=[...base,"used","reserved","remaining","nextReleaseMs"];
  return Object.entries(caps).every(([key,value])=>{
    const pace=key==="paceMs",cache=key==="cacheMiB"||key==="cacheHours";
    if(!exactFields(value,pace?base:fields)||
       !Object.entries(value).every(([k,n])=>k==="binding"||studyNumber(n)))return false;
    const {requested,operator,effective,binding,used,reserved,remaining}=value;
    if(pace)return requested<=86400000&&operator>=1000&&operator<=86400000&&
      effective===Math.max(1250,operator,requested)&&
      binding===(effective<=requested?"requested":effective>operator?"provider":"operator");
    const reason=cache?"cache disabled":key==="searchAttempts"?"per search":operator<requested?"operator":"requested";
    return binding===reason&&operator<=upper[key]&&effective===(cache?0:Math.min(requested,operator))&&
      value.nextReleaseMs<=8640000000000000&&Number.isSafeInteger(used+reserved)&&
      remaining===Math.max(0,effective-used-reserved);
  });
}

function reviewBudget(preview,action){
  const fields=["confirmation","action","contactIncluded","destination","path","access","capacity",
    "earliestMs","metadataAttempts","fileTransfers","deadlineSeconds","expires"];
  if(!consistentCapacity(preview?.capacity))return false;
  const search=preview.capacity.searchAttempts.remaining;
  if(Object.hasOwn(preview,"searchRemaining")){
    if(preview.searchRemaining!==search||action.operation==="test"||
       action.operation==="search"&&action.page===1)return false;
    fields.push("searchRemaining");
  }else if(action.searchId)return false;
  return exactFields(preview,fields)&&studyNumber(preview.earliestMs)&&preview.earliestMs<=8640000000000000&&
    studyNumber(preview.deadlineSeconds)&&preview.deadlineSeconds>0&&preview.deadlineSeconds<=600&&
    studyNumber(preview.expires)&&preview.expires>0&&preview.expires<=8640000000000;
}

function publicFile(file){
  return exactFields(file,["key","size","checksum"])&&typeof file.key==="string"&&
    /^[A-Za-z0-9_][A-Za-z0-9 ._-]{0,199}$/.test(file.key)&&!file.key.includes("..")&&
    Boolean(receiptFormat({fileKey:file.key}))&&studyNumber(file.size)&&file.size>0&&file.size<=128*2**20&&
    typeof file.checksum==="string"&&/^(md5:[a-f0-9]{32}|sha256:[a-f0-9]{64})$/.test(file.checksum);
}

async function reviewedRecord(record){
  if(!exactFields(record,["recordId","versionDoi","title","license","files","metadataDigest"]))return false;
  const {recordId,versionDoi,title,license,files,metadataDigest}=record;
  if(![recordId,versionDoi,title,license,metadataDigest].every(x=>typeof x==="string")||
     !/^[1-9][0-9]{0,17}$/.test(recordId)||!/^10[.][0-9]{4,9}\/[a-zA-Z0-9_.-]{1,128}$/.test(versionDoi)||
     !/^[A-Za-z0-9_][A-Za-z0-9 ._-]{0,199}$/.test(license)||!/^[a-f0-9]{64}$/.test(metadataDigest)||
     !title.trim()||/[@\p{Cc}]/u.test(title)||isolatedSurrogate.test(title)||encoder.encode(title).length>512||
     !Array.isArray(files)||!files.length||files.length>100||!files.every(publicFile)||
     new Set(files.map(file=>file.key)).size!==files.length)return false;
  // The digest field is empty while hashing the exact public projection.
  return metadataDigest===await hash(encoder.encode(canonicalJSON({...record,metadataDigest:""})));
}

async function providerReplyMatches(reply,action){
  const data=reply?.data,budget=data?.budget;
  if(reply?.status!==200||!providerStatus(budget)||!budget.usageKnown||!budget.connected)return false;
  if(action.operation==="test")return exactFields(data,["reachable","credentialVerified","budget"])&&
    data.reachable===true&&data.credentialVerified===false;
  if(action.operation==="lookup")return exactFields(data,["record","budget"])&&
    data.record?.recordId===action.recordId&&reviewedRecord(data.record);
  const fields=["page","searchId","results","budget","providerRemaining","cacheAgeSeconds"];
  if(Object.hasOwn(data,"nextPage")){
    if(data.nextPage!==action.page+1||data.nextPage>100)return false;
    fields.push("nextPage");
  }
  if(action.operation!=="search"||!exactFields(data,fields)||data.providerRemaining!=="unknown"||
     data.cacheAgeSeconds!==0||data.page!==action.page||!studyNumber(data.page)||data.page<1||data.page>100||
     !studyID(data.searchId)||(action.page>1&&action.searchId!==data.searchId)||
     !Array.isArray(data.results)||data.results.length>Math.min(10,action.size)||
     new Set(data.results.map(r=>r?.recordId)).size!==data.results.length)return false;
  return (await Promise.all(data.results.map(reviewedRecord))).every(Boolean);
}

// Compare the projected operation to the owner’s current choice before
// showing any confirmation. The contact itself must never come back.
function reviewMatches(preview,action,panel){
  const intent={...action};
  delete intent.contact;
  const op=intent.operation,base="/api/records";
  let path=base+"/1319069";
  if(op==="search"){
    const q=intent.term.trim().split(/ +/).map(word=>'"'+word+'"').join(" ");
    path=base+"?"+new URLSearchParams({access_right:"open",page:intent.page,q,size:intent.size});
  }else if(op==="file"){
    path=base+"/"+intent.recordId+"/files/"+encodeURIComponent(intent.file.key)+"/content";
  }else if(op==="lookup"){
    path=base+"/"+intent.recordId;
  }else if(op!=="test")return false;
  return reviewBudget(preview,action)&&studyID(preview.confirmation)&&canonicalJSON(preview.action)===canonicalJSON(intent)&&
    preview.path===path&&preview.destination===panel.dataset.destination&&
    preview.access===panel.dataset.access&&preview.contactIncluded===Boolean(action.identify)&&
    preview.metadataAttempts===1&&preview.fileTransfers===(op==="file"?1:0);
}

function transferMatches(reply,action){
  const draft=reply?.data,raw=draft?.raw,file=action.file;
  const origin={recordId:action.recordId,versionDoi:action.versionDoi,fileKey:file.key,
    checksum:file.checksum,metadataDigest:action.metadataDigest};
  // The service checks the provider checksum during transfer. Every
  // stored object must also have a local SHA-256, including MD5 transfers.
  return reply?.status===202&&studyID(draft?.id)&&reply.location==="/api/v1/drafts/"+draft.id&&
    draft.dataset===action.dataset&&!draft.parent&&studyID(raw?.id)&&raw.bytes===file.size&&
    typeof raw.sha256==="string"&&/^[a-f0-9]{64}$/.test(raw.sha256)&&
    (file.checksum==="sha256:"+raw.sha256||/^md5:[a-f0-9]{32}$/.test(file.checksum))&&
    canonicalJSON(draft.origin)===canonicalJSON(origin);
}

function unconfirmedProviderWrite(err){
  return !err.status||err.status>=500||err.fault?.code==="UNCERTAIN";
}

async function previewRemote(action,dataset){
  const op=action.operation,testing=op==="test",file=op==="file";
  const current=discardRemote();
  const target=$("#confirmRemote");
  const panel=document.createElement("section");
  panel.setAttribute("aria-label","Review before sending");
  target.replaceChildren(panel);
  let preview;
  try{
    preview=await post(testing?zen+"/tests/preview":online+"/previews",action);
  }catch(err){
    if(!current())return;
    throw err;
  }
  if(!current())return;
  if(!reviewMatches(preview,action,target)){
    panel.remove();
    throw new Error("The preview does not match this request. Review the connection and try again.");
  }
  const {confirmation,...safe}=preview;
  const caps=preview.capacity,bytes=action.file?.size;
  panel.innerHTML='<h3>Review before sending</h3>'+
    '<p>'+esc(preview.destination)+' · '+esc(preview.access)+' · USD 0</p>'+
    '<p>'+preview.metadataAttempts+' metadata attempt · '+preview.fileTransfers+(file?' transfer':' transfers')+
    (file?' · '+humanBytes(bytes)+' if the record still matches':'')+
    '. Includes a fresh record check for every file.</p>'+
    (preview.contactIncluded?'<p class="notice">This page includes the public contact you approved. It will be sent in the product header.</p>':'')+
    '<p>Remaining now · '+caps.metadata.remaining+' metadata attempts · '+caps.transfers.remaining+' transfers · '+humanBytes(caps.bytes.remaining)+
    (preview.searchRemaining!==undefined?' · '+preview.searchRemaining+(preview.searchRemaining===1?' attempt':' attempts')+' for this search':'')+'</p>'+
    (preview.earliestMs?'<p>Check again at '+utcStamp(preview.earliestMs)+'</p>':'')+
    '<p>Deadline · '+preview.deadlineSeconds+' seconds. Review expires '+utcStamp(preview.expires*1000)+'.</p>'+
    '<p>Outbound path</p><code>'+esc(preview.path)+'</code>'+details("Operation and budget",safe)+
    '<div class="actions">'+button("send","Confirm "+op,true)+button("discardPreview","Cancel review")+'</div>';
  $("#send").focus();
  bind("#discardPreview",()=>panel.remove());
  bind("#send",async()=>{
    $("#discardPreview").remove();
    if(file){
      panel.insertAdjacentHTML("beforeend",button("progress","Check progress")+'<p id="transferStatus" role="status"></p>');
      bind("#progress",async()=>{
        const p=await get("/settings/providers");
        if(panel.isConnected)$("#transferStatus").textContent=p.transfer?.active?p.transfer.received+" of "+p.transfer.expected+" bytes received.":"Checking version and rights.";
      });
    }
    const path=testing?zen+"/tests":op==="search"?online+"/searches":file?"/datasets/"+action.dataset+"/fetches":online+"/records/"+action.recordId;
    let response;
    try{
      const reply=op==="lookup"?await api(path,"GET",undefined,null,{lookup:{confirmation,searchId:action.searchId}}):
        await api(path,"POST",{...action,confirmation});
      if(file&&!transferMatches(reply,action))throw new Error("File receipt unavailable.");
      if(!file&&!(await providerReplyMatches(reply,action)))
        throw new Error("The reply does not match the confirmed operation. Check usage before retrying.");
      response=reply.data;
    }catch(err){
      if(!panel.isConnected)return;
      if(file&&unconfirmedProviderWrite(err)){
        show(heading("Review the transfer",dataset.title)+
          '<section class="panel"><p>The request may have completed. A saved draft can be inspected without a new transfer.</p>'+
          button("transferHistory","Study history",true)+'</section>');
        bind("#transferHistory",()=>versions(dataset));
        throw new Error("Check the saved drafts before requesting another file.");
      }
      await settings();
      throw err;
    }finally{
      if(action.contact)delete action.contact;
    }
    if(!panel.isConnected)return;
    if(file){
      await inspectDraft(dataset,response,action.file.key.split(".").pop());
      return;
    }
    const view=await settings();
    if(!view?.isConnected)return;
    const current=$("#confirmRemote").dataset;
    if(response.budget.revision!==target.dataset.revision||current.revision!==target.dataset.revision||
       current.destination!==target.dataset.destination||current.access!==target.dataset.access||
       response.budget.simulated!==(current.destination==="local fixture"))
      throw new Error("Settings changed. Check local usage before making a new request.");
    if(testing){
      $("#hits").innerHTML='<section class="panel"><h2 tabindex="-1">Reachable</h2><p>A public response does not verify a credential.</p></section>';
      $("#hits h2").focus();
    }else if(op==="search"){
      const next=response.nextPage?{operation:"search",term:action.term,size:action.size,page:response.nextPage,searchId:response.searchId}:null;
      showPublicRecords(response.results,response.searchId,"Page "+response.page,next);
    }else showPublicRecords([response.record],"","Selected version");
  });
}

function reviewFile(rec,file,searchId){
  const target=$("#hits");
  discardRemote();
  const rights={citation:rec.versionDoi,source:"Zenodo",version:rec.versionDoi,persistentId:rec.versionDoi,license:rec.license};
  target.innerHTML=panel('<h2 tabindex="-1">'+esc(file.key)+'</h2>'+
    '<p>Record '+esc(rec.recordId)+' · '+esc(rec.versionDoi)+' · '+esc(file.size)+' bytes</p>'+
    '<p>Provider checksum</p><code>'+esc(file.checksum)+'</code>'+details("Version and integrity",rec)+
    field("sourceTitle","Local dataset title",rec.title)+provenance(rights)+
    check("agree","I reviewed the terms and authorize acquiring this file from Zenodo.")+
    '<p>Save a new local destination and review the request. The download needs a separate confirmation.</p>'+
    button("acquire","Save rights and preview transfer")+'<p id="destination" role="status"></p>');
  for(const name of ["source","persistentId","edition","license"])$("#"+name).readOnly=true;
  target.querySelector("h2").focus();
  const form=target.querySelector("section"),consent=$("#confirm"),agreement=$("#agree");
  const message=$("#destination"),acquire=$("#acquire");
  function revised(event){
    if(event.target===consent||event.target===agreement)return;
    consent.checked=agreement.checked=false;
  }
  form.addEventListener("input",revised);
  form.addEventListener("change",revised);
  let d;
  bind("#acquire",async()=>{
    if(!$("#agree").checked)throw new Error("Review the rights for this file.");
    if(!d){
      const title=inputText("sourceTitle");
      if(!title||encoder.encode(title).length>256)throw new Error("Enter a local title up to 256 UTF-8 bytes.");
      const reviewed={...readRights(),fetch:true};
      const current=discardRemote();
      const fields=form.querySelectorAll("input");
      fields.forEach(el=>el.disabled=true);
      message.textContent="Saving the local destination…";
      try{
        const reply=await api("/datasets","POST",{title,rights:reviewed});
        if(reply.status!==201||!studyID(reply.data?.id)||reply.data.title!==title||
           canonicalJSON(reply.data.rights)!==canonicalJSON(reviewed))
          throw new Error("Local destination could not be confirmed.");
        d=reply.data;
      }catch(err){
        if(!form.isConnected)return;
        if(unconfirmedProviderWrite(err)){
          acquire.remove();
          message.textContent="Check Library before creating another destination. No file has been requested.";
          return;
        }
        fields.forEach(el=>el.disabled=false);
        consent.checked=agreement.checked=false;
        message.textContent="";
        if(!current())return;
        throw err;
      }
      if(!form.isConnected)return;
      message.textContent="Saved local destination · "+d.title;
      acquire.textContent="Review transfer again";
      if(!current()){
        message.textContent+=". Choose Review transfer again when ready. No file has been requested.";
        return;
      }
    }
    const action={operation:"file",recordId:rec.recordId,dataset:d.id,file,metadataDigest:rec.metadataDigest,versionDoi:rec.versionDoi};
    if(searchId)action.searchId=searchId;
    await previewRemote(action,d);
  });
}
