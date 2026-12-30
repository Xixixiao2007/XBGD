"""Read-only overlay. All placement uses Qt logical coordinates."""
import ctypes
from html import escape
from ba_theme import NAVY,CYAN,SKY,WHITE,poly
COLORS=('#80e4ca','#ffabb6','#ffda79','#aecaff','#b5ec85','#ffc497')

def plant_line(line,target):
 # Highlight the result only, never the selected parent or a missing ingredient.
 prefix,found,tail=line.partition(target) if target else (line,'','')
 if not found:return escape(line)
 return (escape(prefix)+'<span style="background-color:#ffe358;color:#16385c;font-size:27px;font-weight:900">'
         +'&nbsp;'+escape(found)+'&nbsp;</span> '+escape(tail))

def chips(recipe):
 return ' + '.join(f'<span style="background-color:{COLORS[i%len(COLORS)]};color:#2D4664;font-weight:bold">&nbsp;{escape(line.replace("/"," 或 "))}&nbsp;</span>' for i,line in enumerate(recipe))

from ctypes import wintypes
from collections import Counter
from PySide6.QtCore import Qt,QRect
from PySide6.QtGui import QPainter,QColor,QPen,QFont,QRegion
from PySide6.QtWidgets import QFrame,QVBoxLayout,QLabel,QLayout

def window_rect(hwnd,screen):
 rc=wintypes.RECT()
 if not ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd),ctypes.byref(rc)):return QRect()
 ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd),9,ctypes.byref(rc),ctypes.sizeof(rc))
 g=screen.geometry();s=screen.devicePixelRatio()
 return QRect(g.x()+round((rc.left-g.x())/s),g.y()+round((rc.top-g.y())/s),
              round((rc.right-rc.left)/s),round((rc.bottom-rc.top)/s))

# Bright outer edge and a deep, matching label background. Every colour
# has a written meaning, including when recipe or inventory data is absent.
ORDER_COLORS={
 'ready':('#27df98','#006449'),
 'cook':('#43bbff','#005693'),
 'learn':('#ffbf38','#844900'),
 'short':('#ff716f','#a5293c'),
 'check':('#abbad1','#475773')
}

def order_status(card,states,bag,check):
 name=card['name'];qty=card['qty']
 state=states.get(name,'未知')
 if qty is not None and qty>0:return 'ready',f'有成品 ×{qty}'
 if qty is None and bag.get(name,[0])[0]>0:return 'check','核对成品'
 if state in ('待探索','待掌握','未解锁'):return 'learn',('未解锁' if state=='未解锁' else '待掌握')
 materials=check(name,bag,ingredients_only=True)
 if materials=='有材料记为零':return 'short','缺料 · 记录为零'
 if state!='已掌握':return 'check','核对掌握'
 if materials=='材料够一份':return 'cook','可做一份'
 return 'check','核对库存'

def paint_orders(p,marks,width,height,base,extra):
 # The dish title is the anchor even during a vertical scroll.
 sx=width/base;sy=height/(1440+extra)
 top=round(174*sy);bottom=height-round(112*sy)
 p.save()
 p.setClipRect(0,top,width,max(0,bottom-top))
 for card in marks:
  x=round(card['x']*sx);y=round(card['y']*sy)
  w=round(469*sx)
  edge,bg=ORDER_COLORS[card['kind']]
  r=QRect(x,y-round(139*sy),w,round(602*sy))
  radius=round(46*sx)
  # Leave a gap in the top edge where the character portrait protrudes.
  p.save()
  p.setClipRegion(QRegion(r.adjusted(-9,-9,9,9)).subtracted(
   QRegion(x+round(169*sx),r.top()-10,round(132*sx),round(42*sy)+10)),Qt.IntersectClip)
  p.setBrush(Qt.NoBrush)
  for color,stroke in ((bg,10),(edge,6)):
   p.setPen(QPen(QColor(color),max(2,stroke*sx)))
   p.drawRoundedRect(r,radius,radius)
  p.restore()
  def badge(label,left,span,offset,fill,fg,px):
   rect=QRect(x+round(left*sx),y+round(offset*sy),round(span*sx),round(45*sy))
   if rect.top()<top or rect.bottom()>bottom:return
   p.setPen(Qt.NoPen);p.setBrush(QColor(fill))
   p.drawRoundedRect(rect,max(3,round(10*sx)),max(3,round(10*sx)))
   font=QFont('Microsoft YaHei UI');font.setBold(True)
   font.setPixelSize(max(10,round(px*sx)));p.setFont(font)
   size=p.fontMetrics().horizontalAdvance(label)
   if size>rect.width()-10:
    font.setPixelSize(max(9,int(font.pixelSize()*(rect.width()-10)/size)));p.setFont(font)
   p.setPen(QColor(fg))
   p.drawText(rect,Qt.AlignCenter,p.fontMetrics().elidedText(label,Qt.ElideRight,rect.width()-6))
  badge(card['label'],192,258,68,bg,WHITE,31)
  if card.get('recipe'):badge(card['recipe'],10,449,235,NAVY,WHITE,24)
 p.restore()

def candidates(lines,stock):
 out=[]
 for line in lines:
  opts={part.rsplit('×',1)[0] for part in line.split('/')}
  matches=sorted(((qty,n) for n,(qty,tags) in stock.items() if qty and opts.intersection([n]+tags)),reverse=True)
  choices='、'.join(f'{n}×{qty}' for qty,n in matches[:3])
  out.append(line.replace('/',' 或 ')+'  ›  '+(choices or '无可用记录'))
 return out

def content(d,guide,lines,bag,states,details,food,check,totals):
 scene=d['scene']
 if scene=='烹饪':
  target=d.get('target') or next(iter(d['dishes']),None)
  out=list(guide)
  if not out and target in food:
   status='画面缺料' if d.get('state')=='缺料' else check(target,bag,ingredients_only=True)
   out=[f'{target}  ·  {food[target][0].split(" · ")[1]}  /  {status}',
        ' + '.join(food[target][1]).replace('/',' 或 ')]
  if not out or (details and 'utensil' not in d):out.extend(lines)
  if details:
   if target in food:out+=['库存候选（同一份不可重复用）',*candidates(food[target][1],bag)]
   if 'utensil' in d:return out
   for state,label in [('待探索','待掌握'),('已掌握','已掌握')]:
    names=[n for n,s in d.get('recipes',{}).items() if s==state]
    if names:out.append(label+'：'+'、'.join(names))
  return out
 if scene=='背包':
  sums=totals(d.get('cells',[]))
  items=[]
  for n,v in sums.items():
   old=bag.get(n,[0])[0]
   items.append((old<=v,f'{n} ×{v}'+(f'（记录 {old}）' if old>v else '')))
  strings=[s for _,s in sorted(items,key=lambda pair:pair[0])]
  shown=strings if details else strings[:6]
  out=lines[:1]+['    '.join(shown[i:i+2]) for i in range(0,len(shown),2)]
  if not strings:out.append('暂无可确认合计')
  if len(shown)<len(strings):out.append(f'另有 {len(strings)-len(shown)} 项 · 切换详细查看')
  return out
 if scene=='星订单' and d['dishes']:
  out=[]
  for n,count in Counter(d['dishes']).items():
   state=states.get(n,'未知').replace('待探索','待掌握')
   out.append(n+(f' ×{count}' if count>1 else '')+f'  ·  {state} / {check(n,bag)}')
   if details:out.append(' + '.join(food[n][1]).replace('/',' 或 '))
  return out
 return lines or [scene]

class GameHud(QFrame):
 def __init__(self):
  super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
  self.setAttribute(Qt.WA_ShowWithoutActivating)
  self.setAttribute(Qt.WA_TranslucentBackground)
  self.setObjectName('gameHud')
  self.setStyleSheet('QFrame#gameHud{background:transparent;} QLabel{background:transparent;color:#2D4664;font:17px "Microsoft YaHei UI";}')
  layout=QVBoxLayout(self);layout.setContentsMargins(21,7,19,12);layout.setSpacing(6)
  layout.setSizeConstraint(QLayout.SetNoConstraint)
  self.title,self.body,self.footer=QLabel(),QLabel(),QLabel()
  for label in (self.title,self.body,self.footer):
   label.setTextFormat(Qt.PlainText);label.setWordWrap(True);layout.addWidget(label)
  self.title.setStyleSheet('color:white;font-size:16px;font-weight:bold')
  self.footer.setStyleSheet('color:#466397;font-size:14px')
 def text(self):return getattr(self,'plain','')
 def paintEvent(self,event):
  p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
  w,h=self.width(),self.height()
  p.setPen(Qt.NoPen)
  p.setBrush(QColor(27,61,95,98))
  p.drawRoundedRect(2,4,w-2,h-4,8,8)
  p.setBrush(QColor(255,255,255,247))
  p.drawRoundedRect(1,0,w-4,h-4,7,7)
  poly(p,'#C5EBFB',(1,h-13),(1,h-53),(34,h-4),(10,h-4))
  poly(p,CYAN,(1,6),(15,6),(6,h-5),(1,h-10))
  poly(p,'#d6eefe',(w-105,0),(w-65,0),(w-96,53))
  poly(p,SKY,(w-64,2),(w-5,2),(w-5,42))
  poly(p,'#b7edff',(w-50,0),(w-12,0),(w-21,19))
  edge=min(w-20,self.title.fontMetrics().horizontalAdvance(self.title.text())+46)
  th=self.title.geometry().bottom()+4
  poly(p,NAVY,(1,0),(edge,0),(edge-16,th),(1,th))
  poly(p,CYAN,(edge+3,0),(edge+12,0),(edge-4,th),(edge-13,th))
  p.fillRect(20,th-1,55,3,QColor('#FFEE00'))
  p.end()
 def update_card(self,title,lines,footer,recipe=None,target=""):
  self.plain='\n'.join(lines)
  # Escape recognition results and user aliases before adding emphasis.
  styled=[]
  for i,line in enumerate(lines):
   text=escape(line.strip()).replace('\n','<br>')
   if i==0 and target:text=plant_line(line,target)
   elif i==0:
    text=f'<span style="font-size:20px;font-weight:bold;color:#203e62">{text}</span>'
   elif i==1 and recipe:text=chips(recipe)
   styled.append(text)
  self.body.setTextFormat(Qt.RichText)
  self.title.setText(title);self.body.setText('<br>'.join(styled));self.footer.setText(footer)
  self.footer.setVisible(bool(footer))
  self.layout().invalidate()
 def place(self,g,scene):
  center=scene in ('烹饪','赠礼','建造')
  width=min(560 if center else 460,max(220,round(g.width()*(.39 if center else .36))),g.width()-24)
  # The build buttons end at ~30% and regional load starts at ~71%.
  if scene=='建造':width=min(width,round(g.width()*.38))
  self.ensurePolished()
  labels=[label for label in (self.title,self.body,self.footer) if not label.isHidden()]
  height=19+6*(len(labels)-1)+sum(label.heightForWidth(width-40) for label in labels)
  top=g.top()+max(12,round(g.height()*.035))
  x=g.center().x()-width//2 if center else g.left()+16
  if scene=='建造':
   x=g.left()+round(g.width()*.505)-width//2
   top=g.top()+max(6,round(g.height()*.014))
  if scene=='烹饪':
   x=g.left()+round(g.width()*.51)-width//2
   top=g.top()+max(12,round(g.height()*.95)-height)
  self.setGeometry(x,top,width,min(height,g.bottom()-top-12))
  self.show()
