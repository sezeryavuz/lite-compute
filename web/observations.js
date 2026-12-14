// SPDX-License-Identifier: Apache-2.0
"use strict";

function observationControl(v){
  if(!canRead(v.table.schema.format))return columnarOff;
  return '<details id="inspectRecords"><summary>Explore records and sources</summary>'+
    '<p>Jump to a record in this version. For prepared tables, follow a link to inspect its input records.</p>'+
    '<div id="observationWindow"></div></details>';
}

// Compare the overlap with the immutable preview. The exact CSV sample
// retains source spelling. General samples already use the typed values.
function matchesRecordSample(table,row,exact,lineage){
  const i=row.ordinal-1,saved=table.sample?.[i];
  if(saved===undefined)return true;
  if(!Array.isArray(saved)||saved.length!==row.values.length)return false;
  const clipped=[];
  for(const [j,expected] of saved.entries()){
    const actual=row.values[j];
    if(exact){
      if(expected===""||table.schema.columns[j].nulls?.includes(expected)){
        if(actual!==null)return false;
      }else if(typeof actual!=="string"||decimalIdentity(expected)!==decimalIdentity(actual))return false;
    }else if(typeof expected==="string"&&expected.length>256){
      // Count Unicode code points, just as the materialized reader does.
      const text=Array.from(expected);
      if(text.length>256)clipped.push(j+1);
      if(actual!==text.slice(0,256).join(""))return false;
    }else if(actual!==expected)return false;
  }
  if(canonicalJSON(row.clipped||[])!==canonicalJSON(clipped))return false;
  const spans=table.quality?.sampleSpans;
  if(exact||!spans||lineage==="unavailable")return true;
  const stored=spans[i];
  // A bare list means source lines on import or first-parent ordinals
  // after preparation. Missing reasons and offsets use the object form.
  const origin=Array.isArray(stored)?(lineage==="source"?{span:stored}:{left:stored}):stored;
  const {ordinal,values,clipped:shortened,...links}=row;
  return canonicalJSON(origin)===canonicalJSON(links);
}

// Optional annotations refer to schema positions (missing and clipped)
// or stable column IDs (timestamp offsets), never to the filtered view.
function validRecordNotes(row,columns){
  const {values,missing,clipped,offsets}=row;
  if(missing!==undefined){
    const reasons=["absent","null","blank","sentinel","structural","not_applicable","failed_measurement","left_censored","right_censored"];
    if(!Array.isArray(missing)||!missing.length||missing.length>columns.length||
      !missing.every((m,i)=>studyNumber(m?.column)&&m.column>(i?missing[i-1].column:0)&&values[m.column-1]===null&&
        ["absent","null","blank","sentinel"].includes(m.kind)&&reasons.includes(m.reason)))return false;
  }
  if(clipped!==undefined){
    if(!Array.isArray(clipped)||!clipped.length||clipped.length>columns.length||
      !clipped.every((n,i)=>studyNumber(n)&&n>(i?clipped[i-1]:0)&&typeof values[n-1]==="string"&&
        ["text","id","ordered","category"].includes(columns[n-1].type)&&Array.from(values[n-1]).length===256))return false;
  }
  if(offsets!==undefined){
    if(!offsets||typeof offsets!=="object"||Array.isArray(offsets))return false;
    const ids=new Set(columns.filter((c,i)=>c.type==="timestamp"&&values[i]!==null).map(c=>c.id));
    for(const [key,offset] of Object.entries(offsets)){
      if(!ids.has(key)||typeof offset!=="string"||offset==="-00:00"||
        !/^(Z|[+-]([01]\d|2[0-3]):[0-5]\d)$/.test(offset))return false;
    }
  }
  return true;
}

function validRecordLinks(row,table,inputs,lineage){
  const ordered=(values,cap)=>Array.isArray(values)&&values.length>0&&values.length<=8192&&
    values.every((n,i)=>studyNumber(n)&&n>(i?values[i-1]:0)&&n<=cap);
  if(lineage!=="version-ordinals@1")return row.left===undefined&&row.right===undefined&&row.groups===undefined;
  const steps=table.quality.history;
  if(!row.left&&!row.groups||!Array.isArray(steps))return false;
  if(row.left!==undefined&&!ordered(row.left,steps[0]?.before))return false;
  if(row.right!==undefined){
    const join=steps.find(s=>s.op==="join");
    if(inputs.length!==2||!join||!ordered(row.right,join.maps?.rightUnmatched?.rows??Number.MAX_SAFE_INTEGER))return false;
  }
  if(row.groups===undefined)return true;
  const digest=text=>typeof text==="string"&&/^[a-f0-9]{64}$/.test(text);
  return Array.isArray(row.groups)&&row.groups.length>0&&row.groups.length<=128&&row.groups.every(g=>{
    const step=steps[g?.step-1];
    return step?.op==="group"&&g.step===step.step&&studyNumber(g.first)&&g.first>0&&
      studyNumber(g.count)&&g.count>0&&g.first+g.count-1<=step.before&&digest(g.membership)&&digest(g.keyDigest);
  });
}

// Record numbers are one-based in a frozen version. Offsets are
// zero-based. Never use a reply for a different page to follow a link.
function recordPageMatches(page,v,start,limit){
  const inputs=v.inputs||[],table=v.table,expected=table.rows,exact=table.schema.format==="csv@1.0.0";
  const lineage=inputs.length?(table.quality?.lineage==="version-ordinals@1"?"version-ordinals@1":"unavailable"):"source";
  if(page?.version!==v.id||page.total!==expected||page.offset!==start-1||page.lineage!==lineage||
     !Array.isArray(page.inputs)||!page.inputs.every(studyID)||canonicalJSON(page.inputs)!==canonicalJSON(inputs)||
     !Array.isArray(page.items)||!page.items.length||page.items.length>limit)return false;
  const end=page.offset+page.items.length;
  if(end>expected||page.nextOffset!==(end===expected?undefined:end))return false;
  return page.items.every((row,i)=>{
    if(row?.ordinal!==start+i||!Array.isArray(row.values)||row.values.length!==table.schema.columns.length)return false;
    if(!validRecordNotes(row,table.schema.columns)||!validRecordLinks(row,table,inputs,lineage)||
      !matchesRecordSample(table,row,exact,lineage))return false;
    if(inputs.length)return row.span===undefined;
    const span=row.span;
    return Array.isArray(span)&&span.length===2&&span.every(studyNumber)&&span[0]>0&&span[1]>=span[0]&&
      (!exact||span[0]===row.ordinal+1&&span[0]===span[1]);
  });
}

function matchesPlottedPair(v,run,point,row){
  if(run?.version!==v.id||v.table.schema.format!=="csv@1.0.0"||row.ordinal!==point.record)return false;
  return ["x","y"].every(key=>{
    const index=v.table.schema.columns.findIndex(c=>c.id===run.recipe[key]);
    return index!==-1&&exactMath.valid(point[key])&&row.values[index]===exactMath.print(exactMath.read(point[key]));
  });
}

// Inspect one typed row without another request. Field numbers continue
// to refer to the saved schema when the reader narrows the list.
function fieldReader(v,rows,source,choose){
  const toggle=$("#byField"),area=$("#recordFields");
  const columns=v.table.schema.columns,limit=8;
  const fields=columns.map((c,i)=>{
    const name=reviewText(c.name)+(c.name===c.id?"":" ("+reviewText(c.id)+")");
    return {c,i,name,keys:[name,c.name,c.id,c.unit||""].map(s=>s.toLowerCase())};
  });
  let offset=0;
  function showFields(move=false){
    const query=$("#fieldFind").value.trim().toLowerCase();
    const row=rows[$("#fieldRecord").selectedIndex];
    const found=fields.filter(f=>f.keys.some(s=>s.includes(query)));
    const end=Math.min(offset+limit,found.length);
    const display=found.slice(offset,end).map(({c,i,name})=>{
      const value=row.values[i],missing=row.missing?.find(m=>m.column===i+1);
      let note="—";
      if(missing)note=missing.reason.replaceAll("_"," ")+(missing.kind!==missing.reason?" ("+missing.kind+")":"");
      else if(value===null)note="No reason recorded";
      else if(row.clipped?.includes(i+1))note="Prefix only · 256 characters";
      else if(row.offsets&&Object.hasOwn(row.offsets,c.id))note="Source offset "+row.offsets[c.id];
      return [(i+1)+" · "+name,reviewText(value),c.type,c.unit||"—",note];
    });
    const amount=found.length?(offset+1)+"–"+end+" of "+found.length+(found.length===1?" field":" fields"):"No matching fields";
    $("#fieldRows").innerHTML='<p role="status" tabindex="-1" id="fieldPage">Record '+row.ordinal+" · "+
      esc(source(row))+" · "+amount+'</p>'+
      (display.length?responsiveTable("Typed fields for record "+row.ordinal,
        ["Field","Value","Type","Unit","Notes"],display):"")+
      ((offset||end<found.length)?'<div class="actions pager">'+
        (offset?button("fieldBack","Previous fields"):"")+
        (end<found.length?button("fieldNext","Next fields"):"")+'</div>':"");
    for(const cell of $("#fieldRows").querySelectorAll("td:nth-child(4),td:last-child")){
      if(cell.textContent==="—")cell.classList.add("quietCell");
    }
    turnPage("field",offset,limit,n=>{offset=n;showFields(true)});
    if(move)$("#fieldPage").focus();
  }
  toggle.ontoggle=()=>{
    if(!toggle.isConnected)return;
    area.replaceChildren();
    offset=0;
    if(!toggle.open)return;
    area.innerHTML='<div class="fields">'+select("fieldRecord","Record on this page",rows.map(r=>[r.ordinal,"Record "+r.ordinal]))+
      label("Find by name, ID or unit",'<input type="search" autocomplete="off" spellcheck="false" id="fieldFind">')+'</div>'+
      '<div id="fieldRows"></div>';
    if($("#traceChoice"))$("#fieldRecord").value=$("#traceChoice").value;
    $("#fieldRecord").onchange=()=>{choose($("#fieldRecord").value);showFields()};
    $("#fieldFind").oninput=()=>{offset=0;showFields()};
    showFields();
  };
  return ordinal=>{
    if(toggle.open&&area.children.length){
      $("#fieldRecord").value=ordinal;
      showFields();
    }
  };
}

function attachObservations(version,run=null){
  const box=$("#observationWindow"),toggle=$("#inspectRecords");
  if(!box||!toggle){
    if(run&&$("#membership"))attachMembership(run,version,null);
    return;
  }
  const path=[];
  let request=0,origin=null;
  // Return to the exact control that opened a record. Replacing its
  // underlying page may have removed it while the reader was open.
  const back=()=>{
    if(!origin)return;
    const label=origin.id==="pointSource"?"Return to plotted point":
      origin.id==="memberVisit"?"Return to population list":"Return to diagnostic page";
    const start=box.querySelector("h3,p");
    start.insertAdjacentHTML("afterend",button("returnToStudy",label));
    bind("#returnToStudy",()=>{
      const target=origin;
      toggle.open=false;
      if(target?.isConnected&&!target.disabled&&target.getClientRects().length)target.focus();
      else toggle.querySelector("summary").focus();
    });
  };
  const count=8;
  const draw=async(id,start=1,focus=true,point=null,resume=null)=>{
    if(!Number.isSafeInteger(start)||start<1)throw new Error("Choose a positive record number.");
    const ticket=++request;
    box.innerHTML='<p role="status">Reading this version…</p>';
    let v,page;
    try{
      v=id===version.id?version:await get("/versions/"+id);
      if(v?.id!==id)throw new Error("The source version does not match this request.");
      if(start>v.table.rows)throw new Error("This version ends at record "+v.table.rows+".");
      page=await get("/versions/"+id+"/records?offset="+(start-1)+"&limit="+count);
      if(!box.isConnected||request!==ticket)return;
      if(!recordPageMatches(page,v,start,count)||point&&!matchesPlottedPair(v,run,point,page.items[0]))
        throw new Error("The source page does not match this request. Check the version and replay before interpreting this row.");
    }catch(err){
      if(!box.isConnected||request!==ticket)return;
      box.innerHTML='<p class="notice" role="alert" tabindex="-1">'+esc(err.message)+'</p>'+button("reloadRecords","Return to first record");
      back();
      if(focus)box.querySelector("p").focus();
      bind("#reloadRecords",()=>{path.length=0;return draw(version.id)});
      return;
    }
    const rows=page.items;
    const inputs=page.inputs||[];
    const span=r=>{
      if(r.span){
        const lines=["csv","tsv","csv@1.0.0","jsonl"].includes(v.table.schema.format);
        return (lines?"Line ":"Item ")+r.span[0]+(r.span[1]===r.span[0]?"":"–"+r.span[1]);
      }
      if(page.lineage==="unavailable")return "Earlier mapping unavailable";
      const labels=[];
      if(r.left)labels.push("Input "+r.left.slice(0,5).join(", ")+(r.left.length>5?" …":""));
      if(r.right)labels.push("Lookup "+r.right.slice(0,5).join(", ")+(r.right.length>5?" …":""));
      if(r.groups)labels.push(r.groups.reduce((s,g)=>s+g.count,0)+" group members");
      return labels.join(" · ");
    };
    box.innerHTML='<h3 id="recordHeading" tabindex="-1">Version '+esc(smallID(id))+' · '+start+'–'+
      rows.at(-1).ordinal+' of '+page.total+'</h3>'+
      (path.length?button("backRecord","Back to prepared records"):"")+
      (v.note?'<p>'+esc(v.note)+'</p>':"")+
      '<div class="actions">'+field("recordNumber","First record",start,"number")+button("recordGo","Show records")+'</div>'+
      sourceUnitNote(v.table)+whitespaceNote(rows.map(r=>r.values))+
      '<details id="byField"><summary>Read one record by field</summary><div id="recordFields"></div></details>'+
      table(["Record","Source",...v.table.schema.columns.map(c=>reviewText(c.name)+(c.unit?" ("+c.unit+")":""))],
        rows.map(r=>[r.ordinal,span(r),...r.values.map((value,i)=>r.clipped?.includes(i+1)?reviewText(value)+"…":value===""?"⟨empty text⟩":reviewText(value))]))+
      (rows.some(r=>r.missing?.length)?table(["Record","Field","Missing reason"],rows.flatMap(r=>
        (r.missing||[]).map(m=>[r.ordinal,v.table.schema.columns[m.column-1].name,m.reason.replaceAll("_"," ")]))):"")+
      (rows.some(r=>r.offsets)?table(["Record","Time column","Original offset"],rows.flatMap(r=>
        Object.entries(r.offsets||{}).map(([k,t])=>[r.ordinal,k,t]))):"")+
      (rows.some(r=>r.clipped?.length)?'<p class="notice">Some fields are shortened to 256 characters. Check the original before interpreting these values.</p>':"")+
      '<div class="actions">'+(start>1?button("earlierRecords","Previous records"):"")+
        (page.nextOffset?button("laterRecords","Next records"):"")+'</div>'+
      (inputs.length?'<h3>How records were prepared</h3>'+
        table(["Step","Action","Before","After","Rule"],(v.table.quality.history||[]).map((a,i)=>[i+1,a.op,a.before,a.after,a.unitRule||"See recipe"]))+
        (v.membership?'<details id="stepRecords"><summary>Inspect changes at each step</summary>'+
          '<div id="stepDecisions"></div></details>':"")+
        details("Inputs, recipe and audit",{version:id,inputs,recipe:v.transform,history:v.table.quality.history})+
        (page.lineage==="unavailable"?'<p>Saved before row links were available. Review the input versions and rebuild separately.</p>':
          select("traceChoice","Trace record",rows.map(r=>[r.ordinal,"Record "+r.ordinal]))+
          '<div id="traceLinks"></div>'):"")+
      details("Record locations and clipping",{version:id,records:rows.map(({values,...info})=>info)});
    if($("#stepRecords"))attachChanges(v,(source,ordinal)=>{
      path.push([id,start]);
      return draw(source,ordinal);
    });
    const position=$("#recordNumber");
    position.min="1";
    position.max=String(page.total);
    bind("#recordGo",()=>{
      if(!position.checkValidity()||!position.value)throw new Error("Choose a whole record number from 1 to "+page.total+".");
      return draw(id,Number(position.value));
    });
    if(start>1)bind("#earlierRecords",()=>draw(id,Math.max(1,start-count)));
    if(page.nextOffset)bind("#laterRecords",()=>draw(id,page.nextOffset+1));
    if(path.length)bind("#backRecord",()=>draw(...path.pop()));
    const trace=()=>{
      const r=rows.find(row=>row.ordinal===Number($("#traceChoice").value));
      const targets=[];
      for(const [side,indices] of [r.left,r.right].entries()){
        if(!indices)continue;
        for(const ordinal of indices)targets.push([inputs[side],ordinal,side?"Lookup":"Input"]);
      }
      $("#traceLinks").innerHTML=(r.groups?'<p>Each digest covers ordered record numbers at the indicated step. Rebuild that step to check membership.</p>'+
        details("Group membership digests",r.groups):"")+
        (targets.length?select("followTarget","Source record",targets.map(([versionId,n,role],i)=>
          [i,role+" "+smallID(versionId)+" · record "+n]))+button("followLink","Open source record"):"");
      if(targets.length)bind("#followLink",()=>{
        const [datasetVersion,n]=targets[Number($("#followTarget").value)];
        path.push([id,start,true,null,{row:r.ordinal,target:$("#followTarget").value}]);
        return draw(datasetVersion,n);
      });
    };
    const choice=$("#traceChoice");
    const viewFields=fieldReader(v,rows,span,value=>{
      if(choice){choice.value=value;trace()}
    });
    if(choice){
      choice.onchange=()=>{trace();viewFields(choice.value)};
      if(resume&&rows.some(r=>r.ordinal===resume.row))choice.value=String(resume.row);
      trace();
      if(resume&&choice.value===String(resume.row)&&$("#followTarget")?.options[Number(resume.target)])
        $("#followTarget").value=resume.target;
    }
    back();
    if(focus)$("#recordHeading").focus();
  };
  const openRecord=(ordinal,point=null,from=null)=>{
    path.length=0;
    origin=from;
    toggle.open=true;
    return draw(version.id,ordinal,true,point);
  };
  if(run&&$("#membership"))attachMembership(run,version,openRecord);
  toggle.ontoggle=()=>{
    if(toggle.open&&!box.children.length)draw(version.id,1,false).catch(e=>{if(box.isConnected)notify(e.message)});
    if(!toggle.open){
      request++;
      origin=null;
      path.length=0;
      box.replaceChildren();
    }
  };
  return openRecord;
}

function membershipControl(r,v){
  if(!r.membership&&v.table.schema.format!=="csv@1.0.0")
    return '<p>Recompute to save the complete record lists for this earlier run.</p>';
  return '<details id="membership"><summary>Inspect all population decisions</summary>'+
    '<p>See record numbers in the input version.'+(canRead(v.table.schema.format)?' Select a number to inspect its values and trace the source.':'')+'</p>'+
    select("membershipKind","Record list",[["used","Used in the calculation"],["missing","Selected but incomplete"],
      ["outside","Outside selection"],["selected","All selected"]])+
    '<div id="memberRows"></div></details>';
}

// A preparation step and an analysis can both refer to a frozen
// version. Their record numbers can describe different populations.
function ordinalPageMatches(page,expected,offset,n){
  const {version,kind,total,count,step,sample,excluded}=expected;
  if(!studyID(version)||!studyNumber(total)||!studyNumber(count)||count>total||offset>count||
     page?.version!==version||page.kind!==kind||page.total!==total||page.count!==count||
     page.step!==step||page.offset!==offset||!Array.isArray(page.items)||
     page.items.length!==Math.min(n,count-offset))return false;
  const end=offset+page.items.length;
  if(page.nextOffset!==(end<count?end:undefined))return false;
  return page.items.every((ordinal,i,rows)=>studyNumber(ordinal)&&ordinal>(rows[i-1]||0)&&
    ordinal>=offset+i+1&&ordinal<=total-count+offset+i+1&&
    (!sample||offset+i>=sample.length||ordinal===sample[offset+i])&&!excluded?.has(ordinal));
}

function decisionList(run,version,kind){
  const {selected,total,used}=run.result.counts;
  const outside=run.result.exclusions?.outside||[],missing=run.result.exclusions?.missing||[];
  const count={selected,used,outside:total-selected,missing:selected-used}[kind];
  const examples=kind==="missing"?missing:kind==="outside"?outside:null;
  // Incomplete pairs may be reported in pair order and truncated before
  // sorting. Compare the whole set only when all examples are present.
  const sample=examples?.length===count?examples.slice().sort((a,b)=>a-b):null;
  const excluded=new Set(kind==="outside"?missing:outside);
  if(kind==="used")for(const ordinal of missing)excluded.add(ordinal);
  if(total!==version.table.rows||run.version!==version.id)return {};
  return {version:version.id,total,count,kind,sample,excluded};
}

// Inspect a single ordered list without returning row values on every page.
function ordinalList(box,route,describe,name,go){
  let serial=0;
  const n=20;
  const display=async(offset=0,focus=false)=>{
    const marker=++serial;
    box.innerHTML='<p role="status">Loading records…</p>';
    try{
      const expected=describe();
      const page=await get(route()+"&offset="+offset+"&limit="+n);
      if(marker!==serial||!box.isConnected)return;
      if(!ordinalPageMatches(page,expected,offset,n))
        throw new Error("This list does not match the saved decision. Reopen the version and replay the analysis.");
      const rows=page.items;
      box.innerHTML='<h4 tabindex="-1" id="'+name+'Page">'+
        (rows.length?(offset+1)+"–"+(offset+rows.length)+" of "+page.count+" matching records":"No matching records")+'</h4>'+
        (rows.length?'<p>Record numbers · '+rows.join(", ")+'</p>'+
          (go?'<div class="actions">'+select(name+"Number","Inspect record",rows.map(i=>[i,"Record "+i]))+
            button(name+"Visit","Open record")+'</div>':""):"")+
        pager(name,offset,!!page.nextOffset);
      if(rows.length&&go)bind("#"+name+"Visit",e=>go(Number($("#"+name+"Number").value),e.currentTarget));
      turnPage(name,offset,n,next=>display(next,true));
      if(focus)$("#"+name+"Page").focus();
    }catch(err){
      if(marker===serial&&box.isConnected)box.innerHTML='<p role="alert">'+esc(err.message)+'</p>';
    }
  };
  return {display,clear(){serial++;box.replaceChildren()}};
}

function attachMembership(run,version,go){
  const toggle=$("#membership"),kind=$("#membershipKind"),box=$("#memberRows");
  const list=ordinalList(box,()=>"/runs/"+run.id+"/membership?kind="+encodeURIComponent(kind.value),
    ()=>decisionList(run,version,kind.value),"member",go?(ordinal,from)=>go(ordinal,null,from):null);
  toggle.ontoggle=()=>toggle.open?list.display():list.clear();
  kind.onchange=()=>list.display();
}

function attachChanges(v,go){
  const label={changed:"Changed",moved:"Moved",excluded:"Excluded",unmatched:"No lookup match",rightUnmatched:"Unused lookup"};
  const choices=[];
  for(const h of v.table.quality.history){
    for(const [kind,entry] of Object.entries(h.maps||{})){
      choices.push([h.step+"-"+kind,"Step "+h.step+" · "+h.op+" · "+label[kind]+" ("+entry.count+")"]);
    }
  }
  if(!choices.length)return;
  const area=$("#stepDecisions"),toggle=$("#stepRecords");
  let active;
  const switchList=()=>{
    active?.clear();
    const [step,kind]=$("#stepKind").value.split("-");
    const right=kind==="rightUnmatched";
    const origin=right?v.inputs[1]:step==="1"?v.inputs[0]:null;
    $("#stepBasis").textContent=origin?
      "Record numbers in "+(right?"the lookup":"the first input")+" · "+smallID(origin)+".":
      "Record numbers in the intermediate table just before step "+step+
      ". Rebuild steps 1 through "+(Number(step)-1)+" to inspect those values.";
    const url="/versions/"+v.id+"/changes?step="+step+"&kind="+encodeURIComponent(kind);
    const describe=()=>{
      const h=v.table.quality.history.find(s=>s.step===Number(step));
      const entry=h.maps[kind];
      return {version:v.id,kind,step:h.step,total:entry.rows,count:entry.count,sample:h[kind+"Sample"]};
    };
    active=ordinalList($("#stepRows"),()=>url,describe,"stepSet",origin?n=>go(origin,n):null);
    active.display();
  };
  toggle.ontoggle=()=>{
    if(!toggle.open){
      active?.clear();
      area.replaceChildren();
      return;
    }
    area.innerHTML=select("stepKind","Step and decision",choices)+
      '<p id="stepBasis"></p><div id="stepRows"></div>';
    $("#stepKind").onchange=switchList;
    switchList();
  };
}
