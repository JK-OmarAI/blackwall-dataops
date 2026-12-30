'use strict';
const el=id=>document.getElementById(id);
function node(tag,text,cls=''){
 const n=document.createElement(tag); n.textContent=text; n.className=cls;return n
}
let key='',busy=false,timer;
function note(message){
 clearTimeout(timer);el('toast').hidden=false;el('toast').textContent=message;
 timer=setTimeout(()=>el('toast').hidden=true,4200)
}
function dialog(title){
 el('mt').textContent=title;el('body').replaceChildren();
 if(!el('modal').open)el('modal').showModal();
 return el('body')
}
async function run(fn){
 if(busy)return;
 busy=true;
 try{await fn()}catch(e){if(el('modal').open)el('modal').close();note(e.message)}finally{busy=false}
}
async function api(path,body,binary=false){
 const r=await fetch('/api/'+path,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+key,'Content-Type':'application/json'},body:JSON.stringify(body),redirect:'error'});
 if(!r.ok)throw Error((await r.json().catch(()=>({}))).detail||'Service unavailable');
 return binary?r.blob():r.json()
}
async function encoded(file){
 if(file.size>3145728)throw Error('Each file must be under 3 MiB');
 const bytes=new Uint8Array(await file.arrayBuffer());let data='';
 for(let i=0;i<bytes.length;i+=16384)data+=String.fromCharCode(...bytes.subarray(i,i+16384));
 return {name:file.name,content:btoa(data)}
}
el('login').onsubmit=e=>{e.preventDefault();run(async()=>{
 key=el('key').value;el('key').value='';
 await load();await health();setInterval(()=>{if(!document.hidden)health()},15000);el('login').hidden=true;el('desk').hidden=el('lock').hidden=false;
})};
el('lock').onclick=()=>location.reload();
el('close').onclick=()=>el('modal').close();
el('upload').onclick=()=>{if(!busy)el('file').click()};
el('file').onchange=()=>run(async()=>{
 const files=Array.from(el('file').files);el('file').value='';if(!files.length)return;
 const label=el('upload').textContent;
 el('upload').disabled=true;el('upload').textContent='Processing…';
 try{await submit(files)}finally{el('upload').disabled=false;el('upload').textContent=label}
});

const relayStates={
 published:'PostgreSQL · Published', unchanged:'PostgreSQL · Verified',
 unavailable:'PostgreSQL unavailable · Report may be out of date',
 stale:'Stale relay · Verify PostgreSQL before relying on figures',
 pending:'New batch pending · Power BI may show older figures',
 error:'Relay check failed · Check ledger and permissions',
 empty:'Relay waiting for a first batch',unknown:'Relay not verified · Local reports only'
};
async function health(){
 let info;
 try{info=await api('relay')}catch{info={state:'unknown'}}
 const panel=el('relay');
 panel.hidden=false;
 panel.classList.toggle('alert',!['published','unchanged'].includes(info.state));
 const stamp=iso=>iso?new Date(iso).toLocaleString('en-GB'):'—';
 const line='Last verified '+stamp(info.success)+' · Last published '+stamp(info.published);
 const message=relayStates[info.state]||relayStates.unknown;
 if(panel.textContent!==message+line)panel.replaceChildren(node('strong',message),node('span',line))
}
let current;
const money=v=>(v/100).toLocaleString('en-US',{style:'currency',currency:'USD'});
const dims=['region','channel','month'];
const opt=(value,text)=>new Option(text,value);
async function submit(files){
 if(files.length>8||files.reduce((sum,f)=>sum+f.size,0)>8388608)throw Error('Choose up to 8 files totalling 8 MiB');
 const res=await api('import',{expected:current.current||0,files:await Promise.all(files.map(encoded))});
 await load();await health();note(res.replayed?'Batch already current':'Report ready · '+current.orders+' accepted orders')
}
function draw(rows){
 const plot=el('plot');plot.replaceChildren();
 if(!rows.length){plot.append(node('p','No orders match these filters.','empty'));return}
 const width=plot.clientWidth<490?338:638, height=width===338?244:288;
 const svg=(tag,attrs,text='')=>{
   const n=document.createElementNS('http://www.w3.org/2000/svg',tag);
   for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);n.textContent=text;return n
 };
 const chart=svg('svg',{id:'chart',viewBox:'0 0 '+width+' '+height,role:'img','aria-label':'Monthly sales and gross profit in USD'});
 const data=rows.slice(-6);
 const max=Math.max(...data.map(r=>r.sales),1),min=Math.min(...data.map(r=>r.profit),0);
 const y=v=>16+(max-v)/(max-min)*(height-55);
 const ticks=width===338?3:4;
 const left=width===338?63:85;
 const caption=(x,y,label,anchor)=>svg('text',{x,y,'text-anchor':anchor,fill:'#c8cdd9','font-family':'Jet,monospace','font-size':width===338?11:14},label);
 for(let i=0;i<=ticks;i++){
   const v=min+(max-min)*i/ticks;
   chart.append(svg('line',{x1:left,y1:y(v),x2:width-7,y2:y(v),stroke:'#333640'}));
   chart.append(caption(left-10,y(v)+4,(v/100).toLocaleString('en-US',{notation:'compact',maximumFractionDigits:1}),'end'))
 }
 const gap=(width-left-8)/data.length, bw=Math.min(30,gap*.34);
 data.forEach((row,i)=>{
  const x=left+(i+.5)*gap;
  [row.sales,row.profit].forEach((v,j)=>{
   const bar=svg('rect',{x:x+(j?2:-bw-2),y:Math.min(y(v),y(0)),width:bw,height:Math.abs(y(v)-y(0)),fill:j?'#adb9d4':'#ee4856',rx:3});
   bar.append(svg('title',{},row.label+' · '+(j?'Profit ':'Sales ')+money(v)));chart.append(bar)
  });
  chart.append(caption(x,height-12,row.label.slice(2).replace('-','/'),'middle'))
 });
 plot.append(chart);
 if(rows.length>6)plot.append(node('p','Latest six months shown.','soft'));
}
async function load(run=0,filter=false){
 const params=new URLSearchParams({run});
 if(filter)dims.forEach(id=>params.set(id,el(id).value));
 const r=current=await api('dashboard?'+params);
 el('empty').hidden=!!r.id;el('dashboard').hidden=el('download').disabled=!r.id;
 if(!r.id)return;
 el('run').replaceChildren(...r.history.map(h=>opt(h.id,'Batch '+h.id+' · '+h.origin)));
 el('run').value=r.id;
 for(const id of dims){
  el(id).replaceChildren(opt('','All '+id+'s'),...r.choices[id].map(v=>opt(v,v)));
  el(id).value=params.get(id)||''
 }
 const metrics=[['Sales',money(r.sales),'USD · gross sales'],['Gross profit',money(r.profit),'Sales less cost'],['Margin',r.sales?(r.profit/r.sales*100).toFixed(1)+'%':'—','Profit / sales'],['Orders',r.orders,'Unique order IDs']];
 el('kpis').replaceChildren(...metrics.map(([title,value,help])=>{
  const n=node('article','','card');n.append(node('small',title.toUpperCase()),node('strong',value),node('div',help,'soft'));return n
 }));
 draw(r.months);
 const areas=el('regions');areas.replaceChildren();
 if(!r.regions.length)areas.append(node('p','No matching regions.'));
 for(const row of r.regions.sort((a,b)=>b.sales-a.sales)){
   const line=node('div','','line'),part=node('div','','split'),bar=node('progress','','track');
   part.append(node('span',row.label),node('span',money(row.sales),'mono'));
   bar.max=Math.max(r.sales,1);bar.value=row.sales;bar.setAttribute('aria-label',row.label+' share');
   line.append(part,bar);areas.append(line)
 }
 el('checks').replaceChildren();
 for(const [number,title] of [[r.accepted,'Accepted'],[r.duplicates,r.duplicates===1?'Duplicate':'Duplicates'],[r.excluded-r.duplicates,'Invalid rows'],[r.unknown,r.unknown===1?'Row with gaps':'Rows with gaps']]){
   const a=node('div','');a.append(node('b',number),node('span',title,'soft'));el('checks').append(a)
 }
 el('checks').append(node('span','✓ Totals reconciled','ok'));
 el('time').textContent='Batch '+r.id+' · '+r.created+' UTC'
}
el('details').onclick=()=>{
 const box=dialog('Excluded rows');
 box.append(node('p','Showing '+current.errors.length+' of '+current.excluded+' excluded rows. Full details are in Excel.'));
 for(const [file,line,reason] of current.errors){
  const n=node('div','','event');n.append(node('b',reason),node('p',file+' · Row '+line,'mono'));box.append(n)
 }
};
el('reload').onclick=()=>run(async()=>{await load();await health()});
el('reset').onclick=()=>run(()=>load(current.id));
el('run').onchange=()=>run(()=>load(el('run').value));
dims.forEach(id=>el(id).onchange=()=>run(()=>load(current.id,true)));
el('download').onclick=()=>run(async()=>{
 const a=document.createElement('a');a.href=URL.createObjectURL(await api('report/'+current.id,undefined,true));a.download='sales-'+current.id+'.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000);note('Full workbook downloaded')
});
window.addEventListener('resize',()=>{if(current?.id)draw(current.months)});
