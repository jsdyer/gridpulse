const ns = 'http://www.w3.org/2000/svg';
const fmt = new Intl.NumberFormat('en', {maximumFractionDigits:2});
function svg(tag,attrs,text='') {
  const n=document.createElementNS(ns,tag);
  for(const [k,v] of Object.entries(attrs)) n.setAttribute(k,v);
  n.textContent=text;return n;
}
function menu(parent,label,options) {
  const l=document.createElement('label'); l.textContent=label;
  const select=document.createElement('select');
  for(const [value,name] of options) select.add(new Option(name,value));
  l.append(select);parent.append(l);return select;
}
for(const panel of document.querySelectorAll('.series-chart')){
  let {rows,headers,columns,title,source}=JSON.parse(panel.querySelector('script').textContent);
  const controls=panel.querySelector('.chart-controls');
  const all=rows;
  let year, month;
  if(source==='coders'){
    const years=[...new Set(all.map(row=>row[0].slice(0,4)))];
    year=menu(controls,'Year',[['','All years'],...years.slice().reverse().map(y=>[y,y])]);
    month=menu(controls,'Compare one month',[['','All months'],...Array.from({length:12},(_,i)=>[String(i+1).padStart(2,'0'),new Date(2020,i,1).toLocaleString('en-CA',{month:'long'})])]);
    const requested=new URLSearchParams(location.search);
    if(years.includes(requested.get('year')))year.value=requested.get('year');
    else if(/^(0[1-9]|1[012])$/.test(requested.get('month')))month.value=requested.get('month');
  }
  const measure=menu(controls,'Measure',columns.map(i=>[i,headers[i]]));
  const moment=menu(controls,headers[0],rows.map((row,i)=>[i,row[0]]));
  moment.selectedIndex=rows.length-1;
  function render() {
    const col=Number(measure.value), index=Number(moment.value), row=rows[index];
    const valid=rows.map((r,i)=>[i,r[col]]).filter(([,n])=>Number.isFinite(n));
    if(!valid.length) return;
    const unit=headers[col].match(/\(([^)]+)\)/)?.[1]||'';
    const format=n=>fmt.format(n)+(unit==='%'?'%':unit?' '+unit:'');
    const low=valid.reduce((a,b)=>a[1]<=b[1]?a:b), high=valid.reduce((a,b)=>a[1]>=b[1]?a:b);
    let min=Math.min(0,low[1]),max=Math.max(0,high[1]);if(min===max)max=min+1;
    const w=Math.max(280,Math.min(820,panel.clientWidth-34)),h=190,left=63,right=w-22,top=18,bottom=156;
    const x=i=>left+(right-left)*i/Math.max(1,rows.length-1);
    const y=n=>bottom-(n-min)*(bottom-top)/(max-min);
    const image=svg('svg',{viewBox:'0 0 '+w+' '+h,role:'img','aria-label':title+', '+headers[col]});
    for(let tick=0;tick<=2;tick++){
      const n=min+(max-min)*tick/2;
      image.append(svg('line',{x1:left,x2:right,y1:y(n),y2:y(n),stroke:'#cad9d7'}),svg('text',{x:left-6,y:y(n)+4,'text-anchor':'end'},fmt.format(n)));
    }
    let path='',connected=false;
    rows.forEach((r,i)=>{if(Number.isFinite(r[col])){path+=(connected?' L':' M')+x(i)+' '+y(r[col]);connected=true;}else connected=false;});
    image.append(svg('path',{d:path,fill:'none',stroke:'currentColor','stroke-width':2.7}));
    const short=v=>String(v).replace(/^\d{4}-\d{2}-\d{2} (\d\d:\d\d)$/,'$1');
    image.append(svg('text',{x:left,y:180},short(rows[0][0])),svg('text',{x:right,y:180,'text-anchor':'end'},short(rows.at(-1)[0])));
    if(Number.isFinite(row[col]))image.append(svg('line',{x1:x(index),x2:x(index),y1:top,y2:bottom,stroke:'#768b8c','stroke-dasharray':'3 4'}),svg('circle',{cx:x(index),cy:y(row[col]),r:5,fill:'#ad4721',stroke:'#fff','stroke-width':1.5}));
    image.addEventListener('click',event=>{
      const box=image.getBoundingClientRect();
      moment.selectedIndex=Math.max(0,Math.min(rows.length-1,Math.round(((event.clientX-box.left)*w/box.width-left)/(right-left)*(rows.length-1))));
      render();
    });
    panel.querySelector('.chart-picture').replaceChildren(image);
    panel.querySelector('.chart-reading').textContent=source==='mediacloud'?
      'Week of '+row[0]+' · '+fmt.format(row[1])+' of '+fmt.format(row[2])+' indexed stories matched “'+title.toLowerCase()+'” ('+(row[3]==null?'share unavailable':fmt.format(row[3])+'%')+').':
      row[0]+' · '+headers[col]+' · '+(Number.isFinite(row[col])?format(row[col]):'Unavailable')+(source==='coders'?' · Peak at '+row[2]+' local time':'');
    panel.querySelector('.chart-range').textContent='Highest '+format(high[1])+' on '+rows[high[0]][0]+'. Lowest '+format(low[1])+' on '+rows[low[0]][0]+'.';
  }
  if(year){
    function filter(){
      rows=all.filter(([date])=>(!year.value||date.startsWith(year.value))&&(!month.value||date.endsWith('-'+month.value)));
      moment.replaceChildren(...rows.map(([date],i)=>new Option(date,i)));
      moment.selectedIndex=rows.length-1;
      const url=new URL(location.href);
      for(const [key,value] of [['year',year.value],['month',month.value]])value?url.searchParams.set(key,value):url.searchParams.delete(key);
      history.replaceState(null,'',url);
      for(const tr of panel.nextElementSibling.querySelectorAll('tbody tr'))tr.hidden=!rows.some(r=>r[0]===tr.cells[0].textContent);
      render();
    }
    year.onchange=()=>{month.value='';filter();};
    month.onchange=()=>{year.value='';filter();};
    filter();
  }
  measure.onchange=moment.onchange=render;
  let width=0;new ResizeObserver(entries=>{const next=entries[0].contentRect.width;if(next!==width){width=next;render();}}).observe(panel);
  render();
}
