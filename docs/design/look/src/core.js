// ---------- icons ----------
const icon=(n,c='')=>`<svg class="ic ${c}" viewBox="0 0 24 24" aria-hidden="true">${UI[n]||TAGI[n]||''}</svg>`
const MK={need:'<svg class="mk" viewBox="0 0 14 14"><circle cx="7" cy="7" r="5" fill="currentColor"/></svg>',
double:'<svg class="mk" viewBox="0 0 14 14"><path d="M1.500 1.500h8v8h-8zM4.500 4.500h8v8h-8z" fill="none" stroke="currentColor"/></svg>',
better:'<svg class="mk" viewBox="0 0 14 14"><path d="M7 12V2.500M3 6.500l4-4 4 4" fill="none" stroke="currentColor" stroke-width="1.500"/></svg>',
drive:'<svg class="mk" viewBox="0 0 14 14"><rect x="1.500" y="2.500" width="11" height="9" rx="1.500" fill="none" stroke="currentColor" stroke-dasharray="2.400 2"/></svg>',
nokey:'<svg class="mk" viewBox="0 0 14 14"><circle cx="7" cy="7" r="5" fill="none" stroke="currentColor" stroke-dasharray="2.200 2"/></svg>'}

// ---------- your words. Each has an icon you can change ----------
const WORDS=[['3 am','moon'],['glue','link-2'],['fog','cloud-fog'],['hands','hand'],['slow burn','flame'],['walking home','footprints'],['sunday','coffee'],['kitchen','cooking-pot'],['machine room','cog'],['rain on windows','cloud-rain'],['opens the floor','door-open'],['odd one','shapes'],['handle with care','zap'],['too long, still good','hourglass']].map(([w,i])=>({w,i}))
const PADKEYS='QWERASDFZXCV'
const wordOf=w=>WORDS.find(x=>x.w===w)
const wic=w=>`<svg class="ic wi" viewBox="0 0 24 24" aria-hidden="true">${TAGI[wordOf(w)?.i||'tag']}</svg>`
const wtag=w=>`<b class="wd mu">${wic(w)}<span>${w}</span></b>`
// a sensible first icon: look the word up in Lucide's own keywords, else a plain tag
function iconFor(s){const W=s.toLowerCase().split(/[^a-z0-9]+/).filter(x=>x.length>2);let best='tag',n=0;for(const k in TAGW){const T=[...k.split('-'),...TAGW[k]];const q=W.reduce((a,w)=>a+(k===w?5:T.includes(w)?3:T.some(t=>t.length>3&&(t.startsWith(w)||w.startsWith(t)))?1:0),0);if(q>n){n=q;best=k}}return best}

// ---------- 10,412 invented tracks ----------
const BIG=(()=>{const a='Amber,Low,Paper,North,Quiet,Second,Hollow,Glass,Slow,Tin,Salt,Winter,Blue,Late,Empty,Bright,Lost,Open,Soft,Iron,Early,Green,Folded,Seven,Distant,Small,Wet,Borrowed,Painted,Last'.split(','),b='Harbour,Signal,Garden,Machine,Weather,Kiosk,Corridor,Ferry,Lantern,Meadow,Engine,Letter,Orchard,Bridge,Station,Window,Pulse,River,Drawer,Antenna,Ladder,Field,Market,Tunnel,Mirror,Canal,Stairs,Chorus,Yard,Tide'.split(','),f='Ada,Bo,Ines,Milo,Runa,Teo,Vida,Emil,Noor,Sanna,Otto,Lea,Jonas,Mika,Alba,Karl'.split(','),l='Brask,Winther,Okoro,Lindqvist,Marsh,Ferro,Dahl,Novak,Sato,Reyes,Holm,Vance,Aker,Petit'.split(',')
 const o=[...TR],r=rng(99),kw=[5,3,4,6,8,10,13,15,11,7,5,4]
 const pick=()=>{let x=r()*91,i=0;while(x>kw[i])x-=kw[i++];return Math.min(i,11)+1}
 while(o.length<10412){const i=o.length,al=b[Math.floor(i/9)%30]+' '+a[Math.floor(i/270)%30],g=Math.floor(i/9),e=r(),nk=r()<.022
  o.push({i,title:a[Math.floor(r()*30)]+' '+b[Math.floor(r()*30)],artist:f[g%16]+' '+l[(g*7)%14],album:al,key:nk?'':pick()+(r()<.72?'A':'B'),bpm:nk?null:Math.round((122+(r()+r()+r()-1.5)*13)*10)/10,energy:e<.62?1+Math.floor(r()*2.4+r()*2.6):null,mine:e<.3,words:r()<.3?[WORDS[Math.floor(r()*r()*14)].w]:[],plays:r()<.4?0:Math.floor(r()*r()*30),len:Math.round(210+r()*230),form:FORMS[Math.floor(r()*8)],sleeve:g%15,fmt:['ALAC','FLAC','AIFF','MP3','ALAC'][Math.floor(r()*5)],note:r()<.012?'double':r()<.01?'better':'',seed:i+11})}
 for(const t of o)if(!t.key)t.note='nokey';return o})()
const mu=(s,c='')=>`<span class="mu ${c}">${s}</span>`
const nf=n=>n.toLocaleString('en-GB')

// ---------- key colours: a setting, off at first ----------
const KH=[175,145,115,85,55,25,355,325,295,265,235,205]
const kcol=(k,a=1)=>k?`oklch(${/B/.test(k)?.86:.76} ${/B/.test(k)?.09:.125} ${KH[parseInt(k)-1]} / ${a})`:'transparent'
const keyB=k=>k?`<span class="kb mu" ${S.camelot?`style="background:${kcol(k)};color:#171614"`:''}>${k}</span>`:'<u>set</u>'

// ---------- state ----------
const S={view:'library',arg:'',th:'dark',long:false,cse:'normal',up:'tempo',camelot:false,badge:false,shape:'slow',sel:B,items:[],ghosts:[],lib:'tracks',marks:new Set(),row:B,dir:'lift',mode:'map',loop:4,slip:0,swap:141,filt:true,snap:8,tool:'',jobs:.61,arcSel:null,played:0,streak:[]}
S.items=[...['Harbour','Slow Glass','Night Kiosk','Copper Line','Low Tide'].map(n=>({t:by(n)})),{t:by('Quarry'),must:1,at:38},{t:by('Relay'),must:1,at:45.4},{t:by('Orchard Wall'),must:1,at:54.500}]
function placed(list=S.items){let m=0;return list.map(x=>{const s=x.at!=null?Math.max(m,x.at):m,gap=x.at!=null&&x.at>m+.6?s-m:0;m=s+x.t.len/60-.95;return {...x,m:s,gap,end:m+.95}})}
const firstGap=()=>{const p=placed(),i=p.findIndex(x=>x.gap);return i<0?p.length:i}
cur=()=>S.items[Math.max(0,firstGap()-1)]?.t||A
const inSet=t=>S.items.some(x=>x.t===t)
const SHAPES={slow:['Slow burn','warm-up',u=>u<.84?.06+.9*Math.pow(Math.sin(u/.84*Math.PI/2),1.5):.96-(u-.84)*2.6],plateau:['Peak plateau','peak slot',u=>u<.25?.2+.7*Math.sin(u/.25*Math.PI/2):.88+.07*Math.sin((u-.25)*22)],waves:['Waves','long club sets',u=>.15+.5*u+.24*Math.sin(u*18-1.500)],journey:['Journey','all night',u=>u<.4?.1+.7*Math.sin(u/.4*Math.PI/2):u<.6?.8-.45*Math.sin((u-.4)/.2*Math.PI/2):.35+.62*Math.sin((u-.6)/.4*Math.PI/2)],sunrise:['Sunrise','closing',u=>.92-.72*Math.sin(u*1.5)+(u>.8?(u-.8)*1.300:0)],air:['Afternoon','open air',u=>.3+.16*Math.sin(u*9)+.12*u]}
const OWN=Array(9).fill(.5);SHAPES.own=['Your own','drawn by hand',u=>{const x=clamp(u)*8,i=Math.min(7,Math.floor(x)),t=x-i,e=t*t*(3-2*t);return mix(OWN[i],OWN[i+1],e)}]
const planAt=m=>clamp(SHAPES[S.shape][2](clamp(m/60)))

// ---------- undo, small words at the foot ----------
const UNDO=[];let toastT
const snap=()=>UNDO.push({items:S.items.map(x=>({...x})),facts:TR.map(t=>[t.energy,t.mine,[...t.words]])})
function undo(){const u=UNDO.pop();if(!u)return say('Nothing to undo');S.items=u.items;S.ghosts=[];TR.forEach((t,i)=>[t.energy,t.mine,t.words]=u.facts[i]);say('Undone');draw();Line.go()}
function say(s,u){const e=$('.say');e.innerHTML=`<span>${s}</span>`+(u?`<button data-a="undo">Undo <kbd>⌘Z</kbd></button>`:'');e.classList.add('on');clearTimeout(toastT);toastT=setTimeout(()=>e.classList.remove('on'),4200)}
function setEnergy(t,n){snap();if(t.energy===n&&t.mine){t.energy=null;t.mine=false}else{t.energy=n;t.mine=true}}
function setWord(t,w){snap();const i=t.words.indexOf(w);i<0?t.words.push(w):t.words.splice(i,1)}
const pips=(t,big)=>`<span class="pips ${t.mine?'mine':''} ${big?'big':''}">${[1,2,3,4,5].map(i=>big?`<button data-a="energy:${i}" class="${i<=(t.energy||0)?'on':''}" aria-label="Energy ${i}"><i></i><kbd>${i}</kbd></button>`:`<i class="${i<=(t.energy||0)?'on':''}"></i>`).join('')}</span>`
const pads=(t,n=12)=>`<div class="pads">${WORDS.slice(0,n).map((x,i)=>`<button data-a="word:${x.w}" class="${t.words.includes(x.w)?'on':''}">${wic(x.w)}<span class="mu">${x.w}</span><kbd>${PADKEYS[i]}</kbd></button>`).join('')}</div>`
const padWord=k=>{const i=PADKEYS.indexOf(k.toUpperCase());return k.length===1&&i>=0?WORDS[i]?.w:null}

// ---------- a longer language, to test every width. Vowels, l and s doubled: about 40 % longer ----------
const PS={l:'ll',s:'ss',a:'åa',e:'ëe',i:'ïi',o:'ôo',u:'üu',y:'ÿy'}
const tl=s=>S.long?String(s).replace(/[aeiouyls]/g,c=>PS[c]):s
const RAWT=new WeakMap()
function pseudo(root){const w=document.createTreeWalker(root,4),L=[];while(w.nextNode())L.push(w.currentNode);for(const n of L){const p=n.parentElement;if(!p||p.closest('.mu,kbd,svg,style,script')||!/[a-z]/i.test(n.data))continue;let r=RAWT.get(n);if(!r||r.out!==n.data){r={src:n.data,out:n.data};RAWT.set(n,r)}const o=tl(r.src);if(o!==n.data){r.out=o;n.data=o}}
 for(const e of root.querySelectorAll?.('input[placeholder]')||[]){e.dataset.ph??=e.placeholder;const o=tl(e.dataset.ph);if(e.placeholder!==o)e.placeholder=o}}

// ---------- the join between Low Tide and Paper Lanterns, in the bars of the mix. You can change it ----------
const LS=121,LE=()=>LS+4*S.loop,BS=()=>129+S.slip
const aBar=b=>b<LS?b:b<LE()?LS+(b-LS)%4:b-4*(S.loop-1),bBar=b=>b-BS()+1
const J={volA:b=>b<LE()+8?1:clamp(1-(b-LE()-8)/8),bassA:b=>b<S.swap?1:0,volB:b=>clamp((b-BS()+1)/3),bassB:b=>b<S.swap?0:1,filtB:b=>S.filt?clamp((b-129)/22+Math.sin(b*.8)*.05*(b<153),0,1):1}
const gA=b=>{const v=at(A,aBar(b)),g=J.volA(b);return [v[0]*g*J.bassA(b),v[1]*g,v[2]*g]}
const gB=b=>{const v=at(B,bBar(b)),g=J.volB(b);return [v[0]*g*J.bassB(b),v[1]*g*(.55+.45*J.filtB(b)),v[2]*g*(.3+.7*J.filtB(b))]}

// ---------- the eight, for any track ----------
const EIGHT0=EIGHT
function eight(a=cur()){if(a===A)return EIGHT0.filter(t=>!inSet(t)).concat(TR.filter(t=>t.key&&!inSet(t)&&!EIGHT0.includes(t)&&Math.abs(steps(t.key,a))<=1&&Math.abs(pct(t,a))<4)).slice(0,8)
 return TR.filter(t=>t.key&&t.note!=='drive'&&!inSet(t)&&t!==a).map(t=>({t,q:Math.abs(steps(t.key,a))*1.6+Math.abs(pct(t,a))*.7-(t.plays?.3:.5)})).sort((x,y)=>x.q-y.q).slice(0,8).map(x=>x.t)}
function why(t,a=cur()){if(a===A&&WHY[t.title])return WHY[t.title];const s=steps(t.key,a),p=pct(t,a),d=(t.energy&&a.energy)?t.energy-a.energy:null
 return {n:s===0?'Same key. The chords share every note.':Math.abs(s)===1?'One key step apart. They share six of seven notes.':Math.abs(s)+' key steps apart. Best over drums only.',l:'Both have low end from bar 1.',b:'Swap bass at 9',t:Math.abs(p).toFixed(1)+' % '+(p<0?'slower.':'faster.')+(Math.abs(p)>2.500?' Near your limit.':''),e:d==null?'Not marked yet.':d===0?'Level.':d>0?'Up '+(d>1?d+' steps.':'one step.'):'Down '+(d<-1?-d+' steps.':'one step.'),s:t.plays?'played '+(t.plays===1?'once':t.plays===2?'twice':t.plays+' times'):'never played'}}
