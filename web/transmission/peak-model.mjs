// IESO’s published denominator is in MWh. Monthly costs are cents.
export const denominator=122317.277;
export const costs=[46055000000,48670000000,61151000000,57633000000];
export function bill(base,shift,hits){
  if(![base,shift].every(v=>Number.isFinite(v)&&v>=0&&v<=1000)||shift>base||
     !Number.isInteger(hits)||hits<0||hits>5)return null;
  const moved=hits*shift;
  const used=5*base-moved;
  const units=Math.round(used/denominator*1e8);
  const monthly=costs.map(c=>Math.round((c/1e6)*units/100));
  return {moved,used,factor:(units/1e8).toFixed(8),monthly,total:monthly.reduce((a,b)=>a+b,0)};
}
