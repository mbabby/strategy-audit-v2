'use strict';
const $ = id => document.getElementById(id);
const pools = {all:'全部', quality:'优质池', watch:'观察池', unrated:'未评分'};
const market = r => r.symbol+' · '+({perp:'永续',spot:'现货',us:'美股',cn:'A 股'})[r.market]+' · '+r.interval+' · '+({long:'做多',short:'做空',both:'双向'})[r.side];
const pct = x => Number.isFinite(x) ? (x>0?'+':'')+(x*100).toFixed(2)+'%' : '—';
const day = t => t.slice(0,10);
const label = r => r.name.match(/\b(?:SMA|EMA|RSI|DEMA)\s*\d+\b/i)?.[0] || r.name.slice(0,18);
const escapeHTML = s => String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const sign = n => n>0?'pos':n<0?'neg':'';
const report = e => '/'+e.run+'/report.html';
const bundle = e => '/'+e.run+'/review.zip';
function source(e){
  try{
    const url=new URL(e.source);
    if(['https:','http:'].includes(url.protocol) && !url.username && !url.password)
      return '<a href="'+escapeHTML(url.href)+'" target="_blank" rel="noopener noreferrer">原文 ↗</a>';
  }catch{}
  return '本地正文';
}
function links(e){
  return source(e)+' <a href="'+report(e)+'" target="_blank" rel="noopener">复核报告 ↗</a> <a href="'+bundle(e)+'">下载复核包 ↓</a>';
}

let items=[], pool='all', selected, visible=[], matches=[], redraw;
function chooseFilter(next){
  pool=next;
  selected=null;
  render();
}
function render(){
  const q=$('search').value.trim().toLowerCase(), by=$('sort').value;
  const hits=items.filter(r=>(!$('venue').value||r.market===$('venue').value)&&[r.name,market(r),...r.history.map(e=>e.source)].join(' ').toLowerCase().includes(q));
  const groups=Object.keys(pools).filter(k=>k!=='unrated'||pool===k||items.some(r=>r.pool===k));
  $('tabs').innerHTML=groups.map(k=>'<button data-group="'+k+'" aria-pressed="'+(k===pool)+'">'+pools[k]+'<b>'+
    hits.filter(r=>k==='all'||r.pool===k).length+'</b></button>').join('');
  visible=hits.filter(r=>pool==='all'||r.pool===pool);
  if(by!=='rank') visible.sort((a,b)=>Number(a.rank===null)-Number(b.rank===null)||
    (b.test[by]??-Infinity)-(a.test[by]??-Infinity));
  matches=visible;
  if($('one').checked){
    const seen=new Set();
    visible=matches.filter(r=>{
      if(seen.has(r.family)) return false;
      seen.add(r.family);
      return true;
    });
  }
  const chosen=visible.find(r=>r.id===selected)||visible[0];
  selected=chosen?.id;
  $('focus').hidden=$('download').disabled=$('table').hidden=!chosen;
  $('empty').hidden=!!chosen;
  if(!chosen){
    redraw=null;
    $('empty').innerHTML=!items.length?
      '<h3>还没有通过复核的策略</h3>粘贴策略文章后，研究台会自动复核并归档。离线自检不会入库。<br><a href="/research#seekalgo">载入一篇公开均线文章 →</a>':
      pool==='quality'&&!q?'<h3>暂无策略通过全部检查</h3>需要通过五项稳健性检查和分段、跨标的检验。<br><a href="/discover">发现新策略 →</a>':
      '<h3>没有匹配的策略</h3>请调整搜索或筛选条件。';
  }
  const different=new Set(visible.map(r=>r.test.start+r.test.end)).size>1;
  $('rows').innerHTML=visible.map((r,i)=>{
    const n=r.checks.points,t=r.test, active=r.id===selected;
    const score=n===null?'—':Array.from({length:5},(_,j)=>'<i class="'+(j<n?'pass':'')+'"></i>').join('')+'<span>'+n+' / 5</span>';
    const period=different?' · '+day(t.start)+' 至 '+day(t.end):'';
    return '<tr data-index="'+i+'" class="'+(active?'active':'')+'"><td>'+(r.rank===null?'—':String(i+1).padStart(2,'0'))+
      '</td><td><button aria-pressed="'+active+'">'+escapeHTML(r.name)+'</button><small>'+escapeHTML(market(r)+period)+'</small></td>'+
      '<td><span class="badge '+r.pool+'">'+pools[r.pool]+'</span></td><td><div class="score">'+score+'</div></td><td>'+t.trades+
      '</td><td class="'+sign(t.total)+'">'+pct(t.total)+'</td><td>'+pct(t.drawdown)+'</td><td class="'+sign(t.ex_best)+'">'+
      pct(t.ex_best)+'</td><td>'+(active?'↓':'')+'</td></tr>';
  }).join('');
  if(chosen) detail(chosen);
}

function detail(r){
  const t=r.test, e=r.evidence;
  const extra=r.validation;
  $('outcome').textContent='原文全期 '+pct(r.claimed/100)+'　·　本机全期 '+pct(r.original.total)+'　·　双方平仓 '+r.original.trades+' 笔';
  $('complete').href='/'+e.run+'/validation.zip';
  $('conflicts').hidden=!extra.notices.length;
  $('conflicts').textContent=extra.notices.join('\n');
  $('testStatus').textContent=extra.errors.length?extra.errors.join(' · '):
    extra.wins+' / 3 段盈利 · '+(extra.notices.length?'原文有待核对项':extra.passed?'通过附加检验':'未通过附加检验');
  const metric=(title,v)=>'<div><small>'+escapeHTML(title)+'</small><strong class="'+sign(v.total)+'">'+pct(v.total)+
    '</strong><span>'+v.trades+' 笔 · 回撤 '+pct(v.drawdown)+'</span></div>';
  const boundary=ts=>r.interval==='1d'?day(ts):ts.slice(0,16);
  $('tests').innerHTML=(extra.segments?.results||[]).map(v=>metric(boundary(v.start)+' 至 '+boundary(v.end),v)).join('')+
    (extra.peer?metric(extra.peer.symbol+' · 同期',extra.peer.results[0]):'');
  $('focusName').textContent=r.name;
  $('links').innerHTML=links(e);
  $('range').textContent=day(t.start)+' — '+day(t.end);
  $('points').textContent=r.checks.points===null?'未评分':r.checks.points+' / 5 通过';
  const nearby=r.sensitivity?.map(v=>v.trades?pct(v.total):'未测').join(' / ');
  const notes=[t.trades+' / 100 笔','前段 '+pct(r.train)+' · 留后 '+pct(t.total),'单边 0.20% 时 '+pct(r.stress),'剔除最佳后 '+pct(t.ex_best),nearby?'相邻 '+nearby:'无相邻参数结果'];
  $('checks').innerHTML=r.checks.items.map((c,i)=>'<div title="'+escapeHTML(c.reason)+'" class="check '+(c.points?'ok':'')+
    '"><i aria-label="'+(c.points?'通过':'未通过')+'">'+(c.points?'✓':'×')+'</i>'+escapeHTML(c.label)+'<span>'+notes[i]+'</span></div>').join('');
  $('warning').textContent=r.flags.slice(0,2).join(' ')||r.checks.reason||'仅通过历史检查，原作者逐笔成交尚未核对。';
  $('historyTitle').textContent='复核记录 · '+r.history.length+' 份　／　原文平仓笔数一致，累计收益差 '+Math.abs(e.difference).toFixed(3)+' 个百分点';
  $('trail').innerHTML=r.history.map(x=>'<div class="bar"><span>'+day(x.created)+' · 规则 '+x.number+' · 留后 '+day(x.start)+' 至 '+day(x.end)+'</span><span>'+links(x)+'</span></div>').join('');
  const peers=matches.filter(s=>s.id!==r.id && s.family===r.family && s.test.start===t.start && s.test.end===t.end
    && s.curve.length===r.curve.length && s.curve.every((v,i)=>v[0]===r.curve[i][0]));
  const compare=[r,...peers.slice(0,2)];
  const colors=['#00836c','#cd811e','#7364c6'];
  const series=compare.map((s,i)=>({name:label(s),color:colors[i],values:s.curve.map(v=>v[1])}));
  if(new Set(series.map(s=>s.name)).size<series.length) series.forEach((s,i)=>s.name=compare[i].name);
  series.push({name:'持有基准',color:'#8d9da7',dash:true,values:r.curve.map(v=>v[2])});
  $('legend').innerHTML=series.map(s=>'<span class="key"><i style="border-color:'+s.color+(s.dash?';border-top-style:dashed':'')+
    '"></i>'+escapeHTML(s.name)+' <b>'+pct(s.values[s.values.length-1]-1)+'</b></span>').join('');
  $('caption').textContent='初始净值 1.00 · '+(peers.length?'对比当前列表同系列、同区间的 '+compare.length+' 组参数':'当前策略与同期标的对比')+' · 回撤按底层 K 线收盘计算';
  redraw=()=>draw(r.curve.map(v=>v[0]),series);
  redraw();
}

function draw(dates, series){
  const box=$('chart'), w=box.clientWidth, h=box.clientHeight;
  if(!w || !dates.length) return;
  const values=series.flatMap(s=>s.values);
  const lo=Math.min(...values,1), hi=Math.max(...values,1);
  const step=Math.max(0.01,10**Math.floor(Math.log10((hi-lo||0.1)/4)));
  const dy=Math.ceil((hi-lo||0.1)/4/step)*step;
  const bottom=Math.floor(lo/dy)*dy, top=Math.ceil(hi/dy)*dy || dy;
  const span=top-bottom||dy, n=dates.length-1;
  const x=i=>42+(w-55)*i/(n||1), y=v=>10+(h-40)*(1-(v-bottom)/span);
  let svg='<svg width="100%" height="100%" role="img" aria-label="留后期净值折线图" font-size="11" fill="#6b7c83">';
  for(let j=0;j<=Math.round(span/dy);j++){
    const v=bottom+dy*j;
    svg+='<text x="0" y="'+(y(v)+4)+'">'+v.toFixed(2)+'</text><path d="M42 '+y(v)+'H'+(w-13)+'" stroke="#e8edef"/>';
  }
  const ticks=w>500?5:3;
  for(let j=0;j<=ticks;j++){
    const i=Math.round(j*n/ticks);
    svg+='<text text-anchor="'+(j===0?'start':j===ticks?'end':'middle')+'" x="'+x(i)+'" y="'+(h-8)+'">'+
      escapeHTML(dates[i].slice(0,n<150?10:7))+'</text>';
  }
  for(const s of [...series].reverse()){
    const path=s.values.map((v,i)=>(i?'L':'M')+x(i).toFixed(1)+' '+y(v).toFixed(2)).join('');
    svg+='<path fill="none" stroke="'+s.color+'" stroke-width="'+(s===series[0]?2.2:1.5)+'" stroke-linejoin="round" '+
      (s.dash?'stroke-dasharray="4 4"':'')+' d="'+path+'"/>';
  }
  box.innerHTML=svg+'<line stroke="#657b82" y1="5" y2="'+(h-30)+'" stroke-dasharray="3 3" visibility="hidden"/></svg><div class="tip" hidden></div>';
  const tip=box.lastChild, line=box.querySelector('line');
  box.onpointermove=ev=>{
    const i=Math.max(0,Math.min(n,Math.round((ev.clientX-box.getBoundingClientRect().left-42)*n/(w-55))));
    for(const k of ['x1','x2']) line.setAttribute(k,x(i));
    line.setAttribute('visibility','visible');
    tip.hidden=false;
    tip.textContent=dates[i].slice(0,16)+'\n'+series.map(s=>s.name.slice(0,18)+'   '+s.values[i].toFixed(4)).join('\n');
    tip.style.left=Math.max(0,x(i)+tip.offsetWidth+12>w?x(i)-tip.offsetWidth-10:x(i)+10)+'px';
  };
  box.onpointerleave=()=>{tip.hidden=true;line.setAttribute('visibility','hidden')};
}
new ResizeObserver(()=>redraw?.()).observe($('chart'));
$('tabs').onclick=e=>{
  const tab=e.target.closest('button');
  if(tab) chooseFilter(tab.dataset.group);
};
$('rows').onclick=e=>{
  const tr=e.target.closest('tr');
  if(!tr) return;
  selected=visible[+tr.dataset.index].id;
  render();
  if(e.detail===0) $('rows').querySelector('.active button').focus();
  if(innerWidth<750) $('focus').scrollIntoView({block:'start'});
};
$('venue').onchange=$('one').onchange=$('sort').onchange=$('search').oninput=()=>chooseFilter(pool);
$('download').onclick=()=>{
  const columns=['当前排名','分组','策略','系列 ID','规则 ID','市场','留后起点','留后终点','稳健性','平仓笔数','留后收益','最大回撤','剔除最佳后','原文','复核编号','规则序号','盈利段数','对照标的','对照收益','对照笔数','附加检验'];
  const rows=visible.map((r,i)=>[r.rank===null?'':i+1,pools[r.pool],r.name,r.family,r.id,market(r),r.test.start,r.test.end,r.checks.points,
    r.test.trades,r.test.total,r.test.drawdown,r.test.ex_best,r.evidence.source,r.evidence.run,r.evidence.number,
    r.validation.wins,r.validation.peer?.symbol,r.validation.peer?.results[0].total,r.validation.peer?.results[0].trades,r.validation.passed]);
  const quote=v=>'"'+(typeof v==='string'&&/^\s*[=+@-]/.test(v)?"'":'')+String(v??'').replaceAll('"','""')+'"';
  const csv=[columns,...rows].map(row=>row.map(quote).join(',')).join('\r\n');
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));
  link.download='策略库.csv';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
async function load(){
  try{
    const response=await fetch('/api/library');
    if(!response.ok) throw Error();
    const data=await response.json();
    items=data.items;
    if(!selected) selected=items.find(r=>r.history.some(e=>e.run===location.hash.slice(1)))?.id;
    $('summary').textContent=new Set(items.map(r=>r.family)).size+' 个策略系列　·　'+items.length+' 组规则　·　'+
      items.filter(r=>r.pool==='quality').length+' 组进入优质池';
    $('errors').hidden=!data.rejected.length;
    $('errors').textContent='以下记录未通过文件或重算校验，已排除　'+data.rejected.map(e=>e.run).join('、');
    render();
    if(location.hash && items.some(r=>r.history.some(e=>e.run===location.hash.slice(1))))
      $('focus').scrollIntoView({block:'start'});
  }catch{
    $('summary').textContent='策略库加载失败，请检查本地服务并刷新。';
  }
}
load();
window.addEventListener('pageshow',e=>{if(e.persisted)load()});
