import {DAY,clock,period,apiURL,normalize,validDate,estimate,compare,mixRows,choices} from './model.mjs';
import {settings} from './settings.mjs';

const $=id=>document.getElementById(id);
const put=(id,value)=>$(id).textContent=value;
const text=(tag,label)=>{const n=document.createElement(tag);n.textContent=label;return n;};
const number=new Intl.NumberFormat('en-GB',{maximumFractionDigits:2});
const fmt=n=>n==null?'—':number.format(n);
const weight=n=>n===null?'Unavailable':n>0&&n<.01?'<0.01 g':fmt(n)+' g';
const longDate=date=>new Date(date+'T00:00Z').toLocaleDateString('en-GB',{dateStyle:'long',timeZone:'UTC'});
const chart=$('chart');
const params=new URLSearchParams(location.hash.slice(1));
let data, pair=[], count, start, kWh, undo=null, stats, width, saved, loading=false;
const recent=new Map();
const keys=['a','b'];
const labels=['A','B'];

for(let slots=1;slots<=DAY;slots++){
  const hours=slots/2;
  $('duration').add(new Option(hours===.5?'30 min':hours+' hour'+(hours===1?'':'s'),slots));
}
for(const preset of settings.shortcuts){
  const button=text('button',preset.label);
  button.onclick=()=>{
    $('duration').value=preset.slots;
    $('energy').value=preset.kWh;
    calculate();
  };
  $('quick').append(button);
}

// A single anonymous request fetches all areas. Comparing runs never calls the API.
async function requestDay(date) {
  const cached=recent.get(date);
  if(cached && Date.now()-Date.parse(cached.checked)<settings.reuseMinutes*60000) return cached;
  const response=await fetch(apiURL(date),{credentials:'omit',referrerPolicy:'no-referrer',
    signal:AbortSignal.timeout(settings.requestTimeout)});
  if (response.status===429) throw Error('The provider is busy. Wait before trying another date.');
  if (!response.ok) throw Error('No forecast available for this day. Try a recent date or the saved example.');
  const result=normalize(await response.json(),date,new Date().toISOString());
  if(recent.size>=settings.keptDays) recent.delete(recent.keys().next().value);
  recent.set(date,result);
  return result;
}

async function load(date,example=false,first=false) {
  if(loading) return;
  loading=true;
  const previous=first?params:new URLSearchParams(location.hash.slice(1));
  $('day').value=date;
  $('workspace').inert=true;
  document.querySelectorAll('#date-form button, #day').forEach(el=>el.disabled=true);
  put('status',example?'Opening the saved example…':'Checking '+date+' UTC…');
  try{
    if(example && !saved){
      const response=await fetch('./example.json');
      if(!response.ok) throw Error('Example unavailable. Choose a date above.');
      saved=await response.json();
    }
    const next=example?saved:await requestDay(date);
    const config=choices(next,example&&!first?new URLSearchParams():previous,settings);
    data=next;
    pair=config.pair;
    start=config.start;
    const menu=[...data.regions].sort((a,b)=>a.name.localeCompare(b.name,'en'));
    keys.forEach((key,i)=>{
      $(key).replaceChildren(...menu.map(r=>new Option(r.name,r.id)));
      $(key).value=pair[i].id;
    });
    $('duration').value=config.count;
    $('energy').value=config.kWh;
    $('workspace').hidden=false;
    put('date-label',longDate(date)+' · UTC');
    put('edition',(example?'Saved example':'Forecast retrieved')+' · '+data.checked.slice(0,16).replace('T',' ')+' UTC · '+menu.length+' areas. Historical values are forecasts too.');
    $('raw').href=apiURL(data.date);
    const changed=keys.some((key,i)=>previous.has(key) && Number(previous.get(key))!==pair[i].id);
    put('status',changed&&(!example||first)?'An area was unavailable. Check the replacement shown below.':'');
    calculate();
  } catch (error) {
    const reason=error.name==='TimeoutError'?'The request timed out.':error.name==='Error'?error.message:'Could not load this forecast. Try the saved example.';
    put('status',reason+(data?' Still showing '+data.date+' UTC.':''));
    if(!data && !example){
      loading=false;
      await load(settings.example,true,false);
      put('status',reason+' Showing the saved example instead.');
    }
  } finally {
    loading=false;
    $('workspace').inert=false;
    document.querySelectorAll('#date-form button, #day').forEach(el=>el.disabled=false);
  }
}

function calculate(){
  undo=null;
  count=Number($('duration').value);
  kWh=$('energy').valueAsNumber;
  const invalid=!(kWh>0 && Number.isFinite(kWh*10000));
  $('jump').disabled=$('all').disabled=invalid;
  $('input-error').hidden=!invalid;
  $('report').hidden=invalid;
  if(invalid){
    put('input-error','Use a positive amount of energy in kWh.');
    return;
  }
  put('input-error','');
  stats=compare(pair,count,kWh);
  start=Math.min(start,DAY-count);
  $('start').max=DAY-count;
  $('start').disabled=count===DAY;
  put('key','Solid · '+pair[0].name+'   /   Dashed · '+pair[1].name+'. The shaded band is your run.');
  $('lows').replaceChildren();
  stats.best.forEach((best,i)=>{
    if(!best) return;
    const b=text('button','Try '+labels[i]+'’s low · '+clock(best.start)+' UTC · '+weight(best.grams));
    b.onclick=()=>move(best.start);
    $('lows').append(b);
  });
  put('coverage',stats.windows.length
    ?'Lowest estimated CO₂ for '+fmt(kWh)+' kWh over '+count/2+' h. Compared '+stats.windows.length+' of '+(DAY-count+1)+' possible starts in both areas. Ties use the earliest time.'
    :'No complete run in both areas. Shorten the duration or choose another day.');
  const a=pair[0], b=pair[1];
  put('source-info','Find the UTC start in data[].from, then match regions[].regionid to '+a.name+' ('+a.id+') or '+b.name+' ('+b.id+'). The chart uses intensity.forecast. The fuel shares use generationmix[].perc.');
  put('table-title',data.date+' · Forecast g CO₂/kWh · Highlighted rows are your chosen time.');
  keys.forEach((k,i)=>put('head-'+k,pair[i].name));
  $('rows').replaceChildren(...a.slots.map((_,i)=>{
    const row=document.createElement('tr');
    const th=text('th',clock(i));
    th.scope='row';
    row.append(th,...pair.map(p=>text('td',fmt(p.slots[i]?.value))));
    return row;
  }));
  render();
}

function move(slot) {
  const next=Math.max(0,Math.min(slot,DAY-count));
  if(next===start) return;
  if(undo===null) undo=start;
  start=next;
  render();
}

function render(){
  $('reset').hidden=undo===null||undo===start;
  $('start').value=start;
  const range=period(start,count)+' UTC';
  $('start').setAttribute('aria-valuetext',range);
  put('window',range);
  const runs=pair.map(p=>estimate(p,start,count,kWh));
  const [a,b]=runs;
  let headline='A forecast is missing in this time window. Try a different start or shorter duration.';
  if(a&&b){
    const gap=Math.abs(a.grams-b.grams);
    headline=gap<1e-9?'Both areas give the same CO₂ estimate.':
      pair[a.grams<b.grams?0:1].name+' comes out '+weight(gap)+' CO₂ lower for this run.';
  }
  put('headline',headline);
  $('totals').replaceChildren(...runs.map((run,i)=>{
    const card=document.createElement('div');
    card.append(text('b',labels[i]+' · '+pair[i].name),text('strong',run?weight(run.grams)+' CO₂':'No estimate'),
      text('small',run?fmt(run.mean)+' g CO₂/kWh on average':'Missing interval'));
    if(undo!==null && start!==undo && run){
      const was=estimate(pair[i],undo,count,kWh);
      if(was){
        const difference=run.grams-was.grams;
        card.append(text('small',difference===0?'Same as '+clock(undo):
          weight(Math.abs(difference))+(difference>0?' more':' less')+' than at '+clock(undo)));
      }
    }
    return card;
  }));
  put('mix-title','Fuel mix · '+period(start,1)+' UTC');
  const head=document.createElement('div');
  head.append(text('b','Fuel'),...pair.map((a,i)=>text('b',labels[i]+' · '+a.name)));
  const mix=mixRows(pair,start);
  const bars=mix.map(({fuel,shares})=>{
    const row=document.createElement('div');
    row.append(text('b',fuel[0].toUpperCase()+fuel.slice(1)));
    for(const share of shares){
      const label=text('span',share===null?'—':fmt(share)+'%');
      const bar=document.createElement('i');
      bar.style.width=(share??0)+'%';
      label.append(bar);
      row.append(label);
    }
    return row;
  });
  $('mix').replaceChildren(...(mix.length?[head,...bars]:[text('p','No fuel shares for this interval.')]));
  [...$('rows').children].forEach((row,i)=>row.classList.toggle('run',i>=start&&i<start+count));
  const q=new URLSearchParams({day:data.date,a:pair[0].id,b:pair[1].id,energy:kWh,slots:count,start});
  if(data===saved) q.set('example','1');
  $('manual-link').hidden=true;
  put('copied','');
  history.replaceState(null,'', '#'+q);
  if($('ranking').open) rank();
  draw();
}

function rank(){
  put('rank-date',data.date+' · '+period(start,count)+' UTC · '+fmt(kWh)+' kWh');
  const order=data.regions.map(area=>({area,run:estimate(area,start,count,kWh)}))
    .sort((a,b)=>(a.run?.grams??Infinity)-(b.run?.grams??Infinity));
  const rows=order.map(({area,run})=>{
    const row=document.createElement('tr');
    const th=document.createElement('th');
    th.scope='row';
    const position=pair.indexOf(area);
    if(position>=0) th.textContent=labels[position]+' · '+area.name;
    else {
      const choose=text('button',area.name);
      choose.className='text-link';
      choose.onclick=()=>{
        $('b').value=area.id;
        $('b').dispatchEvent(new Event('change'));
        jump();
      };
      th.append(choose);
    }
    row.append(th,text('td',run?weight(run.grams):'—'),text('td',fmt(run?.mean)));
    return row;
  });
  $('areas').replaceChildren(...rows);
}
function jump(){
  $('headline').focus({preventScroll:true});
  $('headline').scrollIntoView();
}
$('ranking').ontoggle=()=>{if($('ranking').open) rank();};
$('jump').onclick=jump;
$('all').onclick=()=>{
  $('ranking').open=true;
  $('ranking').querySelector('summary').focus({preventScroll:true});
  $('ranking').scrollIntoView();
};
$('share').onclick=async()=>{
  try{
    await navigator.clipboard.writeText(location.href);
    put('copied','Link copied');
  } catch {
    $('manual-link').hidden=false;
    $('manual-link').value=location.href;
    $('manual-link').select();
  }
};
function draw(){
  if(!data || $('report').hidden) return;
  width=chart.clientWidth;
  if(!width) return;
  chart.replaceChildren();
  chart.setAttribute('viewBox','0 0 '+width+' 229');
  const svg=(tag,attrs,content)=>{
    const n=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [attr,value] of Object.entries(attrs)) n.setAttribute(attr,value);
    if(content!=null) n.textContent=content;
    chart.append(n);
    return n;
  };
  const x=i=>40+i*(width-53)/DAY;
  const highest=Math.max(...pair.flatMap(a=>a.slots.map(s=>s?.value||0)));
  const top=Math.max(4,Math.ceil(highest/20)*20);
  const y=n=>199-182*n/top;
  svg('rect',{x:x(start),y:8,width:x(count)-x(0),height:195,fill:'currentColor',opacity:.1});
  for(let i=0;i<=4;i++){
    const v=i*top/4;
    svg('text',{x:34,y:y(v)+4,'text-anchor':'end'},v);
    svg('line',{x1:x(0),x2:x(DAY),y1:y(v),y2:y(v),stroke:'var(--line)'});
  }
  for(let t=0;t<=DAY;t+=width<440?12:8) svg('text',{x:x(t),y:222,'text-anchor':'middle'},clock(t).slice(0,2));
  pair.forEach((r,i)=>{
    let d='';
    r.slots.forEach((s,k)=>{
      if(!s) return;
      d+=(r.slots[k-1]?'L':'M')+x(k)+' '+y(s.value)+'H'+x(k+1);
    });
    svg('path',{d,stroke:i?'var(--b)':'var(--a)','stroke-width':2.7,'stroke-dasharray':i?'7 3':'none',fill:'none'});
    const selected=r.slots[start];
    if(selected) svg('circle',{cx:x(start+.5),cy:y(selected.value),r:5,fill:i?'var(--b)':'var(--a)',stroke:'var(--surface)'});
  });
}
chart.addEventListener('click',e=>{
  move(Math.floor((e.clientX-chart.getBoundingClientRect().left-40)*DAY/(width-53)));
});
new ResizeObserver(draw).observe(chart);
$('start').oninput=()=>move(Number($('start').value));
$('reset').onclick=()=>{start=undo;undo=null;render();};
$('energy').oninput=calculate;
$('duration').onchange=calculate;
keys.forEach((key,i)=>{
  $(key).onchange=()=>{
    const area=data.regions.find(r=>r.id===Number($(key).value));
    if(area===pair[1-i]){
      pair[1-i]=pair[i];
      $(keys[1-i]).value=pair[i].id;
    }
    pair[i]=area;
    calculate();
  };
});
$('date-form').onsubmit=e=>{e.preventDefault(); load($('day').value);};
$('example').onclick=()=>load(settings.example,true);
for(const [i,id] of ['today','tomorrow'].entries()){
  $(id).onclick=()=>load(new Date(Date.now()+i*86400000).toISOString().slice(0,10));
}
$('csv').onclick=()=>{
  const rows=[['date_utc','start_utc','area_id','area','forecast_g_CO2_per_kWh','selected','energy_kWh_per_selected_interval','estimated_g_CO2_for_selected_interval','retrieved_utc','source','licence','credit']];
  for(let i=0;i<DAY;i++){
    for(const area of pair){
      const selected=i>=start && i<start+count;
      const v=area.slots[i]?.value;
      rows.push([data.date,clock(i),area.id,area.name,v,selected,selected?kWh/count:'',selected&&v!=null?v*kWh/count:'',
        data.checked,apiURL(data.date),'https://creativecommons.org/licenses/by/4.0/','National Energy System Operator Carbon Intensity API. Adapted by CoolCode.']);
    }
  }
  const cell=v=>'"'+String(v??'').replace(/^[\s]*[=+@-]/,"'$&").replaceAll('"','""')+'"';
  const content=rows.map(row=>row.map(cell).join(',')).join('\r\n');
  const url=URL.createObjectURL(new Blob([content],{type:'text/csv;charset=utf-8'}));
  const a=document.createElement('a');
  a.href=url;
  a.download='grid-pulse-'+data.date+'.csv';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(url),15000);
};
const requested=params.get('day');
const useSaved=!validDate(requested) || (params.get('example')==='1' && requested===settings.example);
load(useSaved?settings.example:requested,useSaved,true);
