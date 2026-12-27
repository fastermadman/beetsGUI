// Invented music, sound drawing and sleeves. Nothing here is a real library
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)]
const clamp=(v,a=0,b=1)=>Math.max(a,Math.min(b,v)),mix=(a,b,t)=>a+(b-a)*t
const calm=matchMedia('(prefers-reduced-motion: reduce)').matches
function rng(s){s=(s*2654435761)%2147483647||1;return()=>{s=(s*16807)%2147483647;return s/2147483647}}
const hash=s=>{let h=7;for(const c of s)h=(h*31+c.charCodeAt(0))%2147483647;return h}
const mmss=s=>Math.floor(s/60)+':'+String(Math.round(s%60)).padStart(2,'0')

// One letter is four bars. [low, mid, high]
const KIND={t:[.05,.34,.3],a:[.02,.2,.52],k:[.86,.1,.16],d:[.84,.24,.58],f:[.96,.6,.55],h:[.92,.86,.5],c:[.1,.82,.34],b:[.04,.5,.66],v:[.7,.92,.44]}
const FORMS=['tkkkddffffffffccbbbcffffffffddddddkkkkkt','ttadhhhhhhhhccccbbbbhhhhhhhhffffddddkktt','kkkkddddffffhhhhbbccffffhhhhffffddddkkkk','aattccccddddffffccccbbaaffffffffddddttaa','kkddffffffffbbbbddffffffffffbbddddddkkkk','ttttcccchhhhhhhhccccccaahhhhhhhhhhhhcctt','ddddffffvvvvffffbbbbvvvvvvvvffffddddkkkk','aaaattttccccccccbbbbccccccccccccttttaaaa']
// title, artist, record, key, bpm, energy (minus = not yours, 0 = unknown), your words, plays, seconds, form, sleeve, file, note
const RAW=[
['Harbour','Vera Sund','Tide Tables','6A',118,2,['opens the floor','fog'],9,342,3,0,'ALAC',''],
['Slow Glass','Nine Eaves','Kiln','7A',119.2,2,['slow burn'],6,371,1,1,'FLAC',''],
['Night Kiosk','Osk & Lind','Corner Light','7A',121,3,['walking home','glue'],14,318,4,2,'ALAC',''],
['Copper Line','Halden Works','Exchange','8A',120.2,0,[],3,356,2,3,'AIFF',''],
['Low Tide','Vera Sund','Tide Tables','8A',123,3,['3 am','glue'],11,312,0,0,'ALAC',''],
['Paper Lanterns','Mira Holt','Small Hours Market','9A',124,4,['slow burn'],0,310,1,4,'ALAC','new'],
['Night Ferry','Tern','Crossings','8A',121.3,3,['3 am'],7,334,5,5,'FLAC','keeper'],
['Glass Pier','Pallas Row','Estuary','8A',124.9,4,['hands'],5,365,2,6,'MP3','better'],
['Tin Roof Choir','Ana Ferrow','Stairwell','9A',126,4,['rain on windows'],2,328,6,9,'ALAC',''],
['Ferment','Kolonihave','Allotment','9A',121,3,[],0,349,5,7,'ALAC','new'],
['Salt Road','Osk & Lind','Corner Light','8A',120.5,3,['sunday'],4,301,4,2,'ALAC',''],
['Owl Hours','Nine Eaves','Kiln','7A',125.2,-4,[],0,388,7,1,'FLAC','new'],
['Second Shift','Halden Works','Exchange','7A',121.6,3,['machine room'],8,322,2,3,'AIFF','double'],
['Lamplighter','Tern','Crossings','8B',118.4,2,['fog','sunday'],3,295,7,5,'FLAC',''],
['Everything I Meant to Say on the Last Train Back from the Coast (Extended Version)','Pallas Row & The Estuary Orchestra','Estuary','5A',122,-3,['too long, still good'],1,571,5,6,'FLAC',''],
['Undertow','Vera Sund','Tide Tables','9A',122.6,4,['hands'],10,336,4,0,'ALAC',''],
['Cold Storage','Halden Works','Exchange','4A',127,5,['machine room'],6,344,2,3,'AIFF','drive'],
['Orchard Wall','Kolonihave','Allotment','10A',119,2,['kitchen'],12,287,3,7,'ALAC',''],
['Bicycle Weather','Kolonihave','Allotment','11B',116.5,1,['kitchen','sunday'],15,264,7,7,'ALAC',''],
['Relay','Lund Transfer','Signal Box','8A',128,5,['handle with care'],4,362,2,8,'FLAC',''],
['Points Failure','Lund Transfer','Signal Box','3A',128.5,5,[],2,341,4,8,'FLAC',''],
['Ninety Steps','Ana Ferrow','Stairwell','6A',123.4,3,['walking home'],5,319,1,9,'ALAC',''],
['Landing','Ana Ferrow','Stairwell','','' ,-2,[],0,333,7,9,'MP3','nokey'],
['Marrow','Dov Hale','Winter Squash','12A',120,3,['odd one'],2,376,6,10,'ALAC',''],
['Small Engine','Dov Hale','Winter Squash','1A',124.4,4,[],3,308,2,10,'ALAC',''],
['Window Seat','Sable Kin','Regional','2A',117.2,1,['rain on windows','kitchen'],8,412,3,11,'FLAC',''],
['Regional','Sable Kin','Regional','8A',122.8,3,['glue'],9,355,1,11,'FLAC',''],
['Quarry','Ito Brandt','Open Cast','7A',126.5,5,['hands'],7,347,4,12,'AIFF',''],
['Blue Clay','Ito Brandt','Open Cast','9A',125.6,4,['slow burn'],1,390,5,12,'AIFF',''],
['Afterimage','Juno Vael','Persistence','10A',123.8,3,['3 am'],6,366,7,13,'ALAC',''],
['Persistence','Juno Vael','Persistence','8A',124.6,4,[],0,337,0,13,'ALAC','new'],
['Lockkeeper','Tern','Crossings','6B',119.6,2,['fog'],4,303,5,5,'FLAC',''],
['Hollow Bodies','Marl','Loam','4A',121.8,3,['machine room'],2,329,6,14,'FLAC',''],
['Loam','Marl','Loam','5A',120.8,2,['slow burn','sunday'],5,401,3,14,'FLAC',''],
['Tram Stop, Rain','Osk & Lind','Corner Light','9A',118.8,2,['rain on windows'],7,312,1,2,'ALAC',''],
['Freight','Lund Transfer','Signal Box','11A',127.4,5,[],3,352,2,8,'FLAC',''],
['Half a Sky','Sable Kin','Regional','1B',116,1,[],1,436,7,11,'FLAC',''],
['Kiln','Nine Eaves','Kiln','8A',122.2,-3,['glue'],6,345,4,1,'FLAC',''],
['Stairwell','Ana Ferrow','Stairwell','7A',125,4,['opens the floor'],3,324,0,9,'ALAC',''],
['Open Cast','Ito Brandt','Open Cast','8A',127.8,5,['hands'],2,360,2,12,'AIFF',''],
]
const TR=RAW.map((r,i)=>({i,title:r[0],artist:r[1],album:r[2],key:r[3],bpm:r[4]||null,energy:Math.abs(r[5])||null,mine:r[5]>0,words:[...r[6]],plays:r[7],len:r[8],form:FORMS[r[9]],sleeve:r[10],fmt:r[11],note:r[12],seed:i+11}))
const by=n=>TR.find(t=>t.title===n)
const EIGHT=['Paper Lanterns','Night Ferry','Glass Pier','Tin Roof Choir','Undertow','Second Shift','Ferment','Persistence'].map(by)
const A=by('Low Tide'),B=by('Paper Lanterns')
let cur=()=>A
const steps=(k,a=cur())=>{const d=(parseInt(k)-parseInt(a.key||'8A')+12)%12;return d>6?d-12:d}
const pct=(t,a=cur())=>(t.bpm/a.bpm-1)*100
const moveText=(t,a=cur())=>{const s=steps(t.key,a),p=pct(t,a);return (s===0?'same key':s>0?s+' up':-s+' down')+', '+(p<0?'−':'+')+Math.abs(p).toFixed(1)+' %'}
const WHY={
'Paper Lanterns':{n:'Low Tide is drums only here, so no key can clash.',l:'Both have low end from bar 13.',b:'Swap bass at 13',t:'0.8 % faster. Key lock not needed.',e:'Up one step, as the plan asks.',s:'drums under chords'},
'Night Ferry':{n:'Same key. The chords share every note.',l:'Night Ferry has no low end until bar 33.',t:'1.4 % slower.',e:'Level.',s:'a join you kept'},
'Glass Pier':{n:'Same key, and only drums in Low Tide.',l:'Both have low end from bar 1.',b:'Swap bass at 9',t:'1.5 % faster.',e:'Up one step.',s:'same key, lifts'},
'Tin Roof Choir':{n:'Low Tide is drums only. The voice waits until bar 33.',l:'Both have low end from bar 1.',b:'Swap bass at 9',t:'2.4 % faster, near your limit.',e:'Up one step.',s:'a voice, after the blend'},
'Undertow':{n:'Same record, one key step up.',l:'Both have low end from bar 1.',b:'Swap bass at 13',t:'0.3 % slower.',e:'Up one step.',s:'you played it after this twice'},
'Second Shift':{n:'One key step down, over drums.',l:'Both have low end from bar 1.',b:'Swap bass at 9',t:'1.1 % slower.',e:'Level.',s:'shares its groove'},
'Ferment':{n:'Low Tide is drums only here.',l:'Ferment has no low end until bar 33.',t:'1.6 % slower.',e:'Level.',s:'never played'},
'Persistence':{n:'Same key throughout.',l:'Both have low end from bar 5.',b:'Swap bass at 9',t:'1.3 % faster.',e:'Up one step.',s:'never played'}}

// ---------- sound ----------
function secs(t,bar){const f=t.form,i=clamp(Math.floor((bar-1)/4),0,f.length-1);return KIND[f[i]]}
const bars=t=>t.form.length*4
// one moment of a track, at bar scale
function at(t,bar,fine){const k=secs(t,bar),b=(bar-1)*4,p=b-Math.floor(b),s=t.seed
 const kick=Math.exp(-p*5.5),off=Math.exp(-((b+.5)%1)*6),six=Math.exp(-((b*4)%1)*2.4),w=.5+.5*Math.sin(Math.floor(b*2)*(1.7+s%5*.31)+s),bass=k[1]>.5&&k[0]>.5?.34*w:0
 const n=.86+.14*Math.sin(b*37.7+s)*Math.sin(b*91.3+s*3)
 return [k[0]*Math.max(.1,kick,bass)*n,k[1]*(.62+.38*w)*n,k[2]*Math.max(.22,off*.95,six*.5)*n]}
// many bars per pixel
function far(t,n){const r=rng(t.seed),o=[];for(let i=0;i<n;i++){const k=secs(t,1+i/n*bars(t)),q=(.72+.28*r()),z=(.7+.3*r());o.push([k[0]*q,k[1]*z,k[2]*(.6+.4*r())])}return o}
const centre=v=>{const s=v[0]*1.1+v[1]+v[2]*.9;return s?clamp((v[0]*.05+v[1]*.46+v[2]*.8)/s):.5}
const mid=t=>{let a=0,n=0;for(const c of t.form){a+=centre(KIND[c]);n++}return clamp((a/n-.24)*3.2+((t.seed*37)%19-9)/42)}

// The sound ramp, low to high, as [place, lightness, chroma, hue] in OKLCH. Even weight, so height tells loudness and hue tells pitch
const RAMP={dark:[[0,.655,.185,31],[.25,.77,.135,72],[.5,.79,.115,142],[.75,.72,.115,236],[1,.7,.125,292]],light:[[0,.57,.19,31],[.25,.66,.14,66],[.5,.6,.115,146],[.75,.56,.12,240],[1,.52,.15,292]]}
let TH='dark'
function tone(x,a=1){x=clamp(x);const P=RAMP[TH];let i=0;while(i<3&&x>P[i+1][0])i++;const t=(x-P[i][0])/(P[i+1][0]-P[i][0]),m=k=>mix(P[i][k],P[i+1][k],t);return `oklch(${m(1).toFixed(3)} ${m(2).toFixed(3)} ${m(3).toFixed(0)} / ${a})`}
const toneD=(x,a)=>{const t=TH;TH='dark';const r=tone(x,a);TH=t;return r}
const LO=.02,MI=.4,HI=.76
// loudest of a few points, so no beat is lost between two pixels
const peak=(get,i,n,q=5)=>{const o=[0,0,0];for(let k=0;k<q;k++){const v=get(clamp((i+k/q)/n,0,.99999));for(let b=0;b<3;b++)o[b]=Math.max(o[b],v[b])}return o}

// ---------- canvas plumbing ----------
const CV=new Map()
function cv(el,draw){if(typeof el==='string')el=$(el);if(!el)return;CV.set(el,draw);RO.observe(el);paint(el)}
function paint(el){const w=el.clientWidth,h=el.clientHeight;if(!w||!h)return;const d=Math.max(2,devicePixelRatio||1);if(el.width!==Math.round(w*d)||el.height!==Math.round(h*d)){el.width=Math.round(w*d);el.height=Math.round(h*d)}const c=el.getContext('2d');c.setTransform(d,0,0,d,0,0);c.clearRect(0,0,w,h);CV.get(el)(c,w,h)}
const RO=new ResizeObserver(es=>es.forEach(e=>CV.has(e.target)&&paint(e.target)))
function repaint(root){for(const el of [...CV.keys()]){if(!el.isConnected){CV.delete(el);RO.unobserve(el);continue}if(!root||root.contains(el))paint(el)}}
const css=(el,n)=>getComputedStyle(el).getPropertyValue(n).trim()
function ln(c,x,y,X,Y,k,w=1,d=[]){c.strokeStyle=k;c.lineWidth=w;c.setLineDash(d);c.beginPath();c.moveTo(x,y);c.lineTo(X,Y);c.stroke();c.setLineDash([])}
function rr(c,x,y,w,h,r,f,s,lw=1,d=[]){c.beginPath();c.roundRect(x,y,w,h,r);if(f){c.fillStyle=f;c.fill()}if(s){c.strokeStyle=s;c.lineWidth=lw;c.setLineDash(d);c.stroke();c.setLineDash([])}}
function ci(c,x,y,r,f,s,lw=1){c.beginPath();c.arc(x,y,r,0,7);if(f){c.fillStyle=f;c.fill()}if(s){c.strokeStyle=s;c.lineWidth=lw;c.stroke()}}
function tx(c,s,x,y,k,font,al='left',base='alphabetic'){c.font=font;c.fillStyle=k;c.textAlign=al;c.textBaseline=base;c.fillText(s,x,y)}

// smooth three-band wave, mirrored (direction 1) — get(i 0..1) returns [low, mid, high]
function bands(c,x,y,w,h,get,o={}){const st=o.step||1.5,n=Math.max(2,Math.round(w/st)),v=[];for(let i=0;i<=n;i++)v.push(peak(get,i,n))
 ;[[0,LO,1],[1,MI,.78],[2,HI,.46]].forEach(([b,t,g])=>{c.fillStyle=tone(t,(o.a||1)*(b?0.95:1));c.beginPath()
  for(let i=0;i<=n;i++)c.lineTo(x+i/n*w,y+h/2-Math.max(.4,v[i][b]*g*h/2))
  for(let i=n;i>=0;i--)c.lineTo(x+i/n*w,y+h/2+Math.max(.4,v[i][b]*g*h/2))
  c.fill()})}
// upright bars standing on a line (direction 2). dir -1 hangs down
function reeds(c,x,y,w,h,get,o={}){const st=o.step||3,n=Math.floor(w/st+.01),bw=o.w||Math.max(1,st-1),dir=o.dir||1
 for(let i=0;i<n;i++){const v=peak(get,i,n),lv=Math.max(v[0],v[1]*.8,v[2]*.55);c.fillStyle=tone((centre(v)-.12)*1.35,o.a||1);const q=Math.max(1,lv*h);c.fillRect(x+i*st,dir>0?y+h-q:y,bw,q)}}
// a ring: get(i) all the way round, bar 1 at the top
function ringWave(c,x,y,r0,r1,get,o={}){const n=o.n||Math.round((r0+r1)*Math.PI/2.6),rot=(o.rot||0)*2*Math.PI-Math.PI/2
 for(let i=0;i<n;i++){const v=peak(get,i,n),t=rot+i/n*2*Math.PI,C=Math.cos(t),S=Math.sin(t);[[0,LO,1],[1,MI,.76],[2,HI,.44]].forEach(([b,k,g])=>{const e=r0+(r1-r0)*Math.max(.03,v[b]*g);c.strokeStyle=tone(k,o.a||1);c.lineWidth=o.w||1.7;c.beginPath();c.moveTo(x+C*r0,y+S*r0);c.lineTo(x+C*e,y+S*e);c.stroke()})}}

// ---------- record sleeves, all invented ----------
const PAL=[['#1f3a4d','#d9d3c3','#e07a4b'],['#c9b79c','#3a2f28','#8c4a32'],['#262a3f','#e3c565','#d8d5cc'],['#b5532f','#211b18','#e9dcc5'],['#5a2338','#f0b98d','#e8e0d2'],['#dfe1da','#2d5c73','#15242e'],['#93a8a0','#24302d','#efe9da'],['#5f7348','#e9e2c6','#2a3020'],['#e6e2d8','#1a1a1a','#c23b2a'],['#d5b13f','#2b2926','#efe7d0'],['#c96a28','#f3dfc0','#4a2413'],['#8ba3bd','#f0ece2','#33445c'],['#7d7a73','#e5e0d5','#282623'],['#33293f','#c9a6d1','#efe6ea'],['#4c3a2c','#c7a77c','#1d1612']]
const SL={}
function sleeve(i,label){const id=i;if(SL[id])return SL[id];const S=320,e=document.createElement('canvas');e.width=e.height=S;const c=e.getContext('2d'),[p,q,r]=PAL[i%PAL.length],R=rng(i+3);c.fillStyle=p;c.fillRect(0,0,S,S);c.fillStyle=q;c.strokeStyle=q
 const D=[()=>{for(let k=0;k<13;k++){c.fillStyle=k===8?r:q;const y=S*.94-k*k*1.72;c.fillRect(0,y,S,Math.max(1.5,11-k*.8))}},
 ()=>{const g=c.createLinearGradient(0,0,0,S);g.addColorStop(0,p);g.addColorStop(1,r);c.fillStyle=g;c.fillRect(0,0,S,S);c.fillStyle=q;c.beginPath();c.arc(S/2,S*1.02,S*.42,Math.PI,0);c.fill();c.fillStyle=p;c.beginPath();c.arc(S/2,S*1.02,S*.26,Math.PI,0);c.fill()},
 ()=>{for(let y=0;y<9;y++)for(let x=0;x<9;x++){const on=(x===6&&y===2);c.fillStyle=on?q:r;c.globalAlpha=on?1:.16+.2*R();c.fillRect(22+x*31,22+y*31,on?25:21,on?25:21)}c.globalAlpha=1},
 ()=>{c.lineWidth=20;for(let k=-3;k<9;k++){c.strokeStyle=k===3?r:q;c.beginPath();c.moveTo(k*46,S);c.lineTo(k*46+S*.72,0);c.stroke()}},
 ()=>{[[78,120,62],[168,84,80],[250,160,54]].forEach(([x,y,w],k)=>{c.fillStyle=k===1?q:r;c.beginPath();c.roundRect(x-w/2,y,w,w*1.36,w*.42);c.fill();c.fillRect(x-1,0,2,y)})},
 ()=>{c.fillStyle=q;c.fillRect(0,S*.56,S,S*.44);c.fillStyle=r;c.beginPath();c.moveTo(60,S*.56);c.lineTo(214,S*.56);c.lineTo(190,S*.66);c.lineTo(84,S*.66);c.fill();c.beginPath();c.arc(238,82,30,0,7);c.fillStyle=q;c.fill()},
 ()=>{for(let k=0;k<26;k++){c.strokeStyle=k%2?q:r;c.lineWidth=3;c.beginPath();for(let x=0;x<=S;x+=6)c.lineTo(x,14+k*12+Math.sin(x/38+k*.42)*(3+k*.75));c.stroke()}},
 ()=>{const z=80;for(let y=0;y<4;y++)for(let x=0;x<4;x++){c.fillStyle=(x+y*3)%4===1?r:q;const o=Math.floor(R()*4),X=x*z+(o%2)*z,Y=y*z+(o>1)*z;c.save();c.beginPath();c.rect(x*z,y*z,z,z);c.clip();c.beginPath();c.arc(X,Y,z,0,7);c.fill();c.restore()}},
 ()=>{c.fillStyle=q;c.fillRect(46,0,16,S);c.fillRect(120,0,16,S);for(let k=0;k<9;k++)c.fillRect(22,14+k*37,138,9);c.fillStyle=r;c.beginPath();c.arc(236,96,42,0,7);c.fill()},
 ()=>{for(let k=0;k<8;k++){c.fillStyle=k===5?r:q;c.fillRect(k*40,S-(k+1)*36,40,(k+1)*36-0);c.fillStyle=p;c.fillRect(k*40,S-(k+1)*36+9,40,3)}},
 ()=>{for(let k=9;k>0;k--){c.fillStyle=k%2?q:p;if(k===3)c.fillStyle=r;c.beginPath();c.ellipse(S*.5,S*.54,k*19,k*13.5,-.35,0,7);c.fill()}},
 ()=>{c.fillStyle=q;c.fillRect(28,52,S-56,150);c.fillStyle=r;c.beginPath();c.moveTo(28,202);c.lineTo(28,160);c.quadraticCurveTo(110,104,176,158);c.quadraticCurveTo(238,196,292,136);c.lineTo(292,202);c.fill();c.fillStyle=q;c.fillRect(28,232,120,7);c.fillRect(28,248,76,7)},
 ()=>{for(let k=0;k<7;k++){c.fillStyle=k%2?q:r;c.beginPath();c.moveTo(0,S);c.lineTo(0,70+k*38);c.lineTo(90+k*14,40+k*44);c.lineTo(190,96+k*34);c.lineTo(S,34+k*46);c.lineTo(S,S);c.fill()}},
 ()=>{for(let k=0;k<11;k++){c.globalAlpha=.1+k*.085;c.fillStyle=k===10?r:q;c.beginPath();c.arc(70+k*18,S/2,58,0,7);c.fill()}c.globalAlpha=1},
 ()=>{c.fillStyle=q;c.beginPath();c.arc(S/2,S/2,126,0,7);c.fill();c.fillStyle=r;c.beginPath();c.arc(S/2,S/2,126,-.5,1.7);c.lineTo(S/2,S/2);c.fill();c.fillStyle=p;c.beginPath();c.arc(S/2,S/2,30,0,7);c.fill()}]
 D[i%D.length]();c.globalAlpha=.05;for(let k=0;k<2600;k++){c.fillStyle=R()>.5?'#fff':'#000';c.fillRect(R()*S,R()*S,1.6,1.6)}c.globalAlpha=1
 return SL[id]=e.toDataURL('image/jpeg',.9)}
const img=(t,cl='')=>`<img class="slv ${cl}" src="${sleeve(t.sleeve)}" alt="">`
// a rounded contour of a set, used as its icon
const contour=(pts,w=26,h=14)=>{const a=Math.min(...pts),b=Math.max(...pts),X=i=>1+i/(pts.length-1)*(w-2),Y=v=>h-2-(v-a)/(b-a||1)*(h-4);let d=`M${X(0)} ${Y(pts[0])}`;for(let i=1;i<pts.length;i++){const m=(X(i-1)+X(i))/2;d+=`C${m} ${Y(pts[i-1])} ${m} ${Y(pts[i])} ${X(i)} ${Y(pts[i])}`}return `<svg class="ctr" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true"><path d="${d}"/></svg>`}
const NOTE={double:'Two copies',better:'Better copy waiting',drive:'Drive not connected',nokey:'No key, no tempo',new:'Not heard yet',keeper:'Kept join'}
const LOGO='<svg class="logo" viewBox="0 0 34 16" aria-hidden="true"><path d="M1 13h8.5C17 13 17 3 24.500 3H33" fill="none" stroke="currentColor" stroke-width="2.600"/></svg>'
// Atlas geometry: three playable columns get 60 % of the width, plus or minus 3 % gets two thirds of the height
const colX=s=>{let x=0;for(let k=-5;k<s;k++)x+=Math.abs(k)<=1?.2:.4/9;return x+(Math.abs(s)<=1?.1:.2/9)}
const colW=s=>Math.abs(s)<=1?.2:.4/9
const pY=p=>{const a=Math.abs(p),v=a<=3?a/3*.333:.333+(Math.min(a,8)-3)/5*.167;return .5-Math.sign(p)*v}
