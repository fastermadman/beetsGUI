"""Pick the Lucide icons Segue uses: npm pack lucide-static, unpack it, then python3 icons.py <package folder>"""
import json,re,os,sys
P=sys.argv[1]
tags=json.load(open(P+'/tags.json'))
UI=dict(add='folder-down',lib='library',health='activity',hist='history',out='share',plus='plus',search='search',play='play',pause='pause',next='skip-forward',prev='skip-back',x='x',check='check',more='ellipsis',right='chevron-right',left='chevron-left',down='chevron-down',up='arrow-up',gear='settings-2',listen='headphones',pin='pin',undo='undo-2',trash='trash-2',image='image',pencil='pencil',refresh='refresh-cw',swap='arrow-left-right',disc='disc-3',folder='folder',drive='hard-drive',usb='usb',file='file-music',list='list-music',warn='triangle-alert',spark='sparkles',tag='tag',cols='columns-3',person='user',copy='copy',plug='plug',hand='hand',eye='eye',speaker='volume-2',bookmark='bookmark',wheel='chart-pie',wrench='wrench',flag='flag',route='route',layers='layers',finder='app-window-mac',info='info')
TAGS='moon sun cloud-fog cloud-rain cloud-sun snowflake flame droplet waves wind zap leaf flower-2 tree-pine mountain sunrise sunset stars umbrella door-open door-closed footprints car train-front bike plane ship map-pin house building-2 factory cog hammer cooking-pot coffee wine beer utensils sofa bed lamp hand hand-metal heart heart-crack smile frown ghost skull eye brain dumbbell person-standing users baby cat dog bird fish bug rocket anchor compass hourglass clock timer calendar repeat shapes circle triangle square diamond star crown gem key lock bell megaphone mic drum guitar piano music radio speaker disc-3 headphones link-2 puzzle paintbrush palette camera film book-open feather swords shield bomb trophy target magnet infinity tag'.split()
def inner(n):
    s=open(f'{P}/icons/{n}.svg').read(); s=re.sub(r'<!--.*?-->','',s,flags=re.S)
    return re.sub(r'\s+',' ',re.search(r'<svg[^>]*>(.*)</svg>',s,re.S).group(1)).strip()
miss=[n for n in list(UI.values())+TAGS if not os.path.exists(f'{P}/icons/{n}.svg')]
print('missing',miss)
T=[n for n in dict.fromkeys(TAGS) if n not in miss]
o={k:inner(v) for k,v in UI.items() if v not in miss}
open('src/icons.js','w').write('// Lucide icons, ISC licence, copyright Lucide Icons and Contributors. Made by icons.py\nconst UI='+json.dumps(o,separators=(',',':'))+'\nconst TAGI='+json.dumps({n:inner(n) for n in T},separators=(',',':'))+'\nconst TAGW='+json.dumps({n:tags.get(n,[])[:14] for n in T},separators=(',',':'))+'\n')
