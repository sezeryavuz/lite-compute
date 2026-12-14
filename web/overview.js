// SPDX-License-Identifier: Apache-2.0
"use strict";

// Read the complete saved stream only on request. Charts elsewhere on
// the page cover a single diagnostic page or the first few observations.
function overviewControl(run){
  const kind=run.recipe.method.split("@")[0];
  if(kind!=="ols1"&&!(["linear","hc3"].includes(kind)&&run.membership))return "";
  return '<p>Find the largest residual, high leverage and flagged records across all fitted rows. This reads the saved diagnostics without fitting again.</p>'+
    button("scanFit","Scan all fitted rows")+'<div id="fitOverview"></div>';
}

function residualRanges(blocks,unit){
  const values=blocks.flatMap(b=>[numeric(b.minimum.value),numeric(b.maximum.value)]);
  if(!values.every(Number.isFinite))throw new Error("The diagnostic range is unavailable. Reopen the run.");
  const lo=Math.min(0,...values),hi=Math.max(0,...values);
  const y=v=>126-scaledPosition(v,lo,hi)*102;
  const stride=324/blocks.length, x=i=>18+stride*(i+.5);
  const marks=blocks.map((b,i)=>{
    const bottom=y(numeric(b.minimum.value)),top=y(numeric(b.maximum.value));
    const flag=b.flagged?'<path d="M-4 6h8l-4 7z" fill="var(--accent)"/>':"";
    return '<g transform="translate('+x(i)+' 0)">'+flag+
      '<path d="M0 '+bottom+'V'+top+'" stroke="var(--teal)" stroke-width="3" stroke-linecap="round"/>'+
      '<circle cy="'+bottom+'" r="3" fill="var(--teal)"/>'+
      '<circle cy="'+top+'" r="3" fill="var(--teal)"/></g>';
  }).join("");
  const [a,b]=axisRange(lo,hi);
  return '<figure class="rangePlot"><svg viewBox="0 0 360 145" role="img" '+
    'aria-label="Residual ranges in diagnostic order, in '+esc(unit)+'">'+
    '<rect id="rangeSelection" x="18" width="'+stride+'" y="17" height="117" rx="5" fill="var(--tint)" stroke="var(--teal)"/>'+
    '<path d="M10 '+y(0)+'H350" stroke="currentColor" stroke-dasharray="4 3"/>'+marks+'</svg>'+
    '<figcaption>First to last diagnostic position, left to right. Vertical scale '+esc(a)+' to '+esc(b)+' '+esc(unit)+
    '. Each bar spans the lowest and highest residual in one block. A dot marks overlapping endpoints. The dashed line is zero. A triangle marks a block with flagged rows.</figcaption></figure>';
}

function checkOverview(run,data){
  const n=run.result.counts.used, k=Math.min(24,n);
  const valid=(mark,a,b)=>Number.isSafeInteger(mark?.position)&&mark.position>=a&&mark.position<=b&&
    Number.isSafeInteger(mark.record)&&mark.record>=1&&mark.record<=run.result.counts.total;
  const extreme=(m,a,b)=>valid(m,a,b)&&Number.isSafeInteger(m.ties)&&m.ties>0&&m.ties<=b-a+1&&
    (typeof m.value==="number"||typeof m.value==="string")&&Number.isFinite(numeric(m.value));
  if(data?.run!==run.id||data.version!==run.version||data.method!==run.recipe.method||
    data.sha256!==run.result.hashes.diagnostics||data.count!==n||!Number.isSafeInteger(data.cookRows)||
    data.cookRows<0||data.cookRows>n||!extreme(data.peakResidual,1,n)||!extreme(data.peakLeverage,1,n)||
    !(data.cookRows?extreme(data.peakCook,1,n):data.peakCook===null)||
    !Array.isArray(data.blocks)||data.blocks.length!==k)return false;
  let flags=0;
  for(const [i,m] of data.blocks.entries()){
    const a=Math.floor(i*n/k)+1,b=Math.floor((i+1)*n/k);
    if(m?.first!==a||m.last!==b||!extreme(m.minimum,a,b)||!extreme(m.maximum,a,b)||
      !Number.isSafeInteger(m.flagged)||m.flagged<0||m.flagged>b-a+1||
      !(m.flagged?valid(m.firstFlag,a,b):m.firstFlag===null))return false;
    flags+=m.flagged;
  }
  return flags===data.flagged;
}

function attachDiagnosticOverview(run,openRecord){
  const box=$("#fitOverview");
  if(!box)return;
  const unit=intervalUnit(run.result.estimates.unit)||"1";
  const exact=run.recipe.method==="ols1@1.0.0";
  const showValue=mark=>String(mark.value);
  function mainValue(mark,suffix){
    const raw=showValue(mark);
    let short=raw.endsWith("/1")?raw.slice(0,-2):raw;
    if(!exact||short.length>13)short=fmt(raw);
    const rounded=short!==raw&&short+"/1"!==raw;
    const display=(rounded?"≈ ":"")+short+(suffix?" "+suffix:"");
    return '<strong>'+esc(display)+'</strong>'+
      (rounded?'<span class="savedNumber">Stored '+esc(raw)+'</span>':"");
  }
  function link(id,label,mark){
    const el=box.querySelector("#"+id);
    if(el.closest(".peakRows"))el.setAttribute("aria-label",label+" · go to record "+mark.record);
    else el.textContent=label+" · record "+mark.record;
    const field={peakHat:"leverage",peakDistance:"cook",jumpFlag:"influential"}[id]||"residual";
    bind("#"+id,()=>diagnosticPage(run,mark.position-1,{...mark,field,origin:el},openRecord));
  }
  function display(d){
    const peaks=[
      ["peakError","Residual of greatest magnitude",d.peakResidual,unit],
      ["peakHat","Highest leverage",d.peakLeverage,""],
      ...d.peakCook?[["peakDistance","Largest Cook’s distance",d.peakCook,""]]:[]
    ];
    const fixes=peaks.map(([id,title,m,suffix])=>'<div><h4>'+title+'</h4>'+
      mainValue(m,suffix)+
      '<p>Position '+m.position+(m.ties===1?"":" · first of "+m.ties+" tied")+'</p>'+
      button(id,"Go to record "+m.record)+'</div>').join("");
    const start=Math.max(0,d.blocks.findIndex(b=>b.flagged>0));
    box.innerHTML='<section class="fitSummary"><h2 id="fitSummaryHeading" tabindex="-1">All '+d.count.toLocaleString("en")+' fitted rows</h2>'+
      '<p><b>'+d.flagged.toLocaleString("en")+' flagged for review.</b> '+(exact?
      "Flags mark leverage above 4 divided by the number of fitted rows. The exact line has no Cook’s distance.":
      "Flags mark leverage above twice its mean or Cook’s distance above 4 divided by the number of fitted rows. Cook’s distance is defined for "+d.cookRows.toLocaleString("en")+" rows.")+
      ' Review the measurements and design before considering an exclusion.</p>'+
      '<div class="peakRows">'+fixes+'</div>'+
      '<p>The largest residual keeps its sign. Ties use the original precision. The saved fit is unchanged.</p>'+
      '<div class="fields fitRange"><div><h3>Residual range by position</h3>'+residualRanges(d.blocks,unit)+'</div>'+
      '<div><label>Diagnostic block <span id="blockLabel"></span>'+
      '<input id="rangeBlock" type="range" min="1" max="'+d.blocks.length+'" value="'+(start+1)+'" aria-label="Diagnostic block"></label>'+
      '<div id="blockView" aria-live="polite"></div></div></div></section>';
    for(const [id,title,mark] of peaks)link(id,title,mark);
    const picker=$("#rangeBlock");
    function choose(){
      const i=Number(picker.value)-1,b=d.blocks[i];
      const caption=picker.value+" of "+d.blocks.length+" · positions "+b.first+"–"+b.last;
      $("#blockLabel").textContent=caption;
      picker.setAttribute("aria-valuetext",caption+" · "+b.flagged+" flagged");
      $("#rangeSelection").setAttribute("x",String(18+324*i/d.blocks.length));
      const line=(label,point)=>[label,showValue(point),point.position,point.record,point.ties];
      $("#blockView").innerHTML=responsiveTable("Residual bounds",
        ["Residual","Value ("+unit+")","Position","Record","Ties"],[line("Lowest",b.minimum),line("Highest",b.maximum)])+
        '<p>'+b.flagged+' flagged in this block.</p><div class="actions">'+
        (b.firstFlag?button("jumpFlag","First flag"):"")+button("jumpLow","Lowest residual")+
        (b.maximum.position!==b.minimum.position?button("jumpHigh","Highest residual"):"")+'</div>';
      if(b.firstFlag)link("jumpFlag","First flag",b.firstFlag);
      link("jumpLow",b.maximum.position===b.minimum.position?"Residual":"Lowest residual",b.minimum);
      if(b.maximum.position!==b.minimum.position)link("jumpHigh","Highest residual",b.maximum);
    }
    picker.oninput=choose;
    choose();
    $("#fitSummaryHeading").focus();
  }
  bind("#scanFit",async()=>{
    box.innerHTML='<p role="status">Checking all fitted rows against the saved selection…</p>';
    const rows=$("#diagnosticRows");
    rows.request=null;
    rows.replaceChildren();
    try{
      const d=await get("/runs/"+run.id+"/diagnostics/overview");
      if(!box.isConnected)return;
      if(!checkOverview(run,d))throw new Error("The overview does not match the saved run. Reopen the result.");
      display(d);
    }catch(err){
      if(!box.isConnected)return;
      box.replaceChildren();
      const notice=document.createElement("p");
      notice.className="notice";
      notice.setAttribute("role","alert");
      notice.textContent=err.message||"The complete diagnostic overview is unavailable.";
      box.append(notice);
    }
  });
}
