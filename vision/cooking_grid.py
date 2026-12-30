"""Cooking cards on the left, normalized to a 2560-wide frame."""
import cv2 as cv
import numpy as np
from slots import bank

yy,xx=np.mgrid[-75:75,-75:75]
RING=(xx**2+yy**2>=68**2)&(xx**2+yy**2<=74**2)
def rows(frame):
 b,g,r=cv.split(frame[:,100:815])
 bright=((b>200)&(g>225)&(r>228)).mean(1)>.66
 bright[:175]=False
 bright[len(frame)-132:]=False
 edges=np.flatnonzero(np.diff(np.r_[False,bright,False])).reshape(-1,2)
 bars=[(a+b)//2 for a,b in edges if 5<=b-a<=22]
 starts=[y+124 for y in bars if any(29<=y-z<=41 for z in bars)]
 if not starts:return []
 anchor=starts[0]
 return [round(anchor+i*307.2) for i in range(-5,6) if 197<=anchor+i*307.2<=len(frame)-160]

def cooking_cards(frame,food,category):
 centers=rows(frame)
 if not centers:return {}
 names,keep,m,alpha,*_=bank()
 sel=np.array([k=='料理' and n in food and food[n][0].startswith(category) for n,k in names])
 names=names[sel,0]
 if len(names)<2:return {}
 rgb=m[sel].reshape(len(names),-1,3)
 opacity=alpha[sel,:,None]
 result={}
 for y in centers:
  for x in (196,459,722):
   # Fit the rendered icon over the card's own background. Dimmed cards
   # (missing ingredients) also dim the border; unlearned ones do not.
   bg=np.median(frame[y-75:y+75,x-75:x+75][RING],axis=0).astype('f')
   border=frame[y:y+20,x-115:x-105].mean()
   dark=border<195
   # Hovering enlarges the card by about 5%.
   patches=np.array([cv.resize(frame[j-r:j+r,i-r:i+r],(32,32),interpolation=cv.INTER_AREA)[keep]
                     for r in (70,74) for j in range(y-8,y+9,2) for i in range(x-6,x+7,2)],'f')
   visible=(np.where(keep)[0]*4.375+y-70>180)&(np.where(keep)[0]*4.375+y-70<len(frame)-134)
   def unit(a):
    a=a[:,visible].copy()
    a-=a.mean(1,keepdims=True)
    v=a.reshape(len(a),-1)
    norm=np.maximum(np.linalg.norm(v,axis=1),1)
    return v/norm[:,None],norm
   t,tn=unit(rgb-opacity*(np.array([210,220,210],'f') if dark else bg))
   p,pn=unit(patches)
   scores=p@t.T
   i,k=np.unravel_index(scores.argmax(),scores.shape)
   best=scores[i,k];gap=best-np.partition(scores.max(0),-2)[-2]
   strength=pn[i]/tn[k]
   name=str(names[k])
   if gap<.045 or best<.78 or border<135:continue
   if (dark and best>.9 and .33<strength<.54) or (not dark and .72<strength<1.2):
    result[name]='已掌握'
   elif not dark and best>.82 and .18<strength<.46:
    result[name]='待探索'
 return result


def ingredient_icons(frame):
 from slots import match_cells
 # Detect visible rows independently: scrolling changes the first row offset.
 roi=cv.cvtColor(frame[345:-95,190:765],cv.COLOR_BGR2GRAY)
 circles=cv.HoughCircles(roi,cv.HOUGH_GRADIENT,1.3,110,param1=65,param2=30,minRadius=54,maxRadius=61)
 if circles is None:return []
 cells=[]
 for cx,cy,_ in circles[0]:
  x,y=round(float(cx))+190,round(float(cy))+345
  if min(abs(x-c) for c in (272,408,544,680))>7 or not 407<=y<=len(frame)-155:continue
  x=min((272,408,544,680),key=lambda c:abs(x-c))
  cells.append(dict(x=x,y=y,tile=frame[y-64:y+64,x-64:x+64]))
 return [(q['x'],q['y'],q['name']) for q in match_cells(cells)
         if q['score']>=.84 and q['gap']>=.035]
