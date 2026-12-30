from functools import lru_cache
import numpy as np
import cv2 as cv
@lru_cache(None)
def refs():
    f=np.load('local/v3/flora.npz')
    labels=f['names'][:,0]
    masks=[];rgb=[]
    for name in labels:
        a=cv.imdecode(np.fromfile('local/v3/'+name+'.png',np.uint8),-1)
        alpha=a[:,:,3].astype('f')/255
        alpha[alpha<.53]=0
        masks.append(cv.resize(alpha,(28,28),interpolation=cv.INTER_AREA))
        rgb.append(cv.resize(a[:,:,:3]*alpha[:,:,None],(28,28),interpolation=cv.INTER_AREA))
    return labels,np.array(masks),np.array(rgb)

def match(tile,bar):
    names,alpha,rgb=refs()
    r=len(tile)//2
    yy,xx=np.mgrid[-r:r,-r:r]
    d=xx*xx+yy*yy
    lo,hi=(66,75) if bar else (49,55)
    bg=np.median(tile[(d>=lo*lo)&(d<=hi*hi)&(yy<25)],axis=0).astype('f')
    target=rgb-alpha[:,:,:,None]*bg
    y,x=np.mgrid[:28,:28]
    mask=(((x-13.5)**2+(y-13.5)**2<190)&~((y>=20)&((x>16)|(x<10)))).astype('f')
    mask[y<14]*=1.5
    if bar:
        pointer=cv.inRange(tile,(0,178,225),(112,245,255))
        for left,top,width,height,area in cv.connectedComponentsWithStats(pointer)[2][1:]:
            if 30<=width<=46 and 33<=height<=47 and 530<area<950 and top>=60:
                mask[(abs((x-13.5)*4.8+r-left-width/2)<width/2+10)&(abs((y-13.5)*4.8+r-top-height/2)<height/2+10)]=0
    crops=[]
    for z in ([61,65,69,73] if bar else [46,49,52]):
        for dx,dy in [(0,0),(-3,0),(3,0),(0,3),(0,-3)]:
            if z+3>r:continue
            crops.append(cv.resize(tile[r-z+dy:r+z+dy,r-z+dx:r+z+dx],(28,28),interpolation=cv.INTER_AREA))
    v=np.array(crops,dtype='f')-bg
    flat=lambda a:a.reshape(len(a),-1)
    w=mask[:,:,None]
    dot=flat(v*w)@flat(target).T
    denom=flat(v*v*w).sum(1)[:,None]+flat(target*target*w).sum(1)
    scores=2*dot/np.maximum(denom,1)
    best=scores.max(0)

    idx=best.argsort()[-8:][::-1]
    if best[idx[0]]>.65:
        # Rerank near matches using pixels that differ in colour, not shared foliage.
        group=idx[best[idx]>best[idx[0]]-.082]
        if len(group)>1:
            use=(np.min(alpha[group],axis=0)>.68)&(y<16)
            dif=target[group].std(axis=0).mean(axis=2)
            use &= dif>6
            if use.sum()>=5:
                delta=v[:,None,use,:]-target[None,group][:,:,use,:]
                err=np.minimum(np.abs(delta),80).mean(axis=(2,3))
                fit=(scores[:,group]-err*.003).max(0)
                best[group]+=fit-fit.max()
    # Compare the visible hue of the bud tips at full tile resolution.
    leader=int(np.argmax(best))
    if (bar or "紫罗兰" in names[leader]) and best[leader]>.65 and names[leader].endswith("苞"):
        group=idx[(best[idx]>best[leader]-.23) & np.array([names[i].endswith("苞") for i in idx])]
        group=np.array([i for i in group if np.mean(abs(alpha[i]-alpha[leader]))<.14],dtype=int)
        if len(group)>1:
            colors=raw()[group]
            m=(colors[:,:32,:,3].min(0)>149)&(colors[:,:32,:,:3].std(0).mean(2)>8)
            if m.sum()>12:
                ref=colors[:,:32,:,:3][:,m,:].astype('f')
                actual=cv.resize(tile[r-int(r*.79):r+int(r*.79),r-int(r*.79):r+int(r*.79)],(64,64),interpolation=cv.INTER_AREA)
                loc=cv.dilate(m.astype('uint8'),np.ones((5,5),'uint8'))>0
                pix=actual[:32][loc].astype('f')
                def color(x):
                    return x-.77*x.mean(-1,keepdims=True)
                # Dominant high-light pixels suppress shadows, outlines and UI backplate.
                pix=pix[abs(pix-bg).max(1)>24]
                if len(pix)>6:
                    pix=pix[pix.mean(1)>=np.percentile(pix.mean(1),68)]
                    ref=np.array([v[v.mean(1)>=np.percentile(v.mean(1),55)].mean(0) for v in ref])
                    err=np.abs(color(ref)-color(np.median(pix,0))).mean(1)
                    best[group]-=np.minimum(.18,(err-err.min())*.008)
    # Red and rose-tea protea share the same foliage. Their petal
    # midtones separate reliably even where the highlights look identical.
    i,j=best.argsort()[-2:][::-1]
    if bar and {names[i],names[j]}=={'红帝王花花苞','瑰茶帝王花花苞'} and best[i]>.72:
        b,g,red=cv.split(tile[r-62:r+25,r-61:r+62].astype('f'))
        tips=(red-g>35)&(red>116)&(b>75)
        if tips.sum()>=110:
            blue_green=float(np.median((b-g)[tips]))
            if 3<blue_green<11:return str(names[i]),float(best[i]),0.,str(names[j])
            choice='红帝王花花苞' if blue_green>=11 else '瑰茶帝王花花苞'
            if names[i]!=choice:
                best[i],best[j]=best[j],best[i]
                i,j=j,i
            # Add the independent midtone margin, bounded by petal separation.
            best[j]-=min(.07,abs(blue_green-7)*.005)
    return str(names[i]),float(best[i]),float(best[i]-best[j]),str(names[j])

@lru_cache(None)
def raw():
    return np.load("local/v3/flora.npz")["images"]


