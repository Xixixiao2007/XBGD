"""Read-only planting advice. Counts represent estimated pairs, never expected drops."""
from collections import Counter
import cv2 as cv
from dataclasses import dataclass

MODES=('配对最多','高阶优先','同色扩繁')
GRADE={'S':3,'A':2,'B':1}

def plant_tab(frame,row):
    """Require the active yellow underline, not merely the word 植物."""
    if not row or (row not in (1033,1119) and not 370<=row<=820):return False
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


@dataclass(frozen=True)
class Plan:
    a:str
    b:str
    target:str
    grade:int=0

    def count(self,stock):
        return stock[self.a]//2 if self.a==self.b else min(stock[self.a],stock[self.b])

    @property
    def parents(self):
        return {self.a,self.b}

    def needs(self,count):
        if self.a==self.b:return f'{self.a} × {2*count}'
        return f'{self.a} × {count}  +  {self.b} × {count}'

def ranked(stock,recipes,mode):
    plans=[]
    for r in recipes:
        a,b=r['parent1'],r['parent2']
        if (mode==2 and a!=b) or not (stock[a] or stock[b]):continue
        plans.append(Plan(a,b,r['result'],GRADE.get(r['grade'],0)))
    if mode==2:
        for name,n in stock.items():
            if n>=2 and not any(p.a==name for p in plans):
                plans.append(Plan(name,name,'扩繁 · '+name))
    def key(p):
        k=p.count(stock)
        return (bool(k),p.grade,k) if mode==1 else (k,p.grade)
    return sorted(plans,key=key,reverse=True)

class GardenSession:
    """Latest confirmed stack per form, never a sum of repeated screenshots."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.items={}
        self.owner=''
        self.misses=0
        self.visible=set()
        self.stock=Counter()
        self.focus=None
        self.uncertain=False
        self.pin=None
        self.follow=None
        self.last_parent=None
        self.mode=None
        self.options=[]
        self.target=''
        self.active=None
        self.last_frame=None

    def observe(self,d,uid=''):
        if d is self.last_frame and (not uid or uid==self.owner):return
        if not d or d.get('scene')!='建造':
            if d and d.get('scene')=='未匹配界面':
                self.misses+=1
                self.last_frame=d
                if self.misses<3:return
            self.reset()
            return
        if uid and self.owner and self.owner!=uid:self.reset()
        if uid:self.owner=uid
        self.last_frame=d
        self.misses=0
        self.focus=None
        self.uncertain=False
        stacks=Counter()
        self.visible=set()
        for q in d.get('cells',[]):
            if usable(q) and not d.get('ratio'):
                name=q['flower']
                key=(name,q['name'])
                stacks[key]+=q['qty']
                self.visible.add(key)
                if q.get('selected'):self.focus=name
            elif q.get('selected') and q.get('flower'):
                self.uncertain=True
        # A drop while both stacks are still visible is evidence of use.
        # When one stack scrolls out, never turn that absence into zero.
        if self.active and self.active.count(self.stock) and not self.pin and not self.follow and any(
                key[0] in self.active.parents and qty<self.items.get(key,0)
                for key,qty in stacks.items()):
            self.follow=self.active
        self.items.update(stacks)
        self.stock=Counter()
        for (flower,form),qty in self.items.items():self.stock[flower]+=qty

    def cached(self,p):
        return [n for n in dict.fromkeys((p.a,p.b)) if any(
            key[0]==n and key not in self.visible for key in self.items)]

    def choose(self,plan):
        self.pin=plan
        self.follow=None
        self.active=None
        self.last_parent=None

    def advice(self,recipes,mode,details):
        if self.mode!=mode:
            self.active=None
            self.choose(None)
            self.mode=mode
        self.active=None
        self.target=''
        stock=self.stock
        plans=ranked(stock,recipes,mode)
        self.options=[p for p in plans if p.count(stock)]
        if not stock:
            if self.uncertain:return ['先核对选中格的花种和数量','只按可靠的花株和花苞配对'],set()
            return ['切到花卉，停稳后查看配对','翻页会记住本次建造看到的花株和花苞'],set()
        if self.uncertain and not (self.pin or self.follow):
            return ['先核对选中格的花种和数量','不确定的格子不加入缓存'],set()
        # Follow a selected parent until the player explicitly picks a different
        # flower. Do not drop the target when the last stack disappears.
        if self.focus and self.follow and self.focus not in self.follow.parents:
            self.follow=None
            self.last_parent=None
        candidates=[p for p in plans if not self.focus or self.focus in p.parents]
        plan=self.pin or self.follow or next(iter(candidates),None)
        if not plan:
            n=self.focus or stock.most_common(1)[0][0]
            if stock[n]<2:return [f'{n} 仅见 1 株，先保留','另找一株同色花尝试扩繁'],set()
            plan=Plan(n,n,'扩繁 · '+n)
        count=plan.count(stock)
        if not self.pin and self.focus and count:self.follow=plan
        if self.focus in plan.parents:self.last_parent=self.focus
        self.active=plan
        self.target=plan.target
        cached=self.cached(plan)
        if count:
            suffix=('缓存约 ' if cached else '可配 ')+str(count)+' 组'
            tips=[f'目标 {plan.target}   /   {suffix}',plan.needs(count)+'   ·   每两株相邻']
        else:
            missing=plan.a if plan.a==plan.b or not stock[plan.a] else plan.b
            if plan.a==plan.b and (self.follow or self.pin):
                tips=[f'目标 {plan.target}   /   核对已种数量',f'若已种下一株，请在旁边补种{missing} × 1']
            else:
                tips=[f'目标 {plan.target}   /   本次还差 {missing} × 1',plan.needs(1)]
        if self.focus:
            tips.append('选中：'+self.focus+('（不在锁定方案内）' if self.focus not in plan.parents else ''))
        if cached:
            tips.append('缓存：'+'、'.join(cached)+'（余量待核对）')
            if plan.a!=plan.b and len(cached)==1:
                other=plan.b if cached[0]==plan.a else plan.a
                tips.append(f'若已种好{cached[0]}，请在旁边补种{other}')
            elif plan.a!=plan.b and self.last_parent in plan.parents:
                other=plan.b if self.last_parent==plan.a else plan.a
                tips.append(f'若已种好{self.last_parent}，翻到{other}并相邻补种')
            elif plan.a==plan.b and count:tips.append(f'若已种下一株，请在旁边补种{plan.a}')
        elif count and plan.a!=plan.b and self.last_parent in plan.parents:
            other=plan.b if self.last_parent==plan.a else plan.a
            tips.append(f'种下{self.last_parent}后，在旁边补种{other}')
        if self.uncertain:tips.append('选中格待核对，暂时保留原方案')
        if details:
            tips.append('旁边留空、每天浇水。备选不可叠加。')
            for p in [p for p in self.options if p!=plan][:2]:
                tips.append(f'备选：{p.a} + {p.b} → {p.target}（{p.count(stock)} 组'+(' · 缓存' if self.cached(p) else '')+'）')
        return tips,plan.parents if count or self.pin or self.follow else set()

def recommend(cells,recipes,mode,details=False):
    session=GardenSession()
    session.observe(dict(scene='建造',cells=cells))
    return session.advice(recipes,mode,details)
