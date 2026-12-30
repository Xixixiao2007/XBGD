"""Read-only planting advice. Counts represent visible pairs, never expected drops."""
from collections import Counter
import cv2 as cv

MODES=('配对最多','高阶优先','同色扩繁')
GRADE={'S':3,'A':2,'B':1}

def plant_tab(frame,row):
    """Require the active yellow underline, not merely the word 植物."""
    if row not in (1033,1119):return False
    roi=frame[row+24:row+50,1510:1680]
    yellow=cv.inRange(roi,(30,178,235),(135,245,255))
    for c in cv.findContours(yellow,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,h=cv.boundingRect(c)
        if (abs(x+w/2-85)<=9 and abs(y+h/2-13)<=4 and
            68<=w<=94 and 6<=h<=15 and cv.contourArea(c)>.62*w*h):
            return True
    return False

def usable(q):
    return (q.get('ok') and q.get('flower') and q['name'].endswith(('株','花苞'))
            and q.get('qty') is not None and q['qty']>0
            and q.get('display')==q.get('label'))

def recommend(cells,recipes,mode,details=False):
    """Rank mutually exclusive plans. Never merge across frames or assume unseen stock."""
    stock=Counter()
    focus=None
    for q in cells:
        if usable(q):
            stock[q['flower']]+=q['qty']
            if q.get('selected'):focus=q['flower']
        elif q.get('selected') and q.get('flower'):
            return ['先核对选中格的花种和数量','只按能确认的花株和花苞配对'],set()
    if not stock:
        return ['切到花卉，停稳后查看配对','需要读到花株或花苞及数量'],set()

    # Limit to the selected parent if the player has picked one.
    pairs=[]
    missing=[]
    for r in recipes:
        a,b=r['parent1'],r['parent2']
        if focus and focus not in (a,b):continue
        if not (stock[a] or stock[b]):continue
        if mode==2 and a!=b:continue
        count=stock[a]//2 if a==b else min(stock[a],stock[b])
        grade=GRADE.get(r['grade'],0)
        if count:
            rank=(grade,count) if mode==1 else (count,grade)
            pairs.append((rank,count,a,b,r['result']))
        else:
            missing.append((grade,a if a==b or not stock[a] else b,r['result']))

    if mode==2:
        # A same-colour pair with no recorded new colour is an expansion trial.
        for n,v in stock.items():
            if (not focus or focus==n) and v>=2 and not any(p[2]==n for p in pairs):
                pairs.append(((v//2,0),v//2,n,n,None))
    if pairs:
        pairs.sort(key=lambda p:p[0],reverse=True)
        _,count,a,b,target=pairs[0]
        title=('目标 '+target if target else '同色扩繁 · '+a)+f'   /   {count} 组'
        needs=f'{a} × {count*2}' if a==b else f'{a} × {count}  +  {b} × {count}'
        tips=[title,needs+'   ·   每两株相邻']
        if details:
            tips.append('旁边留空，每天浇水。组数不等于产量。')
            if len(pairs)>1:
                _,num,x,y,t=pairs[1]
                tips.append(f'或改种：{x} + {y} → {t or "扩繁"}（{num} 组）')
        return tips,{a,b}
    if missing:
        _,mate,target=max(missing,key=lambda p:p[0])
        return [f'目标 {target}   /   本屏缺 {mate} × 1','先找齐亲本，再相邻种植'],set()
    n=focus or stock.most_common(1)[0][0]
    if stock[n]<2:
        return [f'{n} 仅见 1 株，先保留','另找一株同色花尝试扩繁'],set()
    return [f'{n}   /   可试扩繁 {stock[n]//2} 组','暂未匹配新色配方，同色相邻并留空'],{n}

