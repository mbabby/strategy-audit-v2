'use strict';
const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const labels={all:'全部',accepted:'通过复核',extracting:'提取中',queued:'待提取',deferred:'待下批',skip:'已跳过',duplicate:'重复',error:'运行失败'};
const stages={index:'读取公开索引',reading:'筛选证据',research:'提取与回测',done:'批次完成',failed:'批次失败'};
const phases={prefilter:'初筛',extraction:'规则提取',claims:'原文业绩',evidence:'引文',data:'行情',comparison:'结果对照',market:'市场',dates:'日期',rules:'规则',execution:'计算',fetch:'读取',research:'复核'};
let batches=[],overall,selected='',filter='all',timer,busy=false;
function source(row){
  const url=new URL(row.url);
  if(url.protocol!=='https:') return '';
  const github=url.hostname==='raw.githubusercontent.com';
  const title=github?url.pathname.split('/').slice(1,3).join(' / '):decodeURIComponent(url.pathname.split('/').filter(Boolean).pop()).replaceAll('-',' ');
  return '<div><a target="_blank" rel="noopener noreferrer" href="'+esc(url.href)+'">'+esc(title)+' ↗</a><small>'+(github?'GitHub · README':esc(url.hostname))+'</small></div>';
}
function list(b){
  const counts=b.summary.counts;
  $('filters').innerHTML=Object.keys(labels).filter(k=>k==='all'||counts[k]).map(k=>
    '<button data-filter="'+k+'" aria-pressed="'+(k===filter)+'">'+labels[k]+' '+(k==='all'?b.rows.length:counts[k])+'</button>').join('');
  const query=$('query').value.toLowerCase().trim();
  const rows=b.rows.filter(r=>(filter==='all'||filter===r.status)&&
    (r.url+' '+r.url.replaceAll('-',' ')+' '+(r.reason||'')).toLowerCase().includes(query));
  const keys=Object.keys(labels);
  rows.sort((a,b)=>keys.indexOf(a.status)-keys.indexOf(b.status));
  $('list').innerHTML=rows.map(r=>{
    const badge=({accepted:'quality',error:'error',deferred:'watch',extracting:'quality'})[r.status]||'';
    const note=r.status==='accepted'?r.kept+' 组通过 · <a href="/#'+esc(r.run)+'">原文与附加检验 →</a>':
      esc((r.phase?(phases[r.phase]||r.phase)+' · ':'')+(r.reason||'等待复核结果'));
    return '<div class="item"><span class="badge '+badge+'">'+labels[r.status]+'</span>'+source(r)+'<div class="reason">'+note+'</div></div>';
  }).join('')||'<p class="explain">暂无匹配的链接。</p>';
}
function render(){
  const combined=batches.length>0 && (selected==='all'||(!selected&&!busy));
  const b=combined?overall:(batches.find(r=>r.id===selected)||batches[0]);
  $('batches').hidden=!b;
  $('batches').innerHTML='<option value="all">全部批次 · 链接去重</option>'+batches.map(r=>'<option value="'+esc(r.id)+'">'+({cn:'A 股',us:'美股',crypto:'加密',daily:'日线专题'}[r.universe]||'加密')+' · '+new Date(r.started).toLocaleString('zh-CN',{hour12:false})+' · '+r.selected+' 条</option>').join('');
  if(!b){
    $('context').textContent='开始发现后，页面会显示筛选进度和每条来源的处理依据。';
    $('progress').firstChild.style.width='0%';
    return;
  }
  $('batches').value=b.id;
  const s=b.summary,c=s.counts, done=['done','failed'].includes(b.stage);
  $('stage').textContent=(!done&&(!busy||b!==batches[0])?'运行中断':stages[b.stage])+' · 已处理 '+b.rows.length+' / '+b.selected;
  const progress=done?1:b.stage==='research'?1-0.5*((c.queued||0)+(c.extracting||0))/Math.max(1,b.models):b.rows.length/Math.max(1,b.selected)*0.5;
  $('progress').firstChild.style.width=progress*100+'%';
  if(combined) $('stage').textContent=b.total+' 批 · 按每个链接最近结果统计';
  const metrics=[combined?['去重链接',b.selected]:['索引匹配',b.found],['读取成功',s.fetched],['完成提取',s.extracted],['已跳过',c.skip||0],['复核通过 · 组',s.accepted],['优质池 · 组',s.quality]];
  $('stats').innerHTML=metrics.map(([name,n])=>'<div class="stat panel"><small>'+name+'</small><b>'+n+'</b></div>').join('');
  const main=(combined?'':'已知链接 '+(b.known||0)+' 条　·　模型上限 '+b.models+' 次　·　')+'提取规则 '+s.rules+' 组　·　读取或复核失败 '+(c.error||0)+' 条';
  const counts=Object.entries(s.phases).map(([k,n])=>(phases[k]||k)+'跳过 '+n).join('　·　');
  $('context').textContent=[main,counts,...b.issues.map(x=>x.index+' · '+x.reason)].filter(Boolean).join('　｜　');
  if(!c[filter]) filter='all';
  list(b);
}
function error(e){
  $('errors').hidden=false;
  $('errors').textContent=e.message;
}
async function refresh(){
  clearTimeout(timer);
  try{
    const response=await fetch('/api/discovery');
    if(!response.ok) throw Error('读取批次失败');
    const data=await response.json();
    batches=data.batches;
    overall=data.overall;
    busy=data.active;
    $('start').disabled=busy;
    $('start').textContent=busy?'正在发现…':'开始发现 →';
    render();
    if(busy) timer=setTimeout(refresh,3000);
  }catch(e){error(e);timer=setTimeout(refresh,6000)}
}
$('batches').onchange=e=>{selected=e.target.value;filter='all';render()};
$('query').oninput=render;
$('filters').onclick=e=>{if(e.target.dataset.filter){filter=e.target.dataset.filter;render()}};
$('settings').onsubmit=async e=>{
  e.preventDefault();
  if(busy) return;
  $('start').disabled=true;
  $('errors').hidden=true;
  const args=Object.fromEntries(['limit','models','page'].map(k=>[k,Number($(k).value)]));
  try{
    const res=await fetch('/api/discovery',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...args,universe:$('universe').value})});
    const result=await res.json();
    if(!res.ok) throw Error(result.error||'启动失败');
    selected='';filter='all';$('query').value='';
  }catch(e){error(e)}
  timer=setTimeout(refresh,500);
};
refresh();
