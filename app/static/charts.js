document.addEventListener('DOMContentLoaded', () => {
  const ns = 'http://www.w3.org/2000/svg';
  const svgElement = (tag, attrs, text) => {
    const node = document.createElementNS(ns, tag);
    Object.entries(attrs || {}).forEach(([key,value]) => node.setAttribute(key,value));
    if (text !== undefined) node.textContent = text;
    return node;
  };
  document.querySelectorAll('.line-chart').forEach(chart => {
    let points;
    try { points = JSON.parse(chart.dataset.points).filter(p => Number.isFinite(Number(p.value)) && Number.isFinite(Date.parse(p.date))); }
    catch (_) { points = []; }
    if (!points.length) return;
    const width=360, height=220, left=52, right=16, top=20, bottom=34;
    const label=chart.dataset.label || 'Progress', units=chart.dataset.units || '';
    const format=value => Number(value).toLocaleString(undefined,{maximumFractionDigits:1});
    const values=points.map(p=>Number(p.value)), dates=points.map(p=>Date.parse(p.date));
    let min=Math.min(...values), max=Math.max(...values);
    const pad=(max-min)*.12 || Math.max(Math.abs(max)*.05,1);
    min=chart.dataset.zero === 'true' ? 0 : Math.max(0,min-pad);
    max=max+pad;
    if (units==='sets' || units==='reps') { min=Math.floor(min); max=Math.max(min+2,Math.ceil(max/2)*2); }
    const span=max-min || 1, first=Math.min(...dates), last=Math.max(...dates);
    const coords=points.map((p,i)=>[
      first===last ? (left+width-right)/2 : left+(dates[i]-first)/(last-first)*(width-left-right),
      height-bottom-(Number(p.value)-min)/span*(height-top-bottom)
    ]);
    const svg=svgElement('svg',{viewBox:`0 0 ${width} ${height}`,role:'group','aria-label':`${label} in ${units}`});
    for(let i=0;i<3;i++) {
      const value=min+span*i/2, y=height-bottom-(height-top-bottom)*i/2;
      svg.append(svgElement('line',{x1:left,y1:y,x2:width-right,y2:y,class:'chart-grid'}));
      svg.append(svgElement('text',{x:left-7,y:y+4,'text-anchor':'end'},format(value)));
    }
    svg.append(svgElement('text',{x:left,y:height-9},points[0].date.slice(5)));
    if(points.length>1) svg.append(svgElement('text',{x:width-right,y:height-9,'text-anchor':'end'},points.at(-1).date.slice(5)));
    if(coords.length>1) svg.append(svgElement('path',{d:coords.map(([x,y],i)=>`${i?'L':'M'} ${x} ${y}`).join(' ')}));
    const readout=document.createElement('div');
    readout.className='chart-readout';readout.setAttribute('aria-live','polite');
    const show=i=>{ readout.textContent=`${points[i].date}: ${format(points[i].value)} ${units}`; };
    coords.forEach(([x,y],i)=>{
      const point=svgElement('circle',{cx:x,cy:y,r:5,tabindex:0,role:'button','aria-label':`${points[i].date}: ${format(points[i].value)} ${units}`});
      point.append(svgElement('title',{},`${points[i].date}: ${format(points[i].value)} ${units}`));
      point.addEventListener('click',()=>show(i));point.addEventListener('focus',()=>show(i));
      point.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();show(i);}});
      svg.append(point);
    });
    // Tapping anywhere on the plot selects the nearest date, including on small phone screens.
    svg.addEventListener('click',event=>{
      const bounds=svg.getBoundingClientRect();
      const x=(event.clientX-bounds.left)/bounds.width*width;
      let nearest=0;
      coords.forEach((coord,i)=>{if(Math.abs(coord[0]-x)<Math.abs(coords[nearest][0]-x)) nearest=i;});
      show(nearest);
    });
    chart.replaceChildren(svg,readout);show(points.length-1);
  });
});
