"""Read the game's visible recency list; never infer a gift from hovering."""
import cv2 as cv
import numpy as np
from slots import match_cells

def read_gifts(reader,image,likes):
    panel=image[250:1390,110:850]
    boxes=[(a.text.strip(),*map(int,a.box)) for a in reader.boxes(panel)]
    heads={t:y for t,x,y,w,h in boxes if x<120 and t in ('喜爱','好感','反感','近期赠送')}
    if '近期赠送' not in heads:return {}
    info={'recent':[],'uncertain':True,'observed':[],'tags':[]}
    cy=250+heads['近期赠送']+123
    if cy+72<=image.shape[0]:
        strip=image[cy-72:cy+72,125:900]
        circles=cv.HoughCircles(cv.cvtColor(strip,cv.COLOR_BGR2GRAY),cv.HOUGH_GRADIENT,1,100,param1=60,param2=21,minRadius=52,maxRadius=61)
        if circles is not None:
            crops=[]
            for x,y,r in sorted(circles[0],key=lambda c:c[0]):
                if abs(y-72)>12:continue
                X,Y=round(x)+125,round(y)+cy-72
                crops.append(dict(tile=cv.resize(image[Y-58:Y+58,X-58:X+58],(128,128))))
            if crops:
                matches=match_cells(crops)
                info['recent']=[q['name'] for q in matches if q['score']>=.80 and q['gap']>=.035]
                info['uncertain']=len(info['recent'])!=len(matches)
    if '喜爱' in heads:
        y=heads['喜爱']+362
        icons=[dict(tile=cv.resize(image[y-50:y+50,x-50:x+50],(128,128))) for x in (207,324,440,558)]
        info['observed']=[q['name'] for q in match_cells(icons) if q['name'] in likes and q['score']>.79 and q['gap']>.03]
    if '好感' in heads and '反感' in heads:
        for t,x,y,w,h in boxes:
            if heads['好感']+45<y<heads['反感'] and t.isalpha() and 2<=len(t)<=8:
                region=panel[y:y+h,x:x+w]
                if region.size and cv.inRange(region,(40,165,201),(180,255,255)).mean()>64:info['tags'].append(t)
    return info

def advise(d,prefs,stock):
    saved=d.get('saved',[])
    recent=list(dict.fromkeys(saved+d.get('recent',[])))
    lines=[]
    if recent:lines.append(('近期已送 · 北京 06:00 刷新：' if saved else '近期已送，先跳过：')+'、'.join(recent))
    if 'recent' not in d:lines.append('近期赠送未核对 · 可展开喜好清单')
    elif d.get('uncertain') or not d.get('recent'):lines.append('近期清单未读全 · 请核对是否重复')
    disliked=set(prefs.get('反感',[]))
    def eligible(n):
        qty,tags=stock.get(n,[None,[]])
        return qty!=0 and n not in disliked and not disliked.intersection(tags)
    likes=[n for n in prefs.get('喜爱',[]) if eligible(n)]
    candidates=[n for n in likes if n not in recent]
    owned=[n for n in candidates if n in stock and stock[n][0]>0]
    other=[n for n in candidates if n not in owned]
    if owned:lines.append('优先 · 背包有记录：'+'、'.join(owned))
    if other:lines.append('喜爱 · 库存待核：'+'、'.join(other))
    if not candidates:
        fallback=[n for n in likes if n in recent]
        lines.append('暂无其他已知候选，建议换一种礼物')
        if fallback:lines.append('仅作备选 · 近期已送：'+'、'.join(fallback))
    if prefs.get('好感'):lines.append('好感标签：'+'、'.join(prefs['好感']))
    if prefs.get('反感'):lines.append('反感：'+'、'.join(prefs['反感']))
    return lines
