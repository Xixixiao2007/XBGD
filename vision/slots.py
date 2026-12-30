import cv2 as cv,numpy as np
from slot_numbers import count
def bag_cells(a):
    w=a.shape[1]
    roi=cv.resize(a[:,w-900:],(450,720),interpolation=cv.INTER_AREA)
    circles=cv.HoughCircles(cv.cvtColor(roi,cv.COLOR_BGR2GRAY),cv.HOUGH_GRADIENT,1,49,param1=65,param2=24,minRadius=26,maxRadius=31)
    if circles is None:return []
    pts=[(int(x*2+w-900),int(y*2)) for x,y,r in circles[0] if 77<=x<=345 and 81<=y<=602]
    rows=[]
    for x,y in sorted(pts,key=lambda p:p[1]):
        if not rows or y-rows[-1][0][1]>58:rows.append([])
        rows[-1].append((x,y))
    return [(x,y,False) for row in rows for x,y in sorted(row)]
from build_layout import locate as bar_cells
def extract(a,bar,row=None):
    r=80 if bar else 64
    for x,y,sel in (bar_cells(a,row) if bar else bag_cells(a)):
        tile=a[y-r:y+r,x-r:x+r].copy()
        if tile.shape[:2]!=(2*r,2*r):continue
        yield dict(x=x,y=y,selected=sel,tile=tile,qty=count(tile,bar))
from pathlib import Path
from functools import lru_cache
from flora_match import match
with np.load("local/v3/flora.npz") as archive:
    ROOTS={str(k):str(n) for k,n in archive['names']}
ROOTS.update({n:n for n in list(ROOTS.values())})

@lru_cache(maxsize=1)
def bank():
    parts=[np.load(f) for f in sorted(Path('local/v2').glob('dict*.npz'))]
    names=np.concatenate([p['names'] for p in parts])
    icons=np.concatenate([p['images'] for p in parts]).astype('f')
    # Gardening icons in the plant table are full plants, not harvested flowers.
    for row in names:
        if row[1]=='种植' and row[0] in ROOTS:row[0]+='株'
    alpha=icons[:,:,:,3:]/255
    rgb=icons[:,:,:,:3]*alpha
    # Compare alpha-composited templates at native UI scale, excluding count, badge and corners.
    y,x=np.mgrid[:32,:32]
    keep=((x-15.5)**2+(y-15.5)**2<253)&~((y>=23)&((x>19)|(x<11)))
    m=rgb[:,keep];a=alpha[:,keep,0]
    return names,keep,m.reshape(len(m),-1),a,(m*m).sum((1,2)),(m*a[:,:,None]).sum(1),(a*a).sum(1)
def identify(img,bar,row=None):
    return match_cells(list(extract(img,bar,row)),bar)

def match_cells(slots,bar=False):
    if not slots:return slots
    names,keep,m,a,s2,sa,aa=bank()
    bg=[];tiles=[]
    for q in slots:
        t=q['tile'];r=len(t)//2
        y,x=np.mgrid[-r:r,-r:r]
        ring=(x*x+y*y)
        lo,hi=(66,75) if bar else (49,55)
        bg.append(np.median(t[(ring>=lo*lo)&(ring<=hi*hi)&(y<25)],axis=0))
        tiles.append(t)
    bg=np.array(bg,dtype='f')
    sq=s2[None,:]-2*bg@sa.T+(bg**2).sum(1)[:,None]*aa
    scores=[]
    for radius in ([60,65,71,77] if bar else [46,49,53]):
        v=np.array([cv.resize(t[r-radius:r+radius,r-radius:r+radius],(32,32),interpolation=cv.INTER_AREA)[keep] for t in tiles],dtype='f')-bg[:,None,:]
        dot=v.reshape(len(v),-1)@m.T-(v*bg[:,None,:]).sum(2)@a.T
        scores.append(2*dot/np.maximum(sq+(v*v).sum((1,2))[:,None],1))
    for q,score in zip(slots,np.max(scores,axis=0)):
        i=int(score.argmax())
        j=int(np.where(names[:,0]==names[i,0],-10,score).argmax())
        q.update(kind=str(names[i,1]),name=str(names[i,0]),score=float(score[i]),gap=float(score[i]-score[j]),alt=str(names[j,0]))
    return slots
def scan_slots(image,bar,category,row=None):
    items=identify(image,bar,row)
    for q in items:
        s,g=q['score'],q['gap']
        flower=False
        if (bar or '种植及材料' in category) and (q['name'] in ROOTS or s<.86):
            n,f,margin,alt=match(q['tile'],bar)
            bud=n.endswith('苞')
            # Green shoots share their graphic across varieties. Require visible petals.
            if bud and not bar:
                b0,g0,r0=q['tile'][19:61,26:102].astype('f').transpose(2,0,1)
                tips=((r0>130)&(r0>g0-13)&(r0>b0+18))|((b0>150)&(b0>g0+15))|((r0>216)&(g0>219)&(b0>215))
                if tips.sum()<275:f=0
            if ((bud and f>=.71) or (not bud and f>=.845)) and (n==q['name'] or f>=s-.015):
                flower=True
                s,g=f,margin
                q.update(name=n,kind='种植',score=s,gap=g,alt=alt)

        if not bar and any(tag in category for tag in ('种植及材料','消耗品','生物','服装','家具')):
            allowed=next(kinds for tag,kinds in [('种植及材料',('材料','种植','食材')),('消耗品',('材料','种植','食材','料理')),('生物',('生物','材料','食材')),('服装',('服装',)),('家具',('家具',))] if tag in category)
            if q['kind'] not in allowed:s=0
        q['ok']=(s>=.86 and g>=.035) or (s>=.955 and g>=.02)
        if flower:
            if bud:
                q['ok']=(s>=.79 and g>=.023 or s>=.89 and g>=.014 or bar and s>=.745 and g>=.055)
            else:q['ok']=s>=.85 and g>=.025
        if q['name'] in ROOTS:q['flower']=ROOTS[q['name']]
        q['label']=q['name'] if q['ok'] else (q['name']+'？' if (flower and s>=.72 and g>.012 or s>=.8 and g>.02 or s>=.74 and g>.1) else '待辨认')
    return items

def totals(items):
    groups={}
    for q in items:
        if q['ok']:groups.setdefault(q['name'],[]).append(q['qty'])
    return {n:sum(values) for n,values in groups.items() if None not in values}


