import {startComparison} from './compare-ui.mjs';
const $=id=>document.getElementById(id);
const fold=v=>String(v??'').normalize('NFD').replace(/\p{M}/gu,'').toLowerCase();
const params=new URLSearchParams(location.search);
async function start(){
  const response=await fetch(new URL('./records.json',import.meta.url));
  if(!response.ok)throw new Error('Source capture unavailable');
  const data=await response.json(),query=$('query'),facet=$('facet');
  startComparison(data);
  const labels=[...new Set(data.rows.map(r=>String(r[data.facet]??'')).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'en',{numeric:true}));
  for(const label of labels)facet.add(new Option(label,label));
  const chosen=params.get('facet')??data.default;facet.value=labels.includes(chosen)?chosen:'';
  query.value=params.get('q')||'';
  let found=[],page=0;
  function draw(){
    const body=$('rows');body.replaceChildren();
    for(const row of found.slice(page*35,(page+1)*35)){
      const tr=document.createElement('tr');
      row.forEach((v,i)=>{
        if(i===data.link)return;
        const td=document.createElement('td');
        if(i===0&&data.link!=null&&/^https:\/\//i.test(row[data.link])){const a=document.createElement('a');a.href=row[data.link];a.textContent=v;td.append(a);}
        else td.textContent=v===''||v==null?'—':String(v);
        tr.append(td);
      });body.append(tr);
    }
    $('status').textContent=found.length?found.length.toLocaleString('en-CA')+' matches · Showing '+(page*35+1)+'–'+Math.min((page+1)*35,found.length):'No records match these filters.';
    $('prev').disabled=(page===0);$('next').disabled=((page+1)*35>=found.length);
  }
  function search(update){
    const words=fold(query.value).trim().split(/\s+/).filter(Boolean);
    found=data.rows.filter(r=>(!facet.value||String(r[data.facet])===facet.value)&&words.every(w=>fold(r.filter((_,i)=>i!==data.link).join(' ')).includes(w)));
    page=0;
    if(update){const u=new URL(location.href);for(const [k,v] of [['q',query.value.trim()],['facet',facet.value]]){if(v)u.searchParams.set(k,v);else u.searchParams.delete(k);}history.replaceState(null,'',u);}
    draw();
  }
  $('filters').onsubmit=e=>{e.preventDefault();search(true);};facet.onchange=()=>search(true);
  $('clear').onclick=()=>{query.value='';facet.value='';search(true);};
  $('prev').onclick=()=>{page--;draw();};$('next').onclick=()=>{page++;draw();};
  search(false);
}
start().catch(()=>{$('status').textContent='The full index could not be loaded. The saved example remains available.';});
