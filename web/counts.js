// SPDX-License-Identifier: Apache-2.0
"use strict";

// Keep the numerators, denominators and counts frozen. Only index into
// the saved result. Group lookups use real entries, including empty text
// and group names that also happen to be JavaScript property names.
const countPageLength=20;
function countTables(e,r){
  const kind=r.method.split("@")[0],items=[];
  if(kind==="profile"){
    const names=r.columns,units=e.distinctUnits!=null;
    items.push({
      id:"byColumn",name:"Counts by column",rows:names,search:"Find a column ID",
      labels:id=>[id],headers:()=>["Column ID","Present","Missing"],
      cells:id=>[id,e.records-(e.missing[id]??0),e.missing[id]??0]
    });
    if(e.byGroup){
      const choice=names.map((id,i)=>[String(i),id]);
      items.push({
        id:"byGroup",name:"Missing values by group",rows:Object.entries(e.byGroup),
        choice:["Show missing counts for",choice],extra:e.unknownGroup,
        search:"Find a group",labels:([key])=>[key],
        headers:index=>["Group","Records","Complete",...(units?["Distinct units","Repeated","Unknown key"]:[]),
          names[index]+" missing"],
        cells:([group,g],index)=>[reviewText(group),g.records,g.complete,
          ...(units?[g.distinctUnits,g.duplicates,g.unknownUnitKeys]:[]),g.missing[names[index]]??0]
      });
    }
    items.push({
      id:"byPattern",name:"Missing patterns",rows:e.patterns,
      choice:["Find a missing pattern",[["all","All retained patterns"],["complete","Complete records"],
        ...names.map((id,i)=>[String(i),"Missing · "+id])]],
      keep:(p,value)=>value==="all"||(value==="complete"?
        (p.columns?!p.columns.length:!p.mask.includes("1")):
        (p.columns?p.columns.includes(names[value]):p.mask[value]==="1")),
      headers:()=>["Missing together","Records"],
      cells:p=>[(p.columns||names.filter((id,i)=>p.mask[i]==="1")).join(", ")||"No missing columns",p.n]
    });
  }
  if(kind==="frequency"){
    const fraction=value=>value==null?"No denominator":String(value);
    items.push({
      id:"byLevel",name:"Frequencies",rows:e.cells,
      search:r.group?"Find a group or value":"Find a value",
      labels:c=>r.group?[c.group,c.level]:[c.level],
      headers:()=>["Group","Value","Count","Row n","Column n","Row fraction","Column fraction","Total fraction"],
      cells:c=>[reviewText(c.group),reviewText(c.level),c.n,e.rowMargins[c.group],e.columnMargins[c.level],
        ...[c.row,c.column,c.total].map(fraction)]
    });
  }
  if(kind==="chi_square"){
    const cells=e.rows.flatMap((_,i)=>e.columns.map((_,j)=>[i,j]));
    items.push({
      id:"byCell",name:"Observed and expected counts",rows:cells,search:"Find a group or value",
      labels:([i,j])=>[e.rows[i],e.columns[j]],
      headers:()=>["Group","Value","Observed","Expected","Pearson residual","Standardized residual"],
      cells:([i,j])=>[reviewText(e.rows[i]),reviewText(e.columns[j]),e.table[i][j],
        e.expected[i][j],e.pearsonResiduals[i][j],e.standardized[i][j]]
    });
  }
  return items;
}
function countPage(spec,rows,start,chosen){
  const headers=spec.headers(chosen);
  const page=rows.slice(start,start+countPageLength).map(row=>spec.cells(row,chosen));
  const body=page.length?whitespaceNote(page)+responsiveTable(spec.name,headers,page):
    '<p>'+(spec.rows.length?"No matches. Change the display filter.":"No entries in this result.")+'</p>';
  // A missing group is a separate count, never a named category.
  const unknown=spec.extra?'<h4>No group label</h4>'+
    responsiveTable("Unknown group counts",headers,[spec.cells(["Unknown",spec.extra],chosen)]):"";
  return body+unknown;
}
function countStatus(spec,n,start){
  if(!n)return "0 of "+spec.rows.length+" entries";
  const through=Math.min(n,start+countPageLength);
  return (start+1)+"–"+through+" of "+n+(n!==spec.rows.length?" matching entries · "+spec.rows.length+" total":" entries");
}
function countSection(spec){
  const {id,name,rows,search,choice}=spec,large=rows.length>countPageLength;
  const chosen=choice?.[1][0][0];
  let controls=choice?select(id+"Choice",choice[0],choice[1]):"";
  if(large&&search)controls+=label(search,'<input type="text" id="'+id+'Find" autocomplete="off" autocapitalize="off" spellcheck="false">')+
    check(id+"Exact","Match displayed text exactly");
  if(large)controls+='<div class="countNav">'+
    label("Page",'<input id="'+id+'Number" type="number" min="1" max="'+Math.ceil(rows.length/countPageLength)+'" value="1">')+
    button(id+"Go","Go to page")+button(id+"Prev","Previous page")+button(id+"Next","Next page")+'</div>';
  const note=(spec.keep||large)?'<p class="examplesText">Display only. The study, counts and denominators stay fixed.</p>':"";
  return '<section id="'+id+'View" role="group" aria-label="'+name+'"><h3>'+name+'</h3>'+note+controls+
    '<p id="'+id+'Status" role="status">'+countStatus(spec,rows.length,0)+'</p>'+
    '<div id="'+id+'Page">'+countPage(spec,rows,0,chosen)+'</div></section>';
}
function countResults(e,recipe){
  return countTables(e,recipe).map(countSection).join("");
}

function attachCountTables(run){
  const tables=countTables(run.result.estimates,run.recipe);
  for(const spec of tables){
    const el=suffix=>$("#"+spec.id+suffix);
    if(!el("View"))continue;
    const find=el("Find"),exact=el("Exact"),selectColumn=el("Choice"),number=el("Number");
    let rows=spec.rows,offset=0;
    function controls(){
      if(!number)return;
      number.max=String(Math.max(1,Math.ceil(rows.length/countPageLength)));
      number.value=String(1+offset/countPageLength);
      number.disabled=el("Go").disabled=rows.length===0;
      el("Prev").disabled=offset===0;
      el("Next").disabled=offset+countPageLength>=rows.length;
    }
    function render(start,focus=false){
      offset=start;
      controls();
      const body=el("Page");
      body.innerHTML=countPage(spec,rows,offset,selectColumn?.value);
      el("Status").textContent=countStatus(spec,rows.length,start);
      if(focus){
        const table=body.querySelector(".scroll");
        table?.focus({preventScroll:true});
        el("Status").scrollIntoView({block:"start"});
      }
    }
    function filter(){
      const term=find?.value??"";
      const matches=key=>exact?.checked?key===term:key.toLowerCase().includes(term.toLowerCase());
      rows=spec.rows.filter(row=>
        (!spec.keep||spec.keep(row,selectColumn.value))&&
        (!term||spec.labels(row).some(x=>matches(String(reviewText(x))))));
      render(0);
    }
    if(find){
      find.oninput=filter;
      exact.onchange=filter;
    }
    if(selectColumn)selectColumn.onchange=()=>spec.keep?filter():render(offset);
    if(!number)continue;
    const go=()=>{
      const page=number.valueAsNumber;
      if(!Number.isSafeInteger(page)||page<1||page>Number(number.max)){
        el("Status").textContent="Choose a whole page from 1 to "+number.max+". The displayed rows are unchanged.";
        number.focus();
        return;
      }
      render((page-1)*countPageLength,true);
    };
    number.onkeydown=event=>{
      if(event.key==="Enter"){
        event.preventDefault();
        go();
      }
    };
    el("Go").onclick=go;
    el("Prev").onclick=()=>render(offset-countPageLength,true);
    el("Next").onclick=()=>render(offset+countPageLength,true);
    controls();
  }
}
