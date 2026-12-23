// node feats2.js practice|exam -> /tmp/big_<group>.json
const fs=require('fs'),P=require('/home/claude/fix/assets/pdf-reader.js');const G=process.argv[2],out=[],C={};const c=k=>C[k]=(C[k]||0)+1;
const day=s=>Date.parse(s+'T00:00:00Z');
function pl(t,unit){for(const p of ((t.r.extra||{}).pl||[])){const L=P.lines(p.words.map(w=>({t:w[0],x0:w[1],y0:w[2],x1:w[3],y1:w[4]})));const width=Math.max(...p.words.map(w=>w[3]));const get=re=>{for(const l of L){const lab=l.w.filter(w=>w.x0<width*.55&&/[a-z]/i.test(w.t)).map(w=>w.t).join(' ').toLowerCase();if(!re.test(lab))continue;const v=l.w.filter(w=>w.x0>width*.45&&/\d/.test(w.t)).map(w=>P.number(w.t)).filter(v=>v!==null);const u=v.filter(x=>Math.abs(x)>=100||v.length<=2);if(u.length>=2)return u[u.length-2]*unit}return null};
 const r={turn:get(/^\W*(group |total )?(turnover|revenue)/),pbt:get(/before (income )?tax/)};if(r.turn!==null||r.pbt!==null)return r}return{turn:null,pbt:null}}
for(const l of fs.readFileSync('/home/claude/bigx/big2.jsonl','utf8').trim().split('\n')){const t=JSON.parse(l);if(t.set!=='big'||t.group!==G)continue;const y=t.y?'failed':'going';c(y+' picked');if(t.r.err||t.r.err2){c(y+' no accounts');continue}
 if(!(t.r.filed<t.before)||day(t.before)-day(t.r.filed)>366*864e5){c(y+' accounts over a year old');continue}if(!t.r.ok){c(y+' PDF refused');continue}
 const p=t.r.words.find(p=>p.page===t.r.page)||t.r.words.at(-1),W=p.words.map(w=>({t:w[0],x0:w[1],y0:w[2],x1:w[3],y1:w[4]}));const q=P.parseBalanceSheet(W,{madeUp:t.r.madeUp});if(!q.ok){c(y+' PDF refused');continue}const z=P.parseBalanceSheet(W,{madeUp:t.r.madeUp,swap:true});
 c(y+' used');out.push({co:t.company,y:t.y,m:t.match,cat:t.category,sic:t.sics,filed:t.r.filed,made:t.r.madeUp,before:t.before,cur:q.currency,b:q.balanceSheet,p:z.ok?z.balanceSheet:null,...pl(t,q.unit||1),mu:(t.r.extra||{}).mu||0})}
fs.writeFileSync('/tmp/big_'+G+'.json',JSON.stringify(out));if(G==='practice'||process.argv[3])console.log(C);
const big=out.filter(r=>(r.b.fixed||0)+(r.b.current||0)>=7.5e6);console.log(G,'big failed',big.filter(r=>r.y).length,'big going',big.filter(r=>!r.y).length);
