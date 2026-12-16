'use strict';
const $=key=>document.getElementById(key);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct=x=>Number.isFinite(x)?'<span class="'+(x<0?'loss':'gain')+'">'+(100*x).toFixed(2)+'%</span>':'—';
function table(id,titles,rows){
  $(id).innerHTML=rows.length?'<table><thead><tr>'+titles.map(t=>'<th>'+t+'</th>').join('')+'</tr></thead><tbody>'+
    rows.map(values=>'<tr>'+values.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table>':'<div class="heading">没有对应记录。股票快照可用 python3 build_equities.py 构建。</div>';
}
function display({feeds,replay,controls}){
  const accepted=replay.filter(r=>r.identity);
  const unique=new Set(accepted.map(r=>r.identity));
  $('state').textContent='行情截止 2026-11-30　·　点击规则查看原文复核报告';
  $('cards').innerHTML=[['快照校验通过',feeds.filter(r=>!r.error).length+' / '+feeds.length],['旧规则通过汇总核对',accepted.length+' / '+replay.length],['通过后去重',unique.size+' 条'],['旧规则进入优质池',new Set(accepted.filter(r=>r.pool==='quality').map(r=>r.identity)).size+' 条']].map(([k,v])=>'<div class="panel"><small>'+k+'</small><strong>'+v+'</strong></div>').join('');
  $('replaySection').hidden=!replay.length;
  const seen=new Set();
  table('replay',['版本','策略 / 提取方式','原文累计','本机累计','平仓笔数','留后收益','处理结果'],replay.map(r=>{
    const link=r.report&&/^\d{8}-\d{6}-[0-9a-f]{8}$/.test(r.run);
    const name=link?'<a href="/'+r.run+'/report.html">'+esc(r.name)+' ↗</a>':esc(r.name||r.old);
    const reason=r.reason?esc(r.reason):seen.has(r.identity)?'同规则，合并来源':({watch:'观察池',unrated:'未评分',quality:'优质池'}[r.pool]||'—');
    seen.add(r.identity);
    return [esc(r.version),name+'<small>'+esc(r.parser)+'</small>',pct(r.claim/100),pct(r.total),esc(r.trades??'—'),pct(r.test_trades?r.test:null),reason];
  }));
  function update(){
    const venue=$('venue').value;
    const matches=r=>!venue||r.venue===venue;
    table('feeds',['市场','代码','起始日','截止日','记录数','检查结果'],feeds.filter(matches).map(r=>{
      const note=r.error?esc(r.error):r.compared?r.compared+' 个完整日比对，OHLC 差异 '+r.mismatches.length+' 天。小时线仍缺 '+r.gaps+' 根':r.funding?r.funding+' 次资金费结算':'交易日与基准一致';
      return [esc(r.venue),esc(r.symbol),esc(r.start),esc(r.end),esc(r.count)+'<div class="meter"><i style="width:'+Math.min(100,(r.count||0)/(r.funding?60624:8517)*100)+'%"></i></div>',note];
    }));
    const rows=controls.filter(r=>matches(r)&&r.rule===$('rule').value);
    const ok=rows.filter(r=>!r.error);
    $('stats').textContent=ok.length+' 组完成，'+ok.filter(r=>r.total>r.benchmark).length+' 组跑赢买入持有，'+(rows.length-ok.length)+' 组跳过';
    table('controls',['市场','代码','累计收益','持有收益','最大回撤','平仓笔数','结果'],rows.map(r=>
      [esc(r.venue),esc(r.symbol),pct(r.total),pct(r.benchmark),pct(r.drawdown),esc(r.trades??'—'),esc(r.error||(r.total>r.benchmark?'跑赢持有':'未跑赢持有'))]));
  }
  $('venue').onchange=$('rule').onchange=update;
  update();
}
fetch('/api/markets').then(r=>r.json()).then(display).catch(()=>{$('state').textContent='行情校验未完成，请检查本地快照和服务日志。';});
