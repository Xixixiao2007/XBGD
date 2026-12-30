import numpy as np, cv2 as cv
from functools import lru_cache
from pathlib import Path

# Independent, stationary glyphs shared by both tab layouts, excluding underline.
def ink(bgr):
    v=cv.cvtColor(bgr,cv.COLOR_BGR2GRAY)
    return cv.subtract(v,cv.GaussianBlur(v,(15,15),3))

def layout(a):
    target=ink(a[981:1161,:2070])
    votes=[]
    for x,t in tabs():
        if x+t.shape[1]+16>target.shape[1]:continue
        m=cv.matchTemplate(target[:,x-16:x+t.shape[1]+16],t,cv.TM_CCOEFF_NORMED)
        _,score,_,(_,y)=cv.minMaxLoc(m)
        if score>.53:votes.append(y+981+23)
    for center in (1033,1119):
        if sum(abs(y-center)<=10 for y in votes)>=3:return center
    return None

@lru_cache(None)
def tabs():
    p=np.load(Path(__file__).parent/'build_tabs.npz')
    return [(int(k[1:]),p[k]) for k in p.files]

def locate(a):
    # The strip slides upward after placement, independently of the tab text.
    profile=cv.inRange(a[1217:1284],(52,62,65),(99,105,111)).mean(1)
    rise=np.flatnonzero(profile>85)
    shift=int(rise[0])-4 if rise.size and rise[0]>9 else 0
    region=a[1220+shift:1380+shift]
    w=region.shape[1]
    # Side walls have a neutral dark fill, unlike the gaps and the icon centre.
    color=cv.inRange(region,(52,62,65),(99,105,111)).astype(np.float32)/255
    edge=color[45:91].mean(0)
    top=color[6:18].mean(0)
    x=np.arange(80,w-79)
    def sample(v,offsets):
        return v[(x[:,None]+offsets).clip(0,w-1)].mean(1)
    wall=sample(edge,[-75,-72,-68,68,72,75])
    gap=sample(edge,[-89,-87,-85,85,87,89])
    fill=sample(top,[-40,-32,-24,24,32,40])
    score=wall-gap+.45*fill
    # Vote on the repeated pitch instead of treating a strong icon edge as a centre.
    vote=np.bincount(x%174,weights=np.maximum(0,score-.36),minlength=174)
    # Maximize symmetry about the gap; averaging the plateau prevents a few
    # pixels of left/right jitter from moving the quantity crop.
    peak=int(np.argmax(vote))
    delta=np.arange(-5,6)
    weights=np.maximum(0,vote[(peak+delta)%174]-.65*vote[peak])
    phase=round(peak+np.average(delta,weights=weights))%174 if weights.sum() else peak
    select=None
    mask=cv.inRange(a[1190+shift:1400+shift],(210,225,225),(255,255,255))
    for contour in cv.findContours(mask,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
        left,y,width,h=cv.boundingRect(contour)
        if 158<width<190 and 158<h<190:
            select=round(left+width/2)
            phase=select%174
            break
    if select is None and vote[phase]<.36:return []
    centres=x[x%174==phase]
    return [(int(z),1300+shift,bool(z==select)) for z in centres if z==select or (wall[z-80]>.38 and fill[z-80]>.16)]

