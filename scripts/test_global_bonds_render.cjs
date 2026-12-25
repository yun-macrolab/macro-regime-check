// 해외 채권(site/global_bonds.js · global_bonds_data.js) — 아주 작은 가짜 DOM 위에서 실제 자료를 그려 본다. 네트워크 불필요.
// 실행: node --test scripts/test_global_bonds_render.cjs
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const read=n=>fs.readFileSync(path.join(__dirname,'../site',n),'utf8');
const PAGE=read('index.html');

class El {
 constructor(tag){this.tag=tag;this.kids=[];this.attrs={};this.hidden=true;}
 append(...xs){for(const x of xs)this.kids.push(typeof x==='string'?{text:x}:x);}
 replaceChildren(...xs){this.kids=[];this.append(...xs);}
 setAttribute(k,v){this.attrs[k]=String(v);}
 get textContent(){return this.kids.map(k=>k instanceof El?k.textContent:k.text).join('');}
}
const walk=(n,f,out=[])=>{if(n instanceof El){if(f(n))out.push(n);n.kids.forEach(k=>walk(k,f,out));}return out;};
const links=n=>walk(n,x=>x.tag==='a').map(a=>a.attrs.href);
function load(change){
 const wrap=new El('section'),el=(tag,attrs,...kids)=>{const n=new El(tag);for(const [k,v] of Object.entries(attrs||{}))n.setAttribute(k,v);for(const c of kids)if(c!==null&&c!==undefined)n.append(c);return n;};
 const sc={window:{},el,setTimeout:()=>0,document:{getElementById:id=>id==='global-bonds-wrap'?wrap:null}};
 vm.createContext(sc);
 vm.runInContext(read('global_bonds_data.js'),sc);
 if(change)change(sc.window.GLOBAL_BONDS);
 vm.runInContext(read('global_bonds.js'),sc);
 return {api:sc.window.GlobalBonds,data:sc.window.GLOBAL_BONDS,wrap};
}

test('the evening front shows the entry summary, the way in and the original',()=>{
 const {api,data,wrap}=load();
 assert.equal(api.setView('evening',''),false);                      // 저녁판은 그대로 아래에 그려진다
 assert.equal(wrap.hidden,false);
 const text=wrap.textContent;
 for(const s of ['23,000','21,000','6,100','5,500','−600','1,700','−200','그대로','억 엔','2027년 1~3월','자동 갱신이 아닙니다',data.entries[0].published,data.entries[0].posted])assert.ok(text.includes(s),s);
 assert.ok(links(wrap).includes('#evening/global/'+data.entries[0].id));
 assert.ok(links(wrap).includes('https://www.boj.or.jp/mopo/mpmdeci/mpr_2026/mpr261225a.pdf'));
});

test('a past edition never shows what was posted after it',()=>{
 const {api,wrap}=load();
 for(const day of ['2026-12-24','2026-12-25']){api.setView('evening',day);assert.equal(wrap.hidden,true,day);assert.equal(wrap.textContent,'');}
 api.setView('evening','2026-12-28');assert.equal(wrap.hidden,false);
 const later=load(d=>d.entries.unshift({...d.entries[0],id:'later',title:'나중 항목',posted:'2027-02-01'}));
 later.api.setView('evening','2026-12-28');assert.ok(!later.wrap.textContent.includes('나중 항목'));
 later.api.setView('evening','');assert.ok(later.wrap.textContent.includes('나중 항목'));
});

test('other screens keep the section closed and a broken file does not throw',()=>{
 const {api,wrap}=load();
 api.setView('all','');assert.equal(wrap.hidden,true);
 const bad=load(d=>{d.entries=[{posted:'2026-12-26'}];});
 assert.equal(bad.api.setView('evening','global'),false);assert.equal(bad.wrap.hidden,true);
});

test('the full screen draws every maturity, both sides, dates and an unobserved result',()=>{
 const {api,data,wrap}=load();
 assert.equal(api.setView('evening','global'),true);
 const rows=walk(wrap,n=>n.tag==='tr').slice(1);
 assert.equal(rows.length,8);
 assert.ok(rows[0].textContent.includes('−2,000−8.7%'));
 const text=wrap.textContent;
 for(const s of ['해석과 반론','다음에 확인할 지표','2027-01-07(목)','2027-01-14(목)','2027-01-29(금)','관찰 예정','참고할 분석','실시간 정보가 아닙니다','AI(Claude)','실제 매입액이 아니고'])assert.ok(text.includes(s),s);
 assert.ok(!/undefined|NaN|\[object|준비 ?중/.test(text));
 assert.equal(data.entries[0].korea.result,null);
 assert.ok(links(wrap).includes('#evening'));
});

test('numbers add up to the published total and the arithmetic in the text holds',()=>{
 for(const e of load().data.entries){
  const total=e.rows.find(r=>r.total),parts=e.rows.filter(r=>!r.total);
  for(const k of ['from','to'])assert.equal(parts.reduce((n,r)=>n+r[k],0),total[k],e.id+' '+k);
  assert.ok(e.posted>=e.published);
 }
 const cut=load().data.entries.find(e=>e.id==='boj-2027q1').rows.slice(2,5).reduce((n,r)=>n+r.from-r.to,0);
 assert.equal(cut,1800);
});

test('rechecked claims carry their arithmetic and the two press views stay links and focus only',()=>{
 const {api,data,wrap}=load();
 api.setView('evening','global');
 for(const c of data.checks)for(const line of c.calc){                     // "가 ÷ 나 = 다" 식을 다시 계산한다
  const m=/([\d,]+)[^\d,÷]*÷[^\d,÷]*([\d,]+)[^=]*= ([\d.]+)(%|배)/.exec(line);
  if(!m)continue;
  const [a,b]=[m[1],m[2]].map(x=>Number(x.replaceAll(',','')));
  assert.equal((a/b*(m[4]==='%'?100:1)).toFixed(m[3].split('.')[1].length),m[3],line);
 }
 assert.equal(data.checks.flatMap(c=>c.calc).filter(t=>t.includes('÷')).length,5);
 assert.equal(133234-125286,7948);assert.equal(7948-3875,4073);
 const text=wrap.textContent;
 for(const s of ['보증하거나 추천하지 않습니다','94.0%','4,073','기사 전문은 읽지 않았고','168.5조 엔','잔액 기준이 아니다'])assert.ok(text.includes(s),s);
 assert.equal(walk(wrap,n=>n.tag==='details').length,data.checks.length);
});

test('outside links are plain https links, no embeds, no empty analyst cards',()=>{
 const {api,data,wrap}=load();
 api.setView('evening','global');
 for(const a of walk(wrap,n=>n.tag==='a'&&!n.attrs.href.startsWith('#'))){
  assert.match(a.attrs.href,/^https:\/\//);assert.equal(a.attrs.rel,'noopener noreferrer');assert.equal(a.attrs.target,'_blank');
 }
 assert.equal(walk(wrap,n=>['img','iframe','script'].includes(n.tag)).length,0);
 for(const a of data.analysts)for(const k of ['name','who','whoUrl','topic','gist','url','date','checked','x'])assert.ok(a[k],k);
 const none=load(d=>{d.analysts=[];});none.api.setView('evening','global');
 assert.ok(!none.wrap.textContent.includes('참고할 분석'));
 const odd=load(d=>{d.entries[0].proof[0].url='java'+'script:x';});odd.api.setView('evening','global');
 assert.ok(links(odd.wrap).every(h=>/^(https:|#)/.test(h)));
});

test('the page wires the section, the scripts in order, the title and the command',()=>{
 assert.ok(PAGE.includes('<section id="global-bonds-wrap" hidden'));
 assert.ok(PAGE.indexOf('id="global-bonds-wrap"')<PAGE.indexOf('id="evening-wrap"'));
 assert.ok(PAGE.includes('<script src="global_bonds_data.js"></script>\n<script src="global_bonds.js"></script>'));
 assert.ok(PAGE.includes('window.GlobalBonds?.setView(activeView, viewArg)'));
 assert.ok(PAGE.includes('? ["evening/global"]'));
 const css=read('global_bonds.css').replace(/\/\*[\s\S]*?\*\//g,'');
 assert.doesNotMatch(css,/#[0-9a-fA-F]{3,8}\b|rgba?\(|url\(|!important/);   // 색은 dashboard.css의 변수만
});
