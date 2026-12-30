from pathlib import Path
import re,json,sqlite3,os
from collections import Counter
from datetime import datetime, timezone, timedelta
BEIJING=timezone(timedelta(hours=8))
def gift_day(now=None):
 return ((now or datetime.now(BEIJING)).astimezone(BEIJING)-timedelta(hours=6)).date().isoformat()
import cv2 as cv
import numpy as np
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
def load(f):return json.loads(Path(f).read_text(encoding="utf8"))
food=load("recipes.json")
friends=load("friends.json")
flowers=load("../source/flowers.json")["recipes"]
samples={"星订单":"05/samples/018","待探索":"05/samples/032","缺料":"06/source","可烹饪":"04/samples/017","赠礼":"03/samples/016","对话":"02/frames/119","背包":"03/samples/055","建造":"02/frames/060","配送":"05/samples/118","背包 · 消耗品":"03/samples/050","背包 · 家具":"03/samples/088","建造 · 食材":"02/frames/086","建造 · 花苞":"02/frames/075","建造 · 向日葵":"02/frames/079","背包 · 花苞":"03/samples/064","建造 · 移开光标":"07/s04","建造 · 植物分类":"07/clip3","建造 · 分类滚动":"07/frames/039","伊佐奇 · 赠礼":"09/samples/010","伊佐奇 · 反馈":"09/samples/030"}
samples['探索选材']='05/samples/041'
def read_sample(key):
 return cv.imread('local/'+samples[key]+'.png')
class Records:
 def __init__(self,path="local/assistant.db"):
  self.db=sqlite3.connect(path)
  self.db.execute("create table if not exists notes(uid text,kind text,name text,value text,stamp text, primary key(uid,kind,name))")
 def reset_gifts(self,day):
  with self.db:self.db.execute("delete from notes where kind glob 'gift:*' and kind<>?",('gift:'+day,))
 def add_gifts(self,u,day,friend,items):
  if not re.fullmatch('[0-9]{9}',u) or friend not in friends or not items:return
  kind='gift:'+day
  old=self.get(u,kind).get(friend,[])
  merged=list(dict.fromkeys(old+list(items)))
  if merged!=old:self.put(u,kind,friend,merged)
 def get(self,u,k):
  return {n:json.loads(v) for n,v in self.db.execute("select name,value from notes where uid=? and kind=? order by stamp desc",(u,k))}
 def put(self,u,k,n,v):
  if not (re.fullmatch(r'[0-9]{9}',u) or u=='demo'):raise ValueError("没有有效档案")
  with self.db:self.db.execute("insert or replace into notes values(?,?,?,?,datetime('now','localtime'))",(u,k,n,json.dumps(v)))
def check(name,stock,*,ingredients_only=False):
 if name not in food:return "未收录"
 if not ingredients_only and stock.get(name,[0])[0]>0:return "有成品"
 need=[]
 for line in food[name][1]:
  opts=[x.rsplit('×',1) for x in line.split('/')]
  if any(len(x)!=2 or not x[1].isdigit() or x[1]!=opts[0][1] for x in opts):return "请核对用量"
  need.extend([{x[0] for x in opts}]*int(opts[0][1]))
 have=Counter({k:v[0] for k,v in stock.items()})
 pool=[[k for k,v in stock.items() if opt.intersection([k]+v[1])] for opt in need]
 pool.sort(key=len)
 def fill(i):
  if i==len(pool):return True
  for k in pool[i]:
   if have[k]>0:
    have[k]-=1
    if fill(i+1):return True
    have[k]+=1
  return False
 if fill(0):return '材料够一份'
 if any(len(opt)==1 and next(iter(opt)) in stock and stock[next(iter(opt))][0]==0 for opt in need):return '有材料记为零'
 return '材料不足或记录不全' if stock else '库存未知'
def order_qty(reader,frame,x,y):
 # Read only the counter beside the small bag, not price, fee or time.
 roi=frame[y+26:y+66,x+257:x+343]
 if roi.shape[:2]!=(40,86):return None
 ink=cv.inRange(roi,(65,85,105),(160,169,182))
 digits=[cv.boundingRect(c) for c in cv.findContours(ink,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]
         if cv.contourArea(c)>25]
 digits=sorted((a,b,w,h) for a,b,w,h in digits if 7<=a and 6<=w<=23 and 16<=h<=26)
 if not digits or not 9<=digits[0][0]<=21:return None
 if len(digits)==1 and digits[0][2]<=10:roi=roi[:,7:43]
 hits=reader.boxes(cv.resize(roi,None,fx=3,fy=3))
 if len(hits)!=1:return None
 text=hits[0].text.strip()
 # Small zeros are often scored below 0.9. Only relax for a hollow
 # digit with a wide outline, or a narrow 1 at the expected position.
 a,b,w,h=digits[0]
 if hits[0].score<.90:
  if len(digits)!=1 or hits[0].score<.72:return None
  if text=='0' and w>=13 and not ink[b+h//2,a+w//2]:return 0
  if text=='1' and w<=10:return 1
  return None
 if re.fullmatch('[0-9]{1,3}',text) and len(digits)==len(text):return int(text)
 return None

class Gate:
 def __init__(self):self.last='';self.count=0
 def step(self,u):
  self.count=self.count+1 if u and u==self.last else 1
  self.last=u
  return u if self.count>=3 else ''
class Reader:
 def __init__(self):
  from maa.toolkit import Toolkit
  from maa.tasker import Tasker
  from maa.resource import Resource
  from maa.controller import CustomController
  from maa.pipeline import JOCR
  class Offline(CustomController):
   def connect(self):return True
   def connected(self):return True
   def request_uuid(self):return 'pixels-only'
   def get_features(self):return 0
   def screencap(self):return np.zeros((720,1280,3),np.uint8)
  self.param=JOCR
  Toolkit.init_option('logs')
  self.r,self.c,self.t=Resource(),Offline(),Tasker()
  self.r.post_bundle('local/runtime').wait()
  self.c.post_connection().wait()
  if not self.t.bind(self.r,self.c) or not self.t.inited:raise RuntimeError('MAA 资源未就绪')
 def boxes(self,im):
  d=self.t.post_recognition('OCR',self.param(model='cn'),im.copy()).wait().get()
  return d.nodes[0].recognition.all_results
 def ocr(self,im):
  return ' '.join(a.text.strip() for a in self.boxes(im) if a.text.strip())
 def scan(self,img):
  h,w=img.shape[:2]
  if w/h<1.3 or w/h>4 or h<450:raise ValueError('无法校准画面，请检查窗口尺寸')
  # 16:10 keeps the same horizontal UI pitch and adds space vertically.
  # Use overlapping views, never stretch the icons or crop the original frame.
  tall=abs(w*1600/h-2560)<=20
  frame=cv.resize(img,(2560,round(h*2560/w)) if tall else (round(w*1440/h),1440))
  extra=frame.shape[0]-1440
  bottom=frame[extra:]
  a=frame[extra//2:extra//2+1440]
  off=a.shape[1]-2560
  def cut(x,y,X,Y,side=0,view=a):
   dx=round(off*side)
   return view[y:Y,max(0,x+dx):X+dx]
  def txt(*args):return self.ocr(cut(*args))
  uid=re.search(r'UID[:：.]?([0-9]{9})(?!\d)',self.ocr(cv.resize(cut(2260,1406,2550,1440,1,bottom),None,fx=2,fy=2)).replace(' ',''))
  o=dict(uid=uid[1] if uid else '',scene='未匹配界面',lines=[],dishes=[],friend='',ratio=abs(off)>20,extra_y=extra)
  from build_layout import layout
  row=layout(bottom)
  if row:
   o['tab_y']=row
   return self.grid(bottom,o,True,'')
  top=txt(0,0,745,165,0,frame)
  if '星订单' in top or '剩余可接' in top or ('订单' in top and '配送能力' in txt(1850,0,2450,165,1,frame)):
   o.update(scene='星订单',lines=[top])
   mid=txt(915,370,1610,487,.5)
   if '取消配送' in mid or '穿越星海' in mid:
    o['lines'].append(mid);return o
   cards=[]
   o.update(orders=[],width=frame.shape[1])
   for i in range(4):
    x=round((54+110*i)*2560/560)
    for result in self.boxes(cut(x,165,x+472,1324,.5)):
     name=result.text.strip()
     if name in food:
      left,y,w,h=result.box
      if 185<=left<=266:
       cards.append((165+y+h//2,i,name,x+round(off*.5)))
   # Coalesce baselines, not dish names: identical dishes can be separate orders.
   while cards:
    y=min(c[0] for c in cards)
    row=sorted((c for c in cards if c[0]<y+85),key=lambda c:c[1])
    for cy,col,name,x in row:
     if sum(1 for c in row if c[1]==col)!=1:continue
     o['dishes'].append(name)
     # OCR uses the centred 1440-high band. Map back to the full window.
     if not o['ratio']:
      o['orders'].append(dict(name=name,x=x-9,y=cy+extra//2,qty=order_qty(self,a,x,cy)))
    cards=[c for c in cards if c[0]>=y+85]
   if not o["dishes"]:o['lines'].append("未可靠读出菜名，试试停留在完整卡片上")
   return o
  if '赠礼' in top:
   from gift_view import read_gifts
   friend=next((n for n in friends if n in top),'')
   o.update(scene='赠礼',friend=friend,lines=[friend+' · BWIKI 喜好' if friend else '赠礼'])
   if friend and not o['ratio']:
    o.update(read_gifts(self,a,friends[friend]['喜爱']))
   return o
  category=next((x for x in ('简单','招牌','宴客','秘方') if x in top),'')
  if category or '探索菜肴' in top or '烹饪' in top or '烹饪能力' in txt(1900,0,2370,164,1,frame):
   from cooking_grid import cooking_cards
   cards=cooking_cards(frame,food,category) if category and not o['ratio'] else {}
   nm=txt(895,333,1355,442,0,frame)
   if extra and not any(n in nm for n in food):nm=txt(895,333,1355,442)
   choosing='探索菜肴' in top
   if choosing:nm=top
   name=next((n for n in sorted(food,key=len,reverse=True) if n in nm),'')
   state=txt(1980,1250,2558,1393,1,bottom)
   exploring='探索' in top or '探索' in state or '待探索' in txt(1380,1210,1840,1400,.5,bottom)
   status='探索选材' if exploring else '缺料' if '食材不足' in state else '已掌握' if '开始烹饪' in state else '待核对'
   selected={'缺料':'已掌握','已掌握':'已掌握','探索选材':'待探索'}.get(status)
   exact=name and name in nm.replace('探索菜肴','').split()
   if selected and exact:cards[name]=selected
   if exploring:
    o['target']=name if exact else ''
    if choosing:
     if exact and not o['ratio']:
      from cooking_grid import ingredient_icons
      o.update(icons=ingredient_icons(frame),width=frame.shape[1])
     tool=txt(1440,1290,1860,1410,.5,bottom)
     o['utensil']=next((t for t in ('煮锅','烤箱','榨汁机') if t in tool),'')
   learned=list(cards.values()).count('已掌握')
   summary=f'本屏已掌握 {learned} · 待掌握 {len(cards)-learned}' if cards else '未识别到菜品，请停稳列表'
   o.update(scene='烹饪',lines=[top,summary],dishes=[name] if name else [],state=status,recipes=cards)
   return o
  tag=txt(665,940,980,1070,.5)
  n=next((x for x in friends if x in tag),'')
  if n:o.update(scene='友邻对话',friend=n);return o
  bag=txt(1780,0,2120,100,1,frame)
  if any(x in bag for x in ['消耗品','种植及材料','生物','服装','家具','其他']):
   return self.grid(a,o,False,bag)
  bar=txt(0,975,2050,1160,0,bottom)
  if sum(word in bar for word in ('全部','基础家具','日用装饰','硬装','绿植','星蓝图','植物','户外','设施'))>=3:
   o['tab_y']=1033 if any(t in txt(0,982,1000,1080,0,bottom) for t in ('基础家具','功能','硬装','日用装饰')) else 1119
   return self.grid(bottom,o,True,'')
  return o
 def grid(self,a,o,bar,category):
  from slots import scan_slots
  if bar and not o['ratio']:
   from plant_plan import plant_tab
   o['plant_tab']=plant_tab(a,o.get('tab_y'))
  if bar:o['expanded']=o.get('tab_y',1033)<900
  cells=scan_slots(a,bar,category,o.get('tab_y'))
  o.update(scene='建造' if bar else '背包',cells=cells,width=a.shape[1],
           lines=[f"{category}   识别 {sum(q['ok'] for q in cells)} / {len(cells)} 格   ·   ？请核对"])
  for q in cells:
   if q['selected']:o['icon']=q['tile']
  return o

