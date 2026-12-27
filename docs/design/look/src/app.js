// ================= the frame: places, the line, keys =================
let root
const SETV=['arc','explore','timeline','join','play'],DOCK=['library','album','artists']
const V={},ACT={}
const SETS=[['Friday tape',null,0],['Rooftop, June',[122,124,127,128,124],19],['Winter radio',[112,110,114,112,108],14],['Kitchen to club',[100,104,103,108,116,119],22]]
const COLL=[['Late and slow','moon',BIG.filter(t=>t.words.includes('3 am')&&t.bpm>=112&&t.bpm<=120).length],['Never played','circle',BIG.filter(t=>!t.plays).length],['Floor fillers','zap',BIG.filter(t=>t.energy===5).length]]
const SONGS=()=>S.cse==='empty'?0:BIG.length
function side(){const e=S.cse==='empty',n=e?0:3;return `<div class="lights"><i></i><i></i><i></i></div>
<a class="brand" data-go="library">${LOGO}<b class="mu">Segue</b></a>
<button class="find" data-a="palette"><span>Find anything</span><kbd>⌘K</kbd></button>
<div class="places">
<a data-go="add" title="Add music">${icon('add')}<span>Add music</span>${n?`<em class="need">${n}</em>`:''}</a>
<a data-go="library" title="Library">${icon('lib')}<span>Library</span><em>${nf(SONGS())}</em></a>
<a data-go="listen" title="Listen through">${icon('listen')}<span>Listen through</span></a>
<a data-go="health" title="Health">${icon('health')}<span>Health</span></a><a data-go="history" title="History">${icon('hist')}<span>History</span></a><a data-go="export" title="Export">${icon('out')}<span>Export</span></a>
${e?'':`<h4>Collections</h4>${COLL.map(c=>`<a class="cl" data-a="coll:${c[0]}" title="${c[0]}">${icon(c[1])}<span class="mu">${c[0]}</span><em>${nf(c[2])}</em></a>`).join('')}`}
<h4>Sets</h4>${e?'':SETS.map((s,i)=>`<a ${i?`data-a="otherset"`:'data-go="arc"'} title="${s[0]}">${contour(s[1]||placed().map(x=>x.t.bpm))}<span class="mu">${s[0]}</span><em>${s[2]||S.items.length}</em></a>`).join('')}
<a class="quiet" data-a="newset" title="New set">${icon('plus')}<span>New set</span></a></div>
<div class="foot"><a data-go="prefs" title="Preferences">${icon('gear')}<span>Preferences</span><kbd>⌘,</kbd></a></div>
${S.cse==='job'?`<a class="job" data-go="add"><span>Reading 214 files</span><em>61 %</em><i><b style="width:61%"></b></i></a>`:S.cse==='engine'?`<a class="job" data-a="engine">${MK.need}<span>Sound engine stopped</span></a>`:S.cse==='drive'?`<a class="job" data-go="health">${MK.drive}<span>DJ Drive is away</span></a>`:''}`}
const tabs=on=>`<h2 class="mu">Friday tape</h2><nav class="tabs">${[['arc','Shape'],['explore','Explore'],['timeline','Timeline'],['play','Play']].map((t,i)=>`<button data-go="${t[0]}" class="${on===t[0]?'on':''}">${t[1]} <kbd>⌘${i+1}</kbd></button>`).join('')}</nav>`
const seg=(a,o,on)=>`<div class="seg">${o.map(x=>`<button data-a="${a}:${x[0]}" aria-pressed="${x[0]===on}" class="${x[0]===on?'on':''}">${x[1]}${x[2]?` <kbd>${x[2]}</kbd>`:''}</button>`).join('')}</div>`
const setLen=()=>{const p=placed();return p[p.length-1].end},filled=()=>placed().reduce((a,x)=>a+x.t.len/60-.95,.95)

function draw(){const v=V[S.view]||V.library;root.dataset.view=S.view;root.dataset.fold=SETV.includes(S.view)?1:0;root.dataset.dock=DOCK.includes(S.view)&&S.cse!=='empty'?1:0
 $('.side',root).innerHTML=side();$$('.side [data-go]',root).forEach(a=>a.classList.toggle('on',a.dataset.go===S.view||(a.dataset.go==='arc'&&SETV.includes(S.view))||(a.dataset.go==='library'&&S.view==='album'&&!a.classList.contains('brand'))));$('.brand',root).classList.remove('on')
 $('main',root).innerHTML=`<section class="v-${S.view}">${v.html()}</section>`;v.on?.($('main section',root));waves($('main',root));pop()}
// every small sound strip and every missing sleeve is drawn from data-w / data-r
function waves(r){$$('canvas[data-w]',r).forEach(e=>{const t=BIG[e.dataset.w],n=70,o=far(t,n),full=e.dataset.full;cv(e,(c,w,h)=>{if(t.note==='drive'){ln(c,0,h/2,w,h/2,css(root,'--plan'),1,[2,4]);return}bands(c,0,1,full?w:w*Math.min(1,t.len/440),h-2,i=>o[Math.min(n-1,Math.floor(i*n))],{step:2.200})})})
 $$('canvas[data-r]',r).forEach(e=>cv(e,(c,w,h)=>ringWave(c,w/2,h/2,w*.2,w*.49,i=>at(BIG[e.dataset.r],1+i*160),{n:w>90?150:w>60?84:40,w:w>90?1.700:1.300})))}
const cover=(t,c='')=>t.note==='nokey'?`<span class="slvb ${c}"><canvas data-r="${t.i}"></canvas></span>`:`<span class="slvb ${c}">${img(t)}${S.badge&&t.key?`<i class="kbd2 mu" style="${S.camelot?`background:${kcol(t.key)};color:#171614`:''}">${t.key}</i>`:''}</span>`
function go(v,arg){if(v===S.view&&arg===undefined)return;if((v==='play'||v==='join')&&!inSet(B)&&S.items[4]?.t===A)S.items.splice(5,0,{t:B});const was=S.view;S.view=v;S.arg=arg??'';S.tool='';closePal();closeSheet();draw();Line.go(was===v);try{history.replaceState(null,'','#'+v+(S.arg?'/'+S.arg:''))}catch(e){}Review.sync()}

// ================= the set as one line =================
const Line=(()=>{const cards=new Map();let raf=0,t0=0,geoNow,arc,playing=0
const mode=()=>S.view==='arc'?(S.arg==='new'?'none':'arc'):S.view==='explore'?(S.mode==='map'?'field':'none'):['timeline','join','play'].includes(S.view)?'top':root.dataset.dock==='1'?'dock':'none'
function geo(){const W=root.clientWidth,H=root.clientHeight,m=mode(),sw=SETV.includes(S.view)?58:212
 if(m==='dock')return{m,x0:sw+60,x1:W-40,y0:H-134,y1:H-70,z:42}
 if(m==='top')return{m,x0:sw+76,x1:W-34,y0:78,y1:126,z:32}
 if(m==='arc'){const x0=sw+92,x1=W-64,M=all().map(x=>x.m),d=Math.min(...M.slice(1).map((v,i)=>v-M[i]))/62*(x1-x0);return{m,x0,x1,y0:142,y1:H-268,z:clamp(d-14,38,66),lw:Math.max(d-6,58)}}
 if(m==='field'){const f={x:sw+300,y:62,w:W-sw-300-392,h:H-62-58};return{m,x0:sw+62,x1:f.x,y0:f.y,y1:f.y+f.h,z:40,f}}
 return{m,x0:sw+60,x1:W-40,y0:H-60,y1:H+20,z:44}}
// the ruler fits this set, so 118 to 128 fills the height and small steps still show
function range(){if(S.up==='energy')return[1,5];const b=[...S.items,...S.ghosts].map(x=>x.t.bpm).filter(Boolean);let a=Math.min(...b),z=Math.max(...b);if(z-a<8){const m=(a+z)/2;a=m-4;z=m+4}return[Math.floor(a-1),Math.ceil(z+1)]}
const val=t=>S.up==='tempo'?t.bpm:t.energy
const planV=m=>{const[a,b]=range();return S.up==='energy'?1+4*planAt(m):mix(a+1,b-1,planAt(m))}
function Y(g,v){if(g.m==='field'){const c=cur(),p=S.up==='tempo'?(v/c.bpm-1)*100:(v-(c.energy||3))*2.600;return g.y0+g.f.h*pY(clamp(p,-8,8))}const[a,b]=range();return mix(g.y1,g.y0,clamp((v-a)/(b-a)))}
const X=(g,m)=>mix(g.x0,g.x1,m/62)
const all=()=>[...placed(),...S.ghosts.map(x=>({...x,ghost:1}))].sort((a,b)=>a.m-b.m)
function layout(g){const L=all(),c=cur(),k=firstGap();return L.map((x,i)=>{let v=val(x.t),none=v==null;if(none){const p=L.slice(0,i).reverse().find(q=>val(q.t)),n=L.slice(i+1).find(q=>val(q.t));v=p&&n?(val(p.t)+val(n.t))/2:val((p||n||{t:{bpm:120,energy:3}}).t)}
  let px=X(g,x.m)+g.z/2,z=g.z,a=1,l=1;if(g.m==='field'){const idx=S.items.findIndex(q=>q.t===x.t);if(x.t===c){px=g.f.x+g.f.w*colX(0);z=70}else if(idx<0||idx>k-1){a=0;l=0;px=g.f.x+g.f.w}else{const n=k-1,w=(g.f.x-30-g.x0-8);px=g.x0+20+(n>5?idx*w/n:idx*58)}}
  if(g.m==='none'){a=0;l=0}
  return{t:x.t,x:px,y:Y(g,v),z,a,l,none,ghost:x.ghost,must:x.must,m:x.m,gap:x.gap,end:x.end}})}
function lab(p){const t=p.t;return `<span class="mu">${t.title}</span><small>${S.up==='tempo'?t.bpm.toFixed(1):S.view==='explore'?(t.energy||'–'):t.energy?`<span>energy</span> ${t.energy}`:'<span>not marked</span>'}</small>`}
function goTo(instant){if(!arc)return;const g=geoNow=geo(),L=layout(g),box=$('.cards',root),keep=new Set();root.dataset.line=g.m;if(g.lw)box.style.setProperty('--lw',g.lw+'px')
 for(const p of L){let c=cards.get(p.t.i);if(!c){const e=document.createElement('div');e.className='card';e.dataset.t=p.t.i;e.innerHTML=cover(p.t)+'<p></p>';box.append(e);c={el:e,p:{x:p.x,y:p.y+16,z:p.z,a:0,l:0}};cards.set(p.t.i,c)}
  c.from={...c.p};c.to=p;keep.add(p.t.i);c.el.className='card'+(p.ghost?' ghost':'')+(p.must?' must':'')+(p.none?' none':'')+(S.arcSel===p.t.i&&S.view==='arc'?' sel':'');$('p',c.el).innerHTML=lab(p);c.el.tabIndex=g.m==='arc'?0:-1}
 for(const[k,c]of cards)if(!keep.has(k)){c.from={...c.p};c.to={...c.p,a:0,l:0};c.dead=1}else c.dead=0
 t0=performance.now();if(instant||calm)t0-=9999;tick();if(g.m==='arc')gaps(g,L)}
function tick(){cancelAnimationFrame(raf);const u=clamp((performance.now()-t0)/460),e=1-Math.pow(1-u,3.400)
 for(const[k,c]of cards){for(const q of['x','y','z','a','l'])c.p[q]=mix(c.from[q]??c.to[q],c.to[q],e);const p=c.p;c.el.style.transform=`translate(${p.x-p.z/2}px,${p.y-p.z/2}px)`;c.el.style.setProperty('--z',p.z+'px');c.el.style.opacity=p.a;c.el.lastElementChild.style.opacity=p.l;c.el.style.visibility=p.a<.01?'hidden':'';if(c.dead&&u===1){c.el.remove();cards.delete(k)}}
 paint(arc);if(u<1)raf=requestAnimationFrame(tick)}
const curve=(c,x,y,X,Y)=>{const m=(x+X)/2;c.moveTo(x,y);c.bezierCurveTo(m,y,m,Y,X,Y)}
const F='500 11px "Instrument Sans Variable",sans-serif'
function gaps(g,L){const box=$('.gaps',root);if(!box)return;box.innerHTML=L.map((p,i)=>{if(!p.gap||p.gap<1||S.ghosts.length)return'';const a=L[i-1],l=a.x+g.z/2,r=p.x-g.z/2,w=r-l,x=(l+r)/2,m=(a.end+p.m)/2,y=w>86?Y(g,planV(m)):Math.min(a.y,p.y)-g.z/2-24;return `<button class="gap" data-a="fill:${i}" style="left:${x}px;top:${y}px">${Math.round(p.gap)} min</button>`}).join('')}
function drawArc(c,W,H){const g=geoNow;if(!g||g.m==='none')return;const q=n=>css(root,n),INK=q('--ink'),DIM=q('--dim'),LINE=q('--line'),PLAN=q('--plan'),HAND=q('--hand')
 let T;if(S.up==='energy')T=[1,2,3,4,5];else if(g.m==='field'){const b=cur().bpm;T=[-7,-5,5,7].map(p=>Math.round(b*(1+p/100)));for(let v=Math.ceil(b*.97);v<=b*1.03;v++)T.push(v)}else{const[a,b]=range(),st=g.m==='arc'?2:4;T=[];for(let v=Math.ceil(a/st)*st;v<=b;v+=st)T.push(v)}
 T.forEach(v=>{const y=Y(g,v);ln(c,g.x0-10,y,g.m==='field'?g.f.x+g.f.w:g.x1,y,LINE,1);tx(c,v,g.x0-18,y,DIM,F,'right','middle')})
 if(g.m==='arc'||g.m==='dock')for(let m=0;m<=60;m+=g.m==='arc'?10:60)if(g.m==='arc'||m)tx(c,m+':00',X(g,m),g.y1+(g.m==='arc'?74:g.m==='dock'?50:26),DIM,F,m===60?'right':'left')
 const L=[...cards.values()].filter(k=>!k.dead).map(k=>({...k.to,...k.p})).sort((a,b)=>a.m-b.m),n=firstGap()
 // the plan
 c.strokeStyle=PLAN;c.lineWidth=1.500;c.setLineDash([2,4]);c.beginPath()
 if(g.m==='field'){const y=Y(g,planV(placed()[n-1].end));L.slice(0,n-1).forEach(p=>c.lineTo(p.x,Y(g,planV(p.m))));c.lineTo(g.f.x+g.f.w*.3,y);c.lineTo(g.f.x+g.f.w,y);c.stroke();c.setLineDash([]);tx(c,tl('your plan asks for ')+(S.up==='tempo'?Math.round(planV(placed()[n-1].end)):planV(placed()[n-1].end).toFixed(1)),g.f.x+g.f.w,y-7,DIM,F,'right')}
 else{for(let m=0;m<=60;m+=.5)c.lineTo(X(g,m),Y(g,planV(m)));c.stroke();c.setLineDash([]);if(g.m==='arc'){tx(c,tl('planned'),X(g,60)+8,Y(g,planV(60))+4,DIM,F)}}
 // your line. Solid where tracks are joined, open where minutes are missing, thin where the height is not known
 for(let i=0;i<L.length-1;i++){const a=L[i],b=L[i+1];if(g.m==='field'&&i>=n-1)break;const open=b.gap>1&&!S.ghosts.length;if(open)continue;const gh=a.ghost||b.ghost,un=a.none||b.none;c.beginPath();c.strokeStyle=gh||open?PLAN:INK;c.lineWidth=open||un||gh?1.500:g.m==='arc'?3:2.400;c.setLineDash(open?[1,7]:gh?[5,5]:un?[6,4]:[]);c.lineCap='round';c.globalAlpha=Math.min(a.a,1);const e=a.z/2,f=b.z/2;if(b.x-f>a.x+e)curve(c,a.x+e,a.y,b.x-f,b.y);else{const d=Math.sign(b.y-a.y)||1;c.moveTo(a.x,a.y+d*e);c.lineTo(b.x,b.y-d*f)}c.stroke();c.globalAlpha=1;c.setLineDash([])}
 if(g.m==='field'){const last=L[n-1],to=(t,col,w,off=0)=>{const p=place(t),d=p.y>last.y?1:-1;c.beginPath();c.strokeStyle=col;c.lineWidth=w;if(p.x>last.x+62)curve(c,last.x+35,last.y,p.x-20,p.y);else{c.moveTo(last.x+off,last.y+d*35);c.quadraticCurveTo(last.x+off,p.y-d*50,p.x,p.y-d*20)}c.stroke()}
  const kp=by('Night Ferry');if(cur()===A&&S.sel!==kp&&!inSet(kp))to(kp,PLAN,2,-28);if(eight().includes(S.sel))to(S.sel,HAND,2.600)}
 if(g.m==='top'&&S.view==='join'){const a=X(g,placed()[4]?.m??19)+g.z+2,b=X(g,placed()[5]?.m??24)+g.z*1.900,y=g.y1+22,J2=$('.join',root);if(J2){const yy=J2.getBoundingClientRect().top-root.getBoundingClientRect().top+4;rr(c,a,g.y0-20,b-a,y-g.y0+20,6,null,HAND,1.500);c.fillStyle=q('--lens');c.beginPath();c.moveTo(a,y);c.lineTo(b,y);c.lineTo(g.x1,yy);c.lineTo(g.x0-60,yy);c.fill()}}
 if(g.m==='top'&&S.view==='play'){const x=X(g,S.played||21.800);ln(c,x,g.y0-22,x,g.y1+20,HAND,1.500)}}
const JX={'Paper Lanterns':-.1,'Tin Roof Choir':.14,'Undertow':.32,'Ferment':-.24,'Glass Pier':.26,'Persistence':-.34,'Night Ferry':-.4,'Second Shift':.05}
let SP={k:''}
// height is a fact, so covers that would overlap only move sideways inside their own column
function place(t){const g=geoNow,E8=eight(),k=[g.f.x,g.f.w,g.f.h,S.up,cur().i,E8.map(x=>x.i+':'+x.energy)].join();if(SP.k!==k){SP={k,m:new Map(E8.map(x=>[x,raw(x)]))};const c={x:g.f.x+g.f.w*colX(0),y:Y(g,val(cur())??3)};for(let n=0;n<60;n++)for(const a of E8){const p=SP.m.get(a),s=steps(a.key),w=colW(s)*g.f.w/2-24,x0=g.f.x+g.f.w*colX(s);let mv=0;for(const b of E8){if(b===a)continue;const q=SP.m.get(b),dx=p.x-q.x;if(Math.abs(p.y-q.y)<56&&Math.abs(dx)<92)mv+=(dx||(a.i-b.i))>0?3:-3}const dx=p.x-c.x;if(p.y>c.y-70&&p.y<c.y+92&&Math.abs(dx)<94)mv+=dx>0?4:-4;p.x=clamp(p.x+mv,x0-w,x0+w)}}return SP.m.get(t)||raw(t)}
function raw(t){const g=geoNow,s=steps(t.key),f=g.f,j=cur()===A&&JX[t.title]!=null?JX[t.title]:((t.seed*61)%70-35)/100;let v=val(t),y;if(v==null)y=f.y+f.h-26;else y=Y(g,v)+(S.up==='energy'?-pct(t)*40:0);return{x:f.x+f.w*(colX(s)+j*colW(s)*.9),y:clamp(y,f.y+24,f.y+f.h-50)}}
return{cards,go:goTo,geo:()=>geoNow,X:m=>X(geoNow,m),Y:v=>Y(geoNow,v),place,val,range,planV,redraw(){arc&&paint(arc)},recover(){for(const c of cards.values())c.el.remove();cards.clear()},init(){arc=$('.arc',root);cv(arc,drawArc);new ResizeObserver(()=>{goTo(true);V[S.view].size?.()}).observe(root)}}})()

// ================= pop-overs, the sheet that grows from the foot, the finder =================
function pop(){$('.pop',root)?.remove()}
function popAt(el,html,w=280,cls=''){pop();const d=document.createElement('div');d.className='pop '+cls;d.style.width=w+'px';d.innerHTML=html;root.append(d);const r=el.getBoundingClientRect(),q=root.getBoundingClientRect(),z=q.width/root.clientWidth;const x=(r.left-q.left)/z,y=(r.bottom-q.top)/z+6;d.style.left=clamp(x,8,root.clientWidth-w-12)+'px';const h=d.offsetHeight;d.style.top=(y+h>root.clientHeight-8?Math.max(8,(r.top-q.top)/z-h-6):y)+'px';waves(d);return d}
function menu(el,items,at){const d=popAt(el,items.map(i=>i?`<button data-a="${i[1]}" class="${i[3]||''}">${i[4]?icon(i[4]):''}<span>${i[0]}</span>${i[2]?`<kbd>${i[2]}</kbd>`:''}</button>`:'<hr>').join(''),252,'menu');if(at){d.style.left=clamp(at[0],8,root.clientWidth-264)+'px';d.style.top=clamp(at[1],8,root.clientHeight-d.offsetHeight-10)+'px'}$('button',d)?.focus();return d}
function sheet(html){const e=$('.sheet',root);e.innerHTML=html;e.classList.add('on');waves(e);$('.go',e)?.focus({preventScroll:true})}
function closeSheet(){$('.sheet',root)?.classList.remove('on')}
const FINDS=()=>[['Add music','add','add'],['Library','lib','library'],['Listen through, 20 cards','listen','listen'],['Health','health','health'],['History','hist','history'],['Export','out','export'],['Preferences','gear','prefs'],['Friday tape, shape','route','arc'],['Friday tape, explore','search','explore'],['Friday tape, timeline','layers','timeline'],['Friday tape, play','play','play']]
function palette(){const p=$('.pal',root);p.hidden=false;p.innerHTML=`<div class="pbox"><label>${icon('search')}<input placeholder="A track, a place, a word, or something to do" spellcheck="false"></label><div class="res"></div></div>`;const i=$('input',p),f=()=>{const q=i.value.toLowerCase().trim();const T=q?BIG.filter(t=>(t.title+' '+t.artist).toLowerCase().includes(q)).slice(0,6):[B,by('Night Ferry')],P=FINDS().filter(x=>!q||x[0].toLowerCase().includes(q)).slice(0,q?4:7),W=q?WORDS.filter(x=>x.w.includes(q)).slice(0,3):[]
  $('.res',p).innerHTML=(T.length?`<h5>Tracks</h5>`+T.map(t=>`<button data-a="palTrack:${t.i}">${cover(t)}<span class="mu">${t.title}</span><em class="mu">${t.artist}</em></button>`).join(''):'')+(W.length?'<h5>Your words</h5>'+W.map(x=>`<button data-a="palWord:${x.w}">${wic(x.w)}<span class="mu">${x.w}</span></button>`).join(''):'')+(P.length?'<h5>Places</h5>'+P.map(x=>`<button data-go="${x[2]}">${icon(x[1])}<span>${x[0]}</span></button>`).join(''):'')||`<p class="none">Nothing called that. Try fewer letters.</p>`;$('.res button',p)?.classList.add('hi')};f();i.oninput=f;i.focus()}
function closePal(){const p=$('.pal',root);if(p)p.hidden=true}
Object.assign(ACT,{palette,undo,palTrack(i){S.row=BIG[i];S.sel=BIG[i];go('library')},palWord(w){FOC.words=new Set([w]);S.lib='tracks';S.view='';go('library')},coll(n){FOC.clear();if(n==='Late and slow'){FOC.words.add('3 am');FOC.bpm=[112,120]}if(n==='Never played')FOC.status='never';if(n==='Floor fillers')FOC.energy.add(5);FOC.name=n;S.lib='tracks';S.view='';go('library')},otherset(){say('Only Friday tape is filled in here')},newset(){S.arg='new';go('arc','new')},engine(a,el){popAt(el,`<h5>The sound engine stopped</h5><p>Your library and sets are fine. Nothing can be heard until it runs again. This usually takes a second.</p><div class="row"><button class="b go" data-a="fixengine">Start it again</button><button class="b">Copy details</button></div>`,300)},fixengine(){S.cse='normal';draw();say('Sound is back');Review.sync()},
 up(v){S.up=v;draw();Line.go()},close(){closeSheet();pop()},done(m,el){closeSheet();pop();say(el.dataset.say||'Done',1)},
 energy(n){const t=focusTrack();if(!t)return;const M=S.view==='library'&&S.marks.size>1?[...S.marks].map(i=>BIG[i]):[t];if(M.length>1){snap();M.forEach(x=>{x.energy=+n;x.mine=true})}else setEnergy(t,+n);after(t)},
 word(w){const t=focusTrack();if(t){setWord(t,w);after(t)}}})
// what a word or an energy mark applies to on this screen
function focusTrack(){return S.view==='arc'?BIG[S.arcSel??-1]:S.view==='listen'?V.listen.now():S.view==='album'?S.row:S.view==='explore'?S.sel:S.view==='add'?V.add.now?.():S.row}
function after(t){V[S.view].mark?.(t);Line.go()}

// ================= review strip, outside the app =================
const Review={sync(){$$('#rev [data-rv]').forEach(b=>b.classList.toggle('on',b.dataset.rv===S.view||(b.dataset.rv==='timeline'&&S.view==='join')));$$('#rev [data-th]').forEach(b=>b.classList.toggle('on',b.dataset.th===S.th));$('#rev [data-long]').classList.toggle('on',S.long);$('#rev select').value=S.cse;const st=$('#story');if(st)st.hidden=Story.i<0}}
