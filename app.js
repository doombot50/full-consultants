{
const D=window.D;
const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const money=n=>n>=999500?"$"+(n/1e6).toFixed(2)+"M":n>=1e4?"$"+Math.round(n/1e3)+"K":"$"+Math.round(n).toLocaleString();
const cents=n=>"$"+n.toLocaleString("en-US",{minimumFractionDigits:n%1?2:0,maximumFractionDigits:2});
const slug=s=>s.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"");
const LV=Object.fromEntries(D.levels),LVK=D.levels.map(l=>l[0]);
// What a firm's payments were mostly described as (build.py: mixes.py).
const ROLE={poll:"polling",mail:"mail",media:"TV and radio",digital:"digital",field:"field",fundraising:"fundraising",general:"general consulting"};
const LVC={federal:"#7a4fb0",statewide:"#2346a8",legislative:"#3d8fd1",judicial:"#b8860b",city:"#1d7a5f",ballot:"#c2571a",local:"#8a8378"};
const bySlug={};D.firms.forEach((f,i)=>{f.i=i;f.s=slug(f.n);bySlug[f.s]=i});
D.eng.forEach((e,i)=>e.i=i);
const engByFirm=D.firms.map(()=>[]);D.eng.forEach(e=>engByFirm[e.f].push(e));
const years=[...new Set(D.races.map(r=>r.y))].sort((a,b)=>a-b);

// State
const S={f:[],p:"dem",lv:new Set(LVK),res:"any",y0:years[0],y1:years[years.length-1],u:false,t:false};

function partyOk(e){return S.p==="all"||(S.p==="dem"?e.ds:!e.ds&&e.p!=="DEM")}
function engOk(e){
 if(!partyOk(e)) return false;
 if(e.r===null){ if(!S.u) return false; return e.y1>=S.y0&&e.y0<=S.y1 }
 const r=D.races[e.r];
 return S.lv.has(r.lv)&&r.y>=S.y0&&r.y<=S.y1&&(S.res==="any"||e.ok===(S.res==="Won"?1:0));
}

// Firm picker
const q=$("q"),opts=$("opts");let hi=-1,shown=[];
function suggest(){
 const t=q.value.trim().toLowerCase(),min=+$("min").value;
 const words=t.split(/\s+/).filter(Boolean);
 shown=D.firms.filter(f=>!S.f.includes(f.i)&&f.a>=min&&words.every(w=>f.n.toLowerCase().includes(w))).sort((a,b)=>b.nr-a.nr||b.ad-a.ad).slice(0,40);
 hi=shown.length?0:-1;
 opts.innerHTML=shown.map((f,k)=>`<li role="option" id="o${k}" data-i="${f.i}" aria-selected="${k===hi}"><span>${esc(f.n)}</span><span class="meta">${f.nr} race${f.nr===1?"":"s"} · ${money(f.a)}</span></li>`).join("")||'<li aria-disabled="true"><span class="meta">No firm matches</span></li>';
 opts.hidden=false;q.setAttribute("aria-expanded","true");
}
function closeList(){opts.hidden=true;q.setAttribute("aria-expanded","false")}
function add(i){if(S.f.includes(i))return;if(S.f.length>=4)S.f.shift();S.f.push(i);q.value="";closeList();update()}
q.addEventListener("input",suggest);q.addEventListener("focus",suggest);
q.addEventListener("keydown",e=>{
 if(opts.hidden&&e.key==="ArrowDown"){suggest();return}
 if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();if(!shown.length)return;hi=(hi+(e.key==="ArrowDown"?1:-1)+shown.length)%shown.length;[...opts.children].forEach((li,k)=>li.setAttribute("aria-selected",k===hi));opts.children[hi].scrollIntoView({block:"nearest"});q.setAttribute("aria-activedescendant","o"+hi)}
 else if(e.key==="Enter"&&hi>=0&&shown[hi]){e.preventDefault();add(shown[hi].i)}
 else if(e.key==="Escape")closeList();
});
opts.addEventListener("mousedown",e=>{const li=e.target.closest("li[data-i]");if(li){e.preventDefault();add(+li.dataset.i)}});
document.addEventListener("click",e=>{if(!e.target.closest(".combo"))closeList()});
$("min").addEventListener("change",()=>{if(!opts.hidden)suggest()});

// Filters
$("levels").innerHTML=D.levels.map(([k,n])=>`<button type="button" class="tg" data-v="${k}">${esc(n)}</button>`).join("");
const yopt=years.map(y=>`<option>${y}</option>`).join("");$("y0").innerHTML=yopt;$("y1").innerHTML=yopt;
$("party").addEventListener("click",e=>{const b=e.target.closest(".tg");if(b){S.p=b.dataset.v;update()}});
$("result").addEventListener("click",e=>{const b=e.target.closest(".tg");if(b){S.res=b.dataset.v;update()}});
$("levels").addEventListener("click",e=>{const b=e.target.closest(".tg");if(!b)return;const v=b.dataset.v;
 // First click on a level shows only that level; later clicks toggle.
 if(S.lv.size===LVK.length){S.lv=new Set([v])}else if(S.lv.has(v)){S.lv.delete(v);if(!S.lv.size)S.lv=new Set(LVK)}else S.lv.add(v);update()});
$("y0").addEventListener("change",e=>{S.y0=+e.target.value;if(S.y1<S.y0)S.y1=S.y0;update()});
$("y1").addEventListener("change",e=>{S.y1=+e.target.value;if(S.y0>S.y1)S.y0=S.y1;update()});
$("untied").addEventListener("change",e=>{S.u=e.target.checked;update()});
$("together").addEventListener("change",e=>{S.t=e.target.checked;update()});
$("chosen").addEventListener("click",e=>{const b=e.target.closest(".pill");if(b){S.f=S.f.filter(i=>i!==+b.dataset.i);update()}});
// "Often hired with": add the partner firm and show only races the two worked on together.
$("cards").addEventListener("click",e=>{const b=e.target.closest(".ow");if(!b)return;const i=+b.dataset.i;if(!S.f.includes(i)){if(S.f.length>=4)S.f.shift();S.f.push(i)}S.t=true;update()});
$("top").addEventListener("click",e=>{const b=e.target.closest(".chip");if(b)add(+b.dataset.i)});

// Rows: one per race and client (or per committee for spending not tied to a race)
function rows(){
 const m=new Map();
 S.f.forEach((fi,col)=>engByFirm[fi].forEach(e=>{
  if(!engOk(e))return;
  const k=(e.r===null?"u":e.r)+"|"+e.c+"|"+(e.t||"")+"|"+(e.role||"");
  let row=m.get(k);
  if(!row){row={r:e.r,c:e.c,fc:e.fc,p:e.p,res:e.res,v:e.v,ok:e.ok,t:e.t,role:e.role,via:e.via,k:e.k,amt:S.f.map(()=>0),engs:[],y:e.r===null?e.y1:D.races[e.r].y};m.set(k,row)}
  row.amt[col]+=e.a;row.engs.push(e);
 }));
 let out=[...m.values()];
 if(S.t&&S.f.length>1) out=out.filter(r=>r.amt.every(a=>a>0));
 return out.sort((a,b)=>(a.r===null)-(b.r===null)||b.y-a.y||b.amt.reduce((x,y)=>x+y,0)-a.amt.reduce((x,y)=>x+y,0));
}

function cards(){
 $("cards").innerHTML=S.f.map(fi=>{
  const f=D.firms[fi],es=engByFirm[fi].filter(engOk);
  const tied=es.filter(e=>e.r!==null),races=new Set(tied.map(e=>e.r));
  // Won counts each race and client once (a client can file under two committee names). A PAC that spent
  // against a candidate won when that candidate lost.
  const dk=new Map();tied.forEach(e=>{if(e.ok!=null)dk.set(e.r+"|"+e.c+"|"+(e.t||""),e.ok)});
  const decided=[...dk.values()],won=decided.filter(o=>o===1);
  const tot=es.reduce((s,e)=>s+e.a,0),mix={};
  tied.forEach(e=>{const l=D.races[e.r].lv;mix[l]=(mix[l]||0)+e.a});
  const tt=tied.reduce((s,e)=>s+e.a,0)||1;
  const bar=LVK.filter(l=>mix[l]).map(l=>`<i style="width:${100*mix[l]/tt}%;background:${LVC[l]}" title="${esc(LV[l])}: ${money(mix[l])}"></i>`).join("");
  const keys=LVK.filter(l=>mix[l]).map(l=>`<span><b style="background:${LVC[l]}"></b>${esc(LV[l])} ${Math.round(100*mix[l]/tt)}%</span>`).join("");
  const often=(f.w||[]).map(([p,n,w])=>`<li><button type="button" class="ow" data-i="${p}" title="Show the races ${esc(f.n)} and ${esc(D.firms[p].n)} worked on together">${esc(D.firms[p].n)}</button><span class="meta">${D.firms[p].ro?ROLE[D.firms[p].ro]+" · ":""}${n} campaign${n>1?"s":""} together, ${w} won</span></li>`).join("");
  return `<div class="card"><h2>${esc(f.n)}</h2>${f.ro?`<p class="role">Mostly ${ROLE[f.ro]}</p>`:""}<div class="figs"><div>Races<strong>${races.size}</strong></div><div>Clients won<strong>${decided.length?won.length+"/"+decided.length:"–"}</strong></div><div>Paid<strong>${money(tot)}</strong></div></div>${tied.length?`<div class="mix">${bar}</div><div class="keys">${keys}</div>`:""}${often?`<div class="often"><h3>Often hired with</h3><ul>${often}</ul></div>`:""}</div>`;
 }).join("");
}

const pdf=rn=>"https://eap.ethics.la.gov/CFSearch/"+encodeURIComponent(rn)+".pdf";
// FEC rows carry the committee id (fc); their filing number is the FEC page image number.
const fecImg=n=>"https://docquery.fec.gov/cgi-bin/fecimg/?"+encodeURIComponent(n);
const fecCmte=id=>"https://www.fec.gov/data/committee/"+encodeURIComponent(id)+"/";
const fdate=d=>{const[y,mo,da]=d.split("-");return `${+mo}/${+da}/${y}`};
const cf=n=>`https://finance.charliestephens.xyz/#/campaign/${encodeURIComponent(n)}`;
const why={pac:"PAC, party or other group",u:"Candidate committee not matched to a ballot name",n:"No election ahead (officeholder spending)"};
let R=null,open=new Set();
function loadReceipts(cb){if(R){cb();return}const s=document.createElement("script");s.src="receipts.js";s.onload=()=>{R=window.R;cb()};document.head.appendChild(s)}

function table(){
 const rs=rows(),nf=S.f.length;
 const nr=new Set(rs.filter(r=>r.r!==null).map(r=>r.r)).size;
 $("count").textContent=nf?`${nr} race${nr===1?"":"s"}${rs.some(r=>r.r===null)?", plus spending not tied to a race":""}. Newest first.`:"";
 if(!nf){$("tablewrap").innerHTML='<p class="empty">Pick a firm above to see its races.</p>';return}
 if(!rs.length){$("tablewrap").innerHTML='<p class="empty">No races match these filters.</p>';return}
 const heads=S.f.map(fi=>`<th class="n">${esc(D.firms[fi].n)}</th>`).join("");
 let h=`<table class="race"><thead><tr><th>Race</th><th>Client</th><th>Result</th>${heads}<th><span class="sr">Payments</span></th></tr></thead><tbody>`,last=null;
 rs.forEach((r,ri)=>{
  const grp=r.r===null?"Not tied to a race":r.y;
  if(grp!==last){h+=`<tr class="yr"><td colspan="${4+nf}">${grp}</td></tr>`;last=grp}
  const race=r.r===null?null:D.races[r.r];
  const office=race?`<span class="office">${esc(race.o)}</span><span class="lv">${esc(LV[race.lv])}</span>`:`<span class="lv">${esc(why[r.k])}</span>`;
  const pt=r.p==="OTH"?(r.t||r.r===null||race.lv==="ballot"?"PAC":"No party"):r.p==="DEM"?"D":"R";
  const who=r.t?r.t.split(" ").pop():"";
  const rtext=r.res?(r.role==="against"?`${who} ${r.res.toLowerCase()}`:r.t?`${who} ${r.res.toLowerCase()}`:r.res):"";
  const res=race&&r.res?`<span class="res${r.ok===1?" Won":""}">${esc(rtext)}${r.v!=null?`<span class="pct">${r.v}%</span>`:""}</span>`:"";
  const tgt=r.t?`<span class="lv">${r.role==="against"?"Against":"For"} ${esc(r.t)}${r.via==="desc"?' <span title="Matched from the candidate named in the filing\'s description">(named in filing)</span>':r.via==="fec"?' <span title="Reported to the FEC as an independent expenditure for or against this candidate">(independent expenditure)</span>':""}</span>`:"";
  const amts=r.amt.map((a,k)=>`<td class="n" data-l="${esc(D.firms[S.f[k]].n)}">${a?money(a):'<span class="zero">–</span>'}</td>`).join("");
  const n=r.engs.reduce((s,e)=>s+e.n,0),key=r.engs.map(e=>e.i).join(",");
  h+=`<tr><td class="office-cell" data-l="Race">${office}</td><td class="who" data-l="Client"><a href="${r.fc?fecCmte(r.fc):cf(r.c)}" target="_blank" rel="noopener">${esc(r.c)}</a><span class="pt ${esc(r.p)}">${pt}</span>${tgt}</td><td data-l="Result">${res}</td>${amts}<td><button type="button" class="rcb" data-k="${key}" aria-expanded="${open.has(key)}">${n} payment${n>1?"s":""} ${open.has(key)?"▴":"▾"}</button></td></tr>`;
  if(open.has(key)&&R) h+=`<tr class="rc"><td colspan="${4+nf}">${receipts(r.engs)}</td></tr>`;
 });
 $("tablewrap").innerHTML=h+"</tbody></table>";
}
function receipts(engs){
 const list=engs.flatMap(e=>R[e.i].map(x=>[D.firms[e.f].n,...x,!!e.fc])).sort((a,b)=>a[1]<b[1]?-1:1);
 return `<table><thead><tr><th>Date</th><th>Firm</th><th>Description</th><th class="n">Amount</th><th>Filing</th></tr></thead><tbody>${list.map(([f,d,a,rn,p,ds,fed])=>`<tr><td>${fdate(d)}</td><td>${esc(f)}${p.toUpperCase().replace(/[^A-Z]/g,"").startsWith(f.toUpperCase().replace(/[^A-Z]/g,"").slice(0,6))?"":`<span class="as">filed as ${esc(p)}</span>`}</td><td>${esc(ds||"")}</td><td class="n">${cents(a)}</td><td>${rn?`<a href="${fed?fecImg(rn):pdf(rn)}" target="_blank" rel="noopener">${fed?"FEC":esc(rn)} ↗</a>`:"–"}</td></tr>`).join("")}</tbody></table>`;
}
$("tablewrap").addEventListener("click",e=>{const b=e.target.closest(".rcb");if(!b)return;const k=b.dataset.k;
 if(open.has(k))open.delete(k);else open.add(k);loadReceipts(table)});

function topFirms(){
 const t=D.firms.map(f=>({f,n:new Set(engByFirm[f.i].filter(e=>e.ds&&e.r!==null).map(e=>e.r)).size})).sort((a,b)=>b.n-a.n).slice(0,30);
 $("top").innerHTML=t.map(({f,n})=>`<button type="button" class="chip" data-i="${f.i}">${esc(f.n)}<span>${n}</span></button>`).join("");
}

function sync(){
 $("chosen").innerHTML=S.f.map(fi=>`<button type="button" class="pill" data-i="${fi}" aria-label="Remove ${esc(D.firms[fi].n)}">${esc(D.firms[fi].n)} <i aria-hidden="true">×</i></button>`).join("");
 document.querySelectorAll("#party .tg").forEach(b=>b.setAttribute("aria-pressed",b.dataset.v===S.p));
 document.querySelectorAll("#result .tg").forEach(b=>b.setAttribute("aria-pressed",b.dataset.v===S.res));
 const allLv=S.lv.size===LVK.length;
 document.querySelectorAll("#levels .tg").forEach(b=>b.setAttribute("aria-pressed",!allLv&&S.lv.has(b.dataset.v)));
 $("y0").value=S.y0;$("y1").value=S.y1;$("untied").checked=S.u;
 $("togwrap").hidden=S.f.length<2;$("together").checked=S.t;
}
function toHash(){
 const p=new URLSearchParams();
 if(S.f.length)p.set("f",S.f.map(i=>D.firms[i].s).join(","));
 if(S.p!=="dem")p.set("p",S.p);
 if(S.lv.size!==LVK.length)p.set("lv",[...S.lv].join(","));
 if(S.res!=="any")p.set("res",S.res);
 if(S.y0!==years[0]||S.y1!==years[years.length-1])p.set("y",S.y0+"-"+S.y1);
 if(S.u)p.set("u","1");if(S.t)p.set("t","1");
 try{history.replaceState(null,"","#"+p.toString().replace(/%2C/g,","))}catch(e){}
}
function fromHash(){
 const p=new URLSearchParams(location.hash.slice(1));
 S.f=(p.get("f")||"").split(",").map(s=>bySlug[s]).filter(i=>i!==undefined).slice(0,4);
 S.p=["dem","all","rep"].includes(p.get("p"))?p.get("p"):"dem";
 const lv=(p.get("lv")||"").split(",").filter(l=>LVK.includes(l));S.lv=new Set(lv.length?lv:LVK);
 S.res=["Won","Lost"].includes(p.get("res"))?p.get("res"):"any";
 const y=(p.get("y")||"").split("-").map(Number);
 S.y0=years.includes(y[0])?y[0]:years[0];S.y1=years.includes(y[1])?y[1]:years[years.length-1];
 S.u=p.get("u")==="1";S.t=p.get("t")==="1";
 if(!location.hash&&bySlug["ourso-beychok"]!==undefined)S.f=[bySlug["ourso-beychok"]];
}
function update(){sync();cards();table();toHash()}
window.addEventListener("hashchange",()=>{fromHash();update()});
$("built").textContent="Data built "+D.built+".";
topFirms();fromHash();update();
}
