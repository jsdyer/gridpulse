import {setup} from './compare.mjs';
export function startComparison(data) {
  const get=key=>document.getElementById('cmp-'+key);
  const params=new URLSearchParams(location.search);
  const ui={
    val:key=>get(key).value, param:key=>params.get('cmp-'+key),
    change:(key,fn)=>get(key).addEventListener('change',fn),
    options(key,values,preferred) {
      get(key).replaceChildren(...values.map(value=>new Option(value,value)));
      get(key).value=values.includes(preferred) ? preferred : values[0] || '';
    },
    pair(values,first,second) {
      this.options('a',values,first);
      this.options('b',values,second);
      this.separate('a');
    },
    separate(key) {
      const other=get(key==='a'?'b':'a');
      if (get(key).value===other.value) {
        const different=[...other.options].find(opt=>opt.value!==get(key).value);
        if (different) other.value=different.value;
      }
    },
    save(keys) {
      const url=new URL(location.href);
      for (const key of keys) url.searchParams.set('cmp-'+key,get(key).value);
      history.replaceState(null,'',url);
    },
    show(result,caption) {
      const cells=(values,tag)=>values.map(value=>{
        const cell=document.createElement(tag);
        cell.textContent=value;
        if(tag==='th') cell.scope='col';
        return cell;
      });
      get('head').replaceChildren(...cells(result.head,'th'));
      get('rows').replaceChildren(...result.body.map(values=>{
        const row=document.createElement('tr');row.append(...cells(values,'td'));return row;
      }));
      get('caption').textContent=caption;
    }
  };
  document.getElementById('peer-form').onsubmit=e=>e.preventDefault();
  setup(data,ui);
}
