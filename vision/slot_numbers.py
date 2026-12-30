import cv2 as cv,numpy as np
from pathlib import Path
def components(img,bar):
    mask=cv.inRange(img,(128,163,170),(217,239,245)) if bar else cv.inRange(img,(18,38,53),(87,104,121))
    _,label,stats,_=cv.connectedComponentsWithStats(mask)
    out=[]
    for num,(x,y,w,h,a) in enumerate(stats[1:],1):
        if bar:
            if not (6<w<21 and 20<h<29 and 5<=y<=13 and 60<a<300):continue
        elif not (x>=10 and 4<w<16 and 13<=h<=20 and 1<=y<=15 and 31<a<161):continue
        patch=(label[y:y+h,x:x+w]==num).astype(np.float32)
        out.append((x+w/2,cv.resize(patch,(14,20))))
    return sorted(out,key=lambda v:v[0])
def train():
    ref={}
    for bar,examples in [(False,{2:'3',5:'2',13:'4',17:'99',19:'53',20:'21',21:'77',22:'94',23:'10',24:'78'}),(True,{0:'1',1:'4',13:'3',15:'5',16:'9',21:'2',25:'10',26:'26',46:'28',102:'72'})]:
        kind,w,h=('bar',71,41) if bar else ('bag',56,36)
        a=cv.imread(f'local/v2/{kind}digits.png')
        for i,digits in examples.items():
            y,x=divmod(i,a.shape[1]//w)
            items=components(a[y*h:y*h+h,x*w:x*w+w],bar)
            if len(items)!=len(digits):print('skip',i,digits);continue
            for d,(_,patch) in zip(digits,items):ref[kind+d]=patch
    ref['bag6']=ref['bar6']
    print(ref.keys())
    np.savez_compressed('local/v2/numbers.npz',**ref)
if __name__=='__main__':train()
data=np.load('local/v2/numbers.npz')
banks={b:np.array([data[('bar' if b else 'bag')+str(n)] for n in range(10)]) for b in [True,False]}
def count(tile,bar):
    patch=tile[107:148,82:153] if bar else tile[82:118,70:126]
    parts=components(patch,bar)
    if not parts:return None
    digits=''
    for x,glyph in parts:
        err=np.mean(np.abs(banks[bar]-glyph),axis=(1,2))
        idx=err.argsort()
        if err[idx[0]]>.253 or err[idx[1]]-err[idx[0]]<.012:return None
        digits+=str(idx[0])
    if len(digits)>2 or digits.startswith('0'):return None
    if bar:
        if abs(parts[-1][0]-46)>6:return None
    elif abs(sum(x for x,_ in parts)/len(parts)-31)>6:return None
    return int(digits)

