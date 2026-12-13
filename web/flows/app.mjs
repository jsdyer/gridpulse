import {seasonHistory,netRatio,fields,finite,hourDays,monthYears,routes,regions,modes,stats,csv} from './model.mjs';

const $=id=>document.getElementById(id);
const text=(id,value)=>$(id).textContent=value;
function el(tag,content){
  const node=document.createElement(tag);
  if(content!=null) node.textContent=content;
  return node;
}
function optionList(id,entries,value){
  $(id).replaceChildren(...entries.map(([k,name])=>new Option(name,k)));
  $(id).value=value;
}
function svg(tag,attrs,parent){
  const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
  for (const [k,v] of Object.entries(attrs)) node.setAttribute(k,v);
  parent.append(node);return node;
}
const compact=n=>n.toLocaleString('en-CA',{maximumFractionDigits:2});
const value=(v,unit)=>finite(v)?(unit==='%' ? (v!==0&&Math.abs(v)<.01?'<0.01':compact(v))+'%' : compact(v)+' '+unit):'Unreported';
const monthName=(stamp,short=false)=>new Date(stamp.slice(0,7)+'-01T12:00Z').toLocaleString('en-CA',{month:short?'short':'long',year:'numeric',timeZone:'UTC'});
const dayName=stamp=>new Date(stamp.slice(0,10)+'T12:00Z').toLocaleString('en-CA',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'});
const clock=stamp=>stamp.slice(11,16)+' UTC'+stamp.slice(16,19);
const when=stamp=>nb?dayName(stamp)+' · '+clock(stamp):monthName(stamp);
const tone=v=>!finite(v)?'gap':v===0?'zero':mode==='generation'?'gen':v>0?'out':'in';
const direction=v=>tone(v)==='out'?'out':tone(v)==='in'?'in':'';
const magnitude=(v,unit)=>finite(v)?[value(Math.abs(v),unit),direction(v)].filter(Boolean).join(' '):'No reading';
const selected=(element,yes)=>element.setAttribute('aria-pressed',String(yes));
const hourlyNames={net:'All five connections',us:'Both US connections',provinces:'All three provinces',...Object.fromEntries(Object.entries(routes).map(([k,r])=>[k,r.name]))};
const names=Object.fromEntries(Object.entries(regions).map(([k,r])=>[k,r[0]]));
const options=new URLSearchParams(location.search);
const sources={nb:'../data/views/nb-hourly.json',monthly:'../data/atlantic/balance.json'};
const saved={}, remember={};
let mode, nb, focus, archive, data, frames, cursor, series, info, timer, limit, urlCSV, token=0;
const choice=()=>nb?hourlyNames:names;
$('axis').value=options.get('axis')==='season'?'season':'year';
$('scale').value=options.get('scale')==='ratio'?'ratio':'energy';
const seasonal=()=>!nb && $('axis').value==='season';
const ratio=()=>!nb && mode!=='generation' && $('scale').value==='ratio';
const unit=()=>nb?'MW':ratio()?'%':'MWh';
const periodKey=stamp=>seasonal()?stamp.slice(5):stamp.slice(0,nb?10:4);
const valueAt=point=>ratio()?netRatio(point,mode):point[mode];
const pickValue=f=>nb?f[focus]:valueAt(f[focus]);
const choiceTitle=()=>choice()[focus];
const shortLabel=stamp=>nb?stamp.slice(11,16):seasonal()?stamp.slice(0,4):monthName(stamp,true);
const previous=()=>cursor?cursor-1:frames.length-1;
const next=()=>(cursor+1)%frames.length;
function pause(){
  clearInterval(timer);timer=null;
  text('play','Play');$('diagram').classList.remove('moving');
}
function start(){
  if(timer)return pause();
  if(cursor===frames.length-1)show(0);
  text('play','Pause');$('diagram').classList.add('moving');
  timer=setInterval(()=>{
    show(next());
    if(cursor===frames.length-1)pause();
  },Number($('speed').value));
}
function jump(index){pause();show(index)}
function choose(key){
  pause();focus=key;$('focus').value=focus;
  buildTimeline();show(cursor);
}
function sourceRefresh(){
  $('axis-options').hidden=nb;
  $('scale-options').hidden=nb || mode==='generation';
  const rows=nb?data.days:seasonal()?seasonHistory(data.years):data.years;
  const periods=[...rows.keys()];
  text('scope',nb?'Connection with NB':'Province or territory');
  text('period',nb?'Day in Atlantic time':seasonal()?'Month':'Year');
  const label=nb?'hour':seasonal()?'year':'month';
  text('prev','◀︎');text('next','▶︎');
  $('prev').setAttribute('aria-label','Previous '+label);
  $('next').setAttribute('aria-label','Next '+label);
  $('diagram').hidden=!nb;$('tiles').hidden=nb;
  text('boardTitle',nb?'NB · MW':mode==='generation'?'Output · GWh':(mode==='us'?'US':'Provinces')+(ratio()?' · % of output':' · GWh'));
  $('legend').replaceChildren();
  for(const [kind,label] of mode==='generation'?[['gen','Generation'],['gap','Missing']]:
      [['out',nb?'Out of NB':'Net out'],['in',nb?'Into NB':'Net in'],['zero','Balanced'],['gap','Missing']]){
    const span=el('span',label);span.className=kind;$('legend').append(span);
  }
  const at=remember[nb?'nb':'monthly']?.stamp||'';
  const validPeriod=rows.has(periodKey(at));
  const spans = [...(nb ? data.days : data.years).values()];
  const first=spans[0][0].stamp, last=spans.at(-1).at(-1).stamp;
  const period=validPeriod?periodKey(at):periodKey(last);
  const wanted=remember[nb?'nb':'monthly']?.focus;
  focus=Object.hasOwn(choice(),wanted)?wanted:(nb?'net':'bc');
  optionList('focus',Object.entries(choice()),focus);
  $('day').hidden=!nb;
  $('window').hidden=nb;
  if(nb){
    $('day').min=periods[0];$('day').max=periods.at(-1);$('day').value=period;
  }else if(seasonal()){
    optionList('window',periods.map(k=>[k,new Date('2001-'+k+'-01T12:00Z').toLocaleString('en-CA',{month:'long',timeZone:'UTC'})]),period);
  }else optionList('window',periods.reverse().map(k=>[k,k]),period);
  archive=rows;
  text('hint',(nb?'Choose a connection or an hourly bar. ':'Select a region or a monthly bar. ')+
    (seasonal()?'Each step moves one year in the selected calendar month. ':'The replay covers one '+(nb?'day':'year')+' at a time. ')+'Available from '+(nb?dayName(first):monthName(first))+' to '+(nb?dayName(last):monthName(last))+'.');
  selectWindow(at);
}
function selectWindow(stamp=''){
  pause();
  const windowKey=nb?$('day').value:$('window').value;
  if(!archive.has(windowKey)){
    text('status','Choose a saved date. The last available selection remains on screen.');
    if(nb)$('day').value=frames[0].stamp.slice(0,10);
    return;
  }
  text('status','');
  frames=archive.get(windowKey);
  const wanted=frames.findIndex(f=>f.stamp===stamp);
  const i=wanted>=0?wanted:(nb?Math.min(8,frames.length-1):frames.length-1);
  const keys=Object.keys(regions);
  limit=nb?Math.max(1,...frames.flatMap(f=>Object.keys(routes).map(k=>Math.abs(f[k]||0)))):
    Math.max(1,...frames.flatMap(f=>keys.map(k=>Math.abs(valueAt(f[k])||0))));
  $('scrub').max=frames.length-1;
  for(const id of ['play','next','prev','scrub'])$(id).disabled=frames.length===1;
  if(urlCSV)URL.revokeObjectURL(urlCSV);
  urlCSV=URL.createObjectURL(new Blob([csv(frames,nb)],{type:'text/csv'}));
  $('download').href=urlCSV;
  $('download').download='grid-'+(nb?'nb-':seasonal()?'canada-month-':'canada-')+windowKey+'.csv';
  buildTimeline();show(i);
}
function buildTimeline(){
  series=frames.map(pickValue);
  info=stats(series);
  const scale=Math.max(...series.filter(finite).map(Math.abs),1);
  const isGen=mode==='generation';
  const title=choiceTitle()+' · '+(isGen?'generated':'net outward')+' '+(ratio()?'as % of output':unit());
  text('key',isGen?'Bar height shows electricity generated for each month shown.':'Above the line means more power went out. Below the line means more came in. A reversal marks a switch between adjacent '+(seasonal()?'years.':nb?'hours.':'months.'));
  text('seriesName',title);text('sample',info.samples+' of '+frames.length+' readings');
  if(seasonal() && !isGen && info.samples) {
    const month = $('window').selectedOptions[0].textContent;
    const incoming=series.filter(v=>finite(v) && v<0).length;
    const outgoing=series.filter(v=>finite(v) && v>0).length;
    const balanced=info.samples-incoming-outgoing;
    text('key','Across '+info.samples+' years with '+month+' data, '+choiceTitle()+' was a net recipient in '+incoming+' and a net supplier in '+outgoing+
      (balanced?'. Trade balanced in '+balanced:'')+'. Bars above the line show net deliveries. Bars below show net receipts. Dashed marks indicate gaps.');
  }
  const bars=$('bars');bars.replaceChildren();
  bars.classList.toggle('positive',isGen);
  const body=$('body');body.replaceChildren();
  const labels=nb?['Local time','PEI','Nova Scotia','Quebec','ISO New England','N. Maine','Net from NB']:
    ['Month','Generated','Total receipts','From provinces','To provinces','From US¹','To US','Provinces net','US net','Prov. net / output','US net / output'];
  const header=el('tr');header.append(...labels.map(s=>el('th',s)));$('head').replaceChildren(header);
  text('caption',nb?'Hourly averages in MW. Positive leaves NB.':'Monthly MWh · '+choiceTitle()+'. Positive net leaves the region. ¹Calculated as total receipts less receipts from provinces.');
  frames.forEach((f,i)=>{
    const v=series[i],button=el('button'),mark=el('i');
    button.className=tone(v);button.title=when(f.stamp)+' · '+magnitude(v,unit());
    button.setAttribute('aria-label',button.title);
    mark.style.height=(v?Math.max(2,Math.abs(v)/scale*(isGen?98:48)):2)+'%';
    button.append(mark);button.onclick=()=>jump(i);bars.append(button);
    const d=f[focus];
    const values=nb?[f.pe,f.ns,f.qc,f.ne,f.me,f.net]:[d.generation,d.total,d.from,d.to,d.usIn,d.usOut,d.provinces,d.us,netRatio(d,'provinces'),netRatio(d,'us')];
    const row=el('tr');row.append(el('th',nb?clock(f.stamp):f.stamp),...values.map((x,j)=>el('td',finite(x)?compact(x)+(!nb && j>=8?'%':''):'—')));body.append(row);
  });
  $('ends').replaceChildren(...[0,Math.floor(frames.length/2),frames.length-1].map(i=>el('span',shortLabel(frames[i].stamp))));
  for(const key of ['low','high']){
    const i=info[key],control=$(key);
    control.hidden=i===undefined;
    if(!control.hidden){
      text(key,(key==='low'?'Low':'High')+' · '+magnitude(series[i],unit()));
      control.onclick=()=>jump(i);
      control.title=when(frames[i].stamp);
    }
  }
  $('flip').hidden=!info.changes.length;
}

function createBoards(){
  for (const [k,name] of Object.entries(modes)) {
    const button=el('button',name);button.dataset.key=k;button.onclick=()=>load(k);$('modes').append(button);
  }
  const shape=$('diagram').querySelector('svg');
  for (const [key,r] of Object.entries(routes)) {
    const b=el('button');
    b.id='node-'+key;b.onclick=()=>choose(key);b.style.left=r.x+'%';b.style.top=r.y+'%';
    b.append(el('span',r.name),el('b'));$('routes').append(b);
    const x=r.x*5-250,y=r.y*3.2-153.6;
    const g=svg('g',{id:'pipe-'+key,transform:'translate(250 153.6) rotate('+Math.atan2(y,x)*180/Math.PI+')'},shape);
    const len=Math.hypot(x,y);
    svg('line',{x1:0,y1:0,x2:len,y2:0,class:'base'},g);
    svg('line',{x1:0,y1:0,x2:len,y2:0,class:'ripple'},g);
    const arrow=svg('g',{transform:'translate('+len*.50+' 0)'},g);
    svg('path',{d:'M-9 -10 L8 0 L-9 10 L-5 0 Z'},arrow);
  }
  const center=el('button');center.id='center';center.onclick=()=>choose('net');
  center.append(el('span','NB net'),el('b'));$('routes').append(center);
  for (const [key,[name,x,y]] of Object.entries(regions)){
    const b=el('button');b.id='tile-'+key;b.style.gridArea=y+' / '+x;
    b.append(el('span',key.toUpperCase()),el('b'),el('small')); b.onclick=()=>choose(key);
    $('tiles').append(b);
  }
}
function drawHours(f){
  for(const key of [...Object.keys(routes),'net']){
    const v=f[key],kind=tone(v),node=$(key==='net'?'center':'node-'+key);
    node.className=kind;
    node.querySelector('b').textContent=finite(v)?magnitude(v,'').replace('  ',' ').trim():'—';
    node.title=hourlyNames[key]+' · '+magnitude(v,'MW');
    node.setAttribute('aria-label',node.title);selected(node,key===focus);
    if(key==='net')continue;
    const pipe=$('pipe-'+key);
    pipe.setAttribute('class',kind);
    pipe.querySelector('path').setAttribute('transform','rotate('+(v<0?180:0)+')');
    pipe.querySelector('.base').setAttribute('stroke-width',2+Math.abs(v||0)/limit*10);
  }
}
function drawMonths(f){
  for(const [key,[name]] of Object.entries(regions)){
    const v=valueAt(f[key]),tile=$('tile-'+key);
    tile.className=tone(v);
    tile.style.setProperty('--intensity',String(.12+.55*Math.sqrt(Math.abs(v||0)/limit)));
    const shown=Math.abs(v)/(ratio()?1:1000);
    tile.querySelector('b').textContent=!finite(v)?'—':v!==0&&shown<.1?'<0.1':compact(Math.round(shown*10)/10);
    tile.querySelector('small').textContent=direction(v)||(finite(v)?(mode==='generation'?'':'even'):'');
    tile.title=name+' · '+magnitude(v,unit());tile.setAttribute('aria-label',tile.title);selected(tile,key===focus);
  }
}
function facts(items){
  const box=$('facts');box.replaceChildren();
  for(const [name,v] of items)box.append(el('dt',name),el('dd',v));
}
function show(i){
  cursor=i;
  const f=frames[i],stamp=f.stamp,v=series[i],generation=mode==='generation';
  const current=$('now');
  current.textContent=nb?dayName(stamp)+' · '+stamp.slice(11,16):monthName(stamp);
  current.dateTime=stamp;
  $('scrub').value=i;$('scrub').setAttribute('aria-valuetext',when(stamp)+' · '+magnitude(v,unit()));
  for(const [j,bar] of [...$('bars').children].entries()){
    selected(bar,j===i);$('body').children[j].classList.toggle('current',j===i);
  }
  text('who',choiceTitle()+' · '+(nb?clock(stamp):monthName(stamp)));
  text('answer',magnitude(v,unit()));
  if(nb){
    drawHours(f);
    const group=!Object.hasOwn(routes,focus);
    const context=group?
      'Across these connections, New Brunswick '+(v>0?'sent more than it received.':'received more than it sent.'):
      (v>0?'New Brunswick supplied '+routes[focus].name+'.':routes[focus].name+' supplied New Brunswick.');
    text('context',!finite(v)?'At least one required reading is missing.':v===0?'Net exchange was zero.':context);
    facts([['Provincial net',magnitude(f.provinces,'MW')],['US net',magnitude(f.us,'MW')],['NB demand',value(f.demand,'MW')]]);
    text('explain','Arrows follow the reported direction. Width shows the size relative to the day’s largest connection. Select a node to chart it.');
    text('sourceNote','NB Power · '+stamp.slice(0,7)+' file, HOUR '+clock(stamp)+' on '+stamp.slice(0,10)+'. Fields used for the selected flow are '+Object.entries(routes).filter(([k])=>focus===k||focus==='net'||(focus==='us'&&['me','ne'].includes(k))||(focus==='provinces'&&!['me','ne'].includes(k))).map(([,r])=>r.field).join(', ')+'. Groups sum signed readings. Source checked '+(data.raw.inputs[stamp.slice(0,7)]?.checked||data.raw.checked_at.slice(0,10))+'.');
    const single=Object.hasOwn(routes,focus);
    $('chart').href=single?'../?series=nb&source=hourly&metric='+routes[focus].index+'&date='+stamp.slice(0,10)+'#calculator':'../data/views/nb-hourly.json';
    text('chart',single?'Chart this connection':'View the five inputs (JSON)');
  } else {
    drawMonths(f);
    const d=f[focus], prior=data.raw.history[focus]?.[(Number(stamp.slice(0,4))-1)+stamp.slice(4)]?.[fields.generation]?.[0];
    const area=mode==='us'?'the US':'other provinces';
    text('context',generation?'Electricity generated within '+choiceTitle()+'.':!finite(v)?'A complete balance with '+area+' is unavailable.':v===0?'Deliveries and receipts balanced.':choiceTitle()+(v>0?' sent more to ':' received more from ')+area+' than it '+(v>0?'received.':'sent.'));
    const qty=x=>value(x,'MWh');
    facts(generation?[['Same month last year',qty(prior)],['Net to provinces',magnitude(d.provinces,'MWh')],['Net to US',magnitude(d.us,'MWh')]]:
      [['Delivered',qty(mode==='us'?d.usOut:d.to)],['Received',qty(mode==='us'?d.usIn:d.from)],['Generated',qty(d.generation)]]);
    if(ratio()){
      const net=v<0?'Net receipts from ':v>0?'Net deliveries to ':'Net trade with ';
      text('context',finite(v)?net+area+' totalled '+qty(Math.abs(d[mode]))+'. Local generation was '+qty(d.generation)+'.':'A net balance and positive generation are both required for this ratio.');
    }
    text('explain',(ratio()?'Tiles compare net trade with local generation. Values can exceed 100%.':'Tiles show rounded GWh.')+' Stronger colour indicates a larger value in this replay.'+(generation?'':' Dashes mark gaps. Territorial exchanges are unavailable.'));
    text('sourceNote','Table 25-10-0016-01 · '+choiceTitle()+', '+stamp+'. '+(generation?'Total generation.':mode==='us'?'Deliveries to the United States less US receipts. Total receipts were '+qty(d.total)+' and receipts from other provinces were '+qty(d.from)+'.':'Deliveries to other provinces less receipts from other provinces.')+' Checked '+data.raw.checked_at.slice(0,10)+'.');
    $('chart').href=generation?'../?series='+focus+'&source=supply&metric=0&date='+stamp+'#calculator':'../data/atlantic/balance.json';
    text('chart',generation?'Chart this region':'View monthly inputs (JSON)');
  }
  remember[nb?'nb':'monthly']={focus,stamp};
  const url=new URL(location.href);
  url.search=new URLSearchParams({view:mode,focus,at:stamp});
  if(seasonal())url.searchParams.set('axis','season');
  if(ratio())url.searchParams.set('scale','ratio');
  history.replaceState(null,'',url);
  $('share').href=url.href;
}

async function load(key){
  pause();const request=++token;
  const hourly=key==='nb',type=hourly?'nb':'monthly';
  if(!saved[type]){
    text('status','Loading saved readings…');
    try{
      const response=await fetch(sources[type]);
      if(!response.ok)throw Error();
      const raw=await response.json();
      saved[type]=hourly?{raw,days:hourDays(raw.rows)}:{raw,years:monthYears(raw)};
    }catch{
      if(request===token)text('status','Could not load these saved readings. Choose another replay or retry.');
      return;
    }
  }
  if(request!==token)return;
  data=saved[type];mode=key;nb=hourly;
  for(const b of $('modes').children)selected(b,b.dataset.key===mode);
  sourceRefresh();text('status','');$('explore').hidden=false;
}
createBoards();
const initial=Object.hasOwn(modes,options.get('view'))?options.get('view'):'nb';
remember[initial==='nb'?'nb':'monthly']={stamp:options.get('at')||'',focus:options.get('focus')||''};
$('focus').onchange=e=>choose(e.target.value);
$('axis').onchange=$('scale').onchange=()=>{pause();sourceRefresh()};
$('day').onchange=()=>selectWindow();
$('window').onchange=()=>{
  const stamp=frames[cursor].stamp;
  selectWindow(seasonal()?stamp.slice(0,5)+$('window').value:$('window').value+stamp.slice(4));
};
$('play').onclick=start;
$('prev').onclick=()=>jump(previous());
$('next').onclick=()=>jump(next());
$('scrub').oninput=e=>jump(+e.target.value);
$('flip').onclick=()=>jump(info.changes.find(i=>i>cursor)??info.changes[0]);
$('speed').onchange=()=>{if(timer){pause();start()}};
document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});
load(initial);
