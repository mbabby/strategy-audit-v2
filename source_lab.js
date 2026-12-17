'use strict';
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct=x=>Number.isFinite(x)?'<span class="'+(x<0?'loss':'ok')+'">'+(100*x).toFixed(2)+'%</span>':'—';
const label={verified:'已提取信号',skip:'跳过',deferred:'未深读',duplicate:'重复',error:'出错'};
const anchor=(url,text)=>/^https:\/\/(github\.com|arxiv\.org)\//.test(url)?'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(text)+' ↗</a>':esc(text);
let data,b,timer;
function displaySpec(s){
  return ({sma:'简单均线',ema:'指数均线',rsi:'RSI'})[s.kind.split('_')[0]]+' '+s.fast+'/'+(s.slow||s.lower+'–'+s.upper)+(s.kind.endsWith('cross')?' 交叉':s.slow?' 状态':'');
}
function sources(){
  const hits=b.rows.filter(r=>(!$('source').value||r.kind===$('source').value)&&(!$('status').value||r.status===$('status').value));
  $('rows').innerHTML=hits.map(r=>{
    const detail=r.strict?.status==='accepted'?'通过汇总核对':(r.strict?.reason||'尚无严格复核结果');
    return '<div class="sources"><div>'+anchor(r.url,r.title)+'<small>'+(r.kind==='paper'?'arXiv · ':'GitHub · ')+esc(r.revision?.slice(0,15))+'</small><small>'+esc((r.locators||[]).join(' · '))+'</small></div>'+
      '<div><span class="badge '+esc(r.status)+'">'+esc(label[r.status])+'</span><small>'+esc(r.signal?displaySpec(b.specs[r.signal]):'')+'</small></div><div><p>'+esc(r.reason)+'</p>'+
      '<details><summary>原文复核与证据</summary>'+esc(detail)+'<br>'+esc((r.marks||[]).join(' / '))+'<br>SHA-256　'+esc(r.doc)+'</details></div></div>';
  }).join('')||'<p class="pad">没有符合条件的来源。</p>';
}
function trials(){
  const val=r=>r.error?-Infinity:$('sort').value==='edge'?r.edge:r.test[$('sort').value];
  const rows=b.experiments.filter(r=>!$('asset').value||r.symbol===$('asset').value).sort((a,b)=>val(b)-val(a));
  const ok=rows.filter(r=>!r.error);
  $('counts').textContent=ok.length+' 组完成　·　'+ok.filter(r=>r.edge>0).length+' 组跑赢持有　·　'+ok.filter(r=>r.adjusted<.05).length+' 组校正后显著　·　'+(rows.length-ok.length)+' 组跳过';
  const body=rows.map(r=>{
    const links=b.rows.filter(v=>v.signal===r.id);
    const title=esc(displaySpec(b.specs[r.id]))+'<small>'+links.map((v,i)=>anchor(v.url,(v.kind==='paper'?'论文':'源码')+' '+(i+1))).join('　')+'</small>';
    const cells=[title,esc(r.symbol)];
    const stats=r.error?'<td class="loss" colspan="7">'+esc(r.error)+'</td>':
      [pct(r.test.total),pct(r.test.benchmark),pct(r.edge),pct(r.test.drawdown),r.test.trades,pct(r.stress.total),r.adjusted.toFixed(3)].map(x=>'<td>'+x+'</td>').join('');
    return '<tr>'+cells.map(x=>'<td>'+x+'</td>').join('')+stats+'</tr>';
  }).join('');
  $('trials').innerHTML=rows.length?'<table><thead><tr>'+['信号 / 原始出处','标的','累计收益','持有收益','超额','最大回撤','平仓','20 bp 收益','校正 p 值'].map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+body+'</tbody></table>':'<p class="pad">没有可独立计算的信号。</p>';
}
function render(){
  b=data.batches.find(r=>r.batch===$('cohort').value)||data.overall;
  if(b.error){$('message').textContent=b.error;b=data.overall;}
  const s=b.summary;
  $('summary').innerHTML=[['读取成功',s.read+' / '+s.links],['模型深读',s.reviewed],['可核查的信号来源',s.signals],['去重信号',s.unique],['原文汇总通过',s.strict]].map(([k,v])=>'<div class="panel"><small>'+k+'</small><strong>'+v+'</strong></div>').join('');
  $('cases').innerHTML=b.cases.map(r=>'<div class="case"><b>'+anchor(r.source,r.name+' · 逐笔核对')+'</b>　'+r.same_prices+' / '+r.reference+' 笔日期与价格相符。仅扣佣金 '+pct(r.fees_only)+'，计入双边滑点 '+pct(r.with_slippage)+'，差 '+r.drag_pp.toFixed(2)+' 个百分点。<br>以作者同日收盘成交假设核对代码与净值，仅用于查错。</div>').join('');
  const current=$('asset').value;
  $('asset').innerHTML='<option value="">全部标的</option>'+[...new Set(b.experiments.map(r=>r.symbol))].map(k=>'<option>'+esc(k)+'</option>').join('');
  $('asset').value=current||'';
  sources();trials();
}
async function load(){
  clearTimeout(timer);
  try{
    const res=await fetch('/api/sources');if(!res.ok)throw Error('证据读取失败');
    data=await res.json();
    const current=$('cohort').value;
    $('cohort').innerHTML='<option value="all">最近批次汇总</option>'+data.batches.map(d=>'<option value="'+esc(d.batch)+'">'+esc(d.batch==='pilot'?'首批联合研究':d.batch)+' · '+(d.rows?.length||0)+' 条</option>').join('');
    $('cohort').value=current||'all';
    const p=data.progress;
    $('message').textContent=data.active?(p?.stage||'自动研究中')+(p?.total?'　'+p.done+' / '+p.total:''):p?.error?'任务中断　'+p.error:data.batches.some(v=>v.error)?'部分批次未通过指纹检查，未汇总。':'';
    $('go').disabled=data.active;
    render();
    if(data.active)timer=setTimeout(load,4000);
  }catch(e){$('message').textContent='无法加载数据，请检查本地服务。';}
}
$('cohort').onchange=render;$('source').onchange=$('status').onchange=sources;
$('asset').onchange=$('sort').onchange=trials;
$('run').onsubmit=async e=>{
  e.preventDefault();$('go').disabled=true;
  try{
    const args={kind:$('kind').value,limit:Number($('limit').value),reviews:Number($('reviews').value),page:Number($('page').value)};
    const res=await fetch('/api/sources',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args)});
    if(!res.ok)throw Error((await res.json()).error||'启动失败');
    $('message').textContent='正在下载公开材料…';timer=setTimeout(load,1200);
  }catch(e){$('message').textContent=e.message;$('go').disabled=false;}
};
load();
