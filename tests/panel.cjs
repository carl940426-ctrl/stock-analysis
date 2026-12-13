const assert=require('node:assert/strict'),vm=require('node:vm');
const html=require('fs').readFileSync('index.html','utf8');
let Desk;
const ctx={HTMLElement:class{attachShadow(){}},customElements:{get(){},define(k,c){Desk=c}},AbortSignal,URL,TextEncoder};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],ctx);
const d=new Desk(),feed={isConnected:true};
d.root=q=>q==='#feed'?feed:{};
d.current=()=>({symbol:d.symbol,name:'台積電'});
ctx.fetch=async()=>({ok:true,json:async()=>({symbol:d.symbol,checked:'2026-12-13T09:30',news:[{title:d.symbol+'<x>',source:'報',at:'2026',link:'https://news.google.com/demo'}]})});
(async()=>{
assert.match(d.marketPanel(),/webFilter/);
await d.loadMarket();assert.match(feed.innerHTML,/2330&lt;x&gt;/);
d.webFilter='xyz';d.showFeed();assert.match(feed.innerHTML,/沒有符合/);
d.webFilter='';d.symbol='2317';await d.loadMarket();assert.match(feed.innerHTML,/2317/);
ctx.fetch=async()=>{throw Error()};await d.loadMarket(true);assert.match(feed.textContent,/無法取得/);
console.log('Panel checks passed');
})();
