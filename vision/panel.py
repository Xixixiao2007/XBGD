from assistant_core import *
from slots import totals
from game_hud import GameHud,content,window_rect,plant_line
from game_hud import COLORS,order_status,paint_orders,ORDER_COLORS
from ba_theme import Action,Brand,PanelFX,style,paper,poly,INK,CYAN,NAVY,GOLD,WHITE,SKY
from updater import Updates,redirect,VERSION,ROOT as INSTALL_ROOT,OFF
from plant_plan import recommend,MODES,usable,GardenSession
from PySide6.QtGui import QPen,QIcon,QPainter,QColor,QFont
from PySide6.QtCore import QSize,QRect
TAGS=load("local/v2/tags.json")
import sys,time,ctypes,traceback
from ctypes import wintypes
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtWidgets import *
from PySide6.QtGui import QImage,QPixmap
from PySide6.QtCore import Qt,QTimer
from windows_capture import WindowsCapture
win=ctypes.windll.user32
class MonitorInfo(ctypes.Structure):
 _fields_=[('size',wintypes.DWORD),('rc',wintypes.RECT),('work',wintypes.RECT),('flags',wintypes.DWORD)]

win.MonitorFromWindow.argtypes=(wintypes.HWND,wintypes.DWORD)
win.MonitorFromWindow.restype=wintypes.HANDLE
win.GetMonitorInfoW.argtypes=(wintypes.HANDLE,ctypes.c_void_p)

def game_screen(hwnd):
 # Qt scales screen sizes on Windows, but keeps native desktop origins.
 # QScreen.name() can be an EDID model rather than a Win32 device ID.
 monitor=win.MonitorFromWindow(hwnd,0)
 info=MonitorInfo()
 info.size=ctypes.sizeof(info)
 if not monitor or not win.GetMonitorInfoW(monitor,ctypes.byref(info)):return None
 for screen in QApplication.screens():
  g=screen.geometry()
  if (g.x(),g.y())==(info.rc.left,info.rc.top):return screen
 return None

def windows():
 out={}
 @ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
 def cb(hwnd,_):
  s=ctypes.create_unicode_buffer(512)
  win.GetWindowTextW(hwnd,s,512)
  if win.IsWindowVisible(hwnd) and ('星布谷地' in s.value or 'petit planet' in s.value.lower()):
   out[f'{s.value}  ·  {hwnd}']=hwnd
  return True
 win.EnumWindows(cb,0)
 return out
class Stream:
 def __init__(self,hwnd):
  self.hwnd=hwnd;self.last=0;self.closed=False;self.frame=None
  self.cap=WindowsCapture(cursor_capture=False,window_hwnd=hwnd,minimum_update_interval=200)
  @self.cap.event
  def on_frame_arrived(frame,control):
   now=time.monotonic()
   if now-self.last>.55 and not self.closed:
    self.frame=(now,frame.frame_buffer[:,:,:3].copy());self.last=now
  @self.cap.event
  def on_closed():self.closed=True
  self.control=self.cap.start_free_threaded()
 def stop(self):
  if not self.closed:
   self.closed=True
   self.control.stop()
def pic(im,w):
 h,x=im.shape[:2]
 return QPixmap.fromImage(QImage(im.data,x,h,im.strides[0],QImage.Format_BGR888).copy()).scaledToWidth(w,Qt.SmoothTransformation)
def line(*widgets):
 row=QHBoxLayout()
 for w in widgets:row.addWidget(w)
 return row
def btn(text,fn):
 b=Action(text)
 b.setProperty('primary',text in ('连接游戏窗口','仅保存勾选项','保存合计'))
 b.clicked.connect(lambda:fn());return b
def fmt(n):return ' + '.join(food[n][1]).replace('/',' 或 ')
def exploration(d,bag):
 if d.get('state')!='探索选材':return []
 n=d.get('target')
 if n not in food:return ['未确认探索菜名，请停稳画面或到「菜谱」搜索']
 tool=food[n][0].split(' · ')[1]
 current=d.get('utensil')
 hint=f'当前为{current}，请切换到{tool}' if current and current!=tool else f'厨具：{tool}'
 return [f'探索配方 · {n}   /   {hint}',fmt(n),'背包记录：'+check(n,bag,ingredients_only=True)]
def pref(n):return n+'\n'+'\n'.join(k+'   '+'、'.join(v) for k,v in friends[n].items())
def ingredient_marks(d,recipe,bag):
 if not recipe or d.get('ratio'):return []
 groups=[{part.rsplit('×',1)[0] for part in line.split('/')} for line in recipe]
 marks=[]
 for x,y,name in d.get('icons',[]):
  tags={name,*TAGS.get(name,[]),*bag.get(name,[0,[]])[1]}
  colors=[COLORS[i%len(COLORS)] for i,opts in enumerate(groups) if tags & opts]
  if colors:marks.append((x,y,colors))
 return marks

class Strip(QWidget):
 def __init__(self):
  super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
  self.setAttribute(Qt.WA_TranslucentBackground);self.setAttribute(Qt.WA_ShowWithoutActivating)
  self.expanded=False
  self.cells=[];self.marks=[];self.orders=[]
 def show_orders(self,g,screen,d,orders):
  self.orders=orders
  self.base=d['width'];self.extra=d.get('extra_y',0)
  if self.screen()!=screen:self.setScreen(screen)
  self.setGeometry(g)
  self.show();self.update()
 def highlight(self,g,screen,d,marks):
  self.orders=[];self.marks=marks
  self.scale=g.width()/d['width']
  self.sy=g.height()/(1440+d.get('extra_y',0))
  if self.screen()!=screen:self.setScreen(screen)
  self.setGeometry(g.x(),g.y(),round(770*self.scale),g.height())
  self.show();self.update()
 def place(self,hwnd,screen,d):
  g=window_rect(hwnd,screen)
  width=g.width();height=g.height()
  self.orders=[];self.marks=[];self.cells=d['cells'];self.base=d['width']
  self.expanded=d.get('expanded',False)
  self.extra=d.get('extra_y',0)
  top,band=(0,height) if self.expanded else self.band(height,self.cells,self.extra)
  if not band:
   self.hide();return
  if self.screen()!=screen:self.setScreen(screen)
  self.setGeometry(g.x(),g.y()+top,width,band)
  self.show();self.update()
 @staticmethod
 def band(height,cells,extra_y=0):
  # Leave a gap below the icon and keep the labels inside the client area.
  scale=height/(1440+extra_y)
  top=round((max(q["y"] for q in cells)+90+extra_y)*scale)
  bottom=round((1434+extra_y)*scale)
  return top,max(0,bottom-top) if bottom-top>=14 else 0
 def paintEvent(self,event):
  p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.setPen(Qt.NoPen)
  if self.orders:
   paint_orders(p,self.orders,self.width(),self.height(),self.base,self.extra)
   p.end();return
  if self.marks:
   p.scale(self.scale,self.sy)
   for x,y,colors in self.marks:
    r=QRect(x-61,y-61,122,122)
    p.setPen(QPen(QColor('#183d39'),10));p.setBrush(Qt.NoBrush);p.drawRoundedRect(r,24,24)
    for i,c in enumerate(colors):
     p.save();p.setClipRect(QRect(r.left()+122*i//len(colors),y-69,123//len(colors)+1,138))
     fill=QColor(c);fill.setAlpha(58)
     p.setBrush(fill);p.setPen(QPen(QColor(c),6));p.drawRoundedRect(r,24,24);p.restore()
   p.end();return
  for q in self.cells:
   w=round(169*self.width()/self.base)
   h=self.height()
   top=0
   if self.expanded:
    scale=h/(1440+self.extra)
    h=max(12,round(37*scale))
    top=round((q['y']+self.extra-86)*scale)
   label=q['display'].replace('花花苞','花·苞')
   pick=q['selected']
   parent=q.get('parent_hint')
   x=round(q['x']*self.width()/self.base-w/2)
   p.save();p.translate(x,top)
   bg=GOLD if pick else CYAN if parent else NAVY
   p.setPen(Qt.NoPen);p.setBrush(QColor(bg))
   p.drawRoundedRect(0,0,w,h,4,4)
   poly(p,'#39ffffff',(w*.7,0),(w*.92,0),(w*.8,h),(w*.58,h))
   if pick or parent:p.fillRect(3,2,w-6,2,QColor(WHITE))
   fg=INK if pick or parent else WHITE if q['ok'] else '#ffea9f'
   p.setPen(QColor(fg))
   font=QFont('Microsoft YaHei UI');font.setBold(True)
   font.setPixelSize(max(9,round(h*.70)))
   p.setFont(font)
   # Fit by measured glyph width, independent of column and UID position.
   needed=p.fontMetrics().horizontalAdvance(label)
   if needed>w-5:
    font.setStretch(max(72,round(98*(w-5)/needed)));p.setFont(font)
   if p.fontMetrics().horizontalAdvance(label)>w-4:
    font.setPixelSize(max(10,round(font.pixelSize()*(w-6)/p.fontMetrics().horizontalAdvance(label))))
    p.setFont(font)
   p.drawText(QRect(1,0,w-2,h),Qt.AlignCenter,p.fontMetrics().elidedText(label,Qt.ElideRight,w-3))
   p.restore()
  p.end()

class Panel(QWidget):
 def paintEvent(self,event):
  p=QPainter(self);paper(p,self.width(),self.height());p.end()
 def __init__(self,db='local/assistant.db'):
  super().__init__()
  self.setWindowTitle("星屿手记  ·  游戏叠加版");self.resize(740,min(845,QApplication.primaryScreen().availableGeometry().height()-58))
  self.db=Records(db);self.pool=ThreadPoolExecutor(1)
  self.day=gift_day();self.db.reset_gifts(self.day)
  self.gift_prev=None;self.gift_stale=None
  self.reader=None;self.work=None;self.stream=None;self.gate=Gate();self.uid='demo'
  self.rev=0;self.data={};self.pending=None;self.last=0;self.recent=0
  l=QVBoxLayout(self);l.setContentsMargins(18,0,18,12);l.setSpacing(8)
  title=Brand()
  self.badge=QLabel('离线体验 · 独立存档');self.badge.setObjectName('badge')
  self.badge.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
  self.fx_toggle=QCheckBox('界面光效')
  animate=wintypes.BOOL()
  self.fx_toggle.setChecked(bool(win.SystemParametersInfoW(0x1042,0,ctypes.byref(animate),0) and animate.value))
  self.fx_toggle.setToolTip('仅在助手窗口中显示按下光效')
  self.updates=Updates(self)
  self.auto_updates=QCheckBox('启动检查')
  self.auto_updates.setToolTip('启动时从 GitHub 检查新版，不发送游戏数据')
  self.auto_updates.setVisible(bool(VERSION))
  self.auto_updates.setChecked(bool(VERSION) and not (INSTALL_ROOT/OFF).exists())
  self.auto_updates.toggled.connect(self.updates.configure)
  header=line(title,self.badge,self.fx_toggle,self.auto_updates,self.updates.button);header.setStretch(1,1);l.addLayout(header)
  self.strip=Strip();self.marks=[];self.order_marks=[]
  self.source=QComboBox();self.source.addItems(samples)
  self.live=btn('连接游戏窗口',self.toggle)
  self.floatbox=QCheckBox('游戏叠加层')
  self.floatbox.setChecked(True)
  self.detailbox=QCheckBox('详细')
  self.hud=GameHud();self.hotkeys=set();self.in_game=False
  self.floatbox.toggled.connect(self.overlay)
  self.detailbox.toggled.connect(self.render)
  replay=btn("回放样本",self.demo)
  l.addLayout(line(self.source,replay,self.live,self.floatbox,self.detailbox))
  version=Path('../VERSION.txt')
  portable=version.is_file() or not Path('local/'+samples['星订单']+'.png').is_file()
  if portable:
   self.source.hide();replay.hide()
   if version.is_file():self.setWindowTitle(self.windowTitle()+'  '+version.read_text(encoding='utf8').strip())
  self.keys=QLabel('连接后可最小化助手   ·   Ctrl+Alt+J 显隐叠加层   ·   Ctrl+Alt+D 切换详细')
  self.keys.setObjectName('hint');l.addWidget(self.keys)
  self.tabs=QTabWidget();l.addWidget(self.tabs)
  def page(name):
   w=QWidget();self.tabs.addTab(w,name);return QVBoxLayout(w)
  a=page("画面")
  self.image=QLabel();self.image.setAlignment(Qt.AlignCenter)
  self.image.setFixedHeight(144);self.image.setScaledContents(False)
  self.image.setStyleSheet('background:#EAF4FF;border-radius:6px')
  self.intro=QLabel(
   '<span style="font-size:22px;font-weight:bold">开始识别</span><br>'
   '打开星布谷地，在上方选择「连接游戏窗口」。')
  self.intro_text=self.intro.text()
  self.intro.setObjectName('guide')
  self.intro.setWordWrap(True)
  self.quick=QLabel(
   '<p style="font-size:18px;color:#2D4C72"><b>建造　/　植物</b></p>'
   '<p>切到植物栏查看推荐亲本。选中花株，可优先查看它的配对。</p>'
   '<p style="font-size:18px;color:#2D4C72"><b>烹饪　/　配方</b></p>'
   '<p>探索菜肴时，按相同颜色找到所需食材。</p>'
   '<p style="font-size:18px;color:#2D4C72"><b>离线查询</b></p>'
   '<p>不用连接游戏，也可以在上方查询菜谱、花卉配方和友邻喜好。</p>')
  self.quick.setAlignment(Qt.AlignTop);self.quick.setWordWrap(True)
  self.quick.setStyleSheet('background:#EAF4FF;border-radius:6px;padding:15px')
  a.addWidget(self.intro);a.addWidget(self.quick,1)
  self.scene=QLabel("初始化本地识别…");self.scene.setObjectName('scene')
  self.guide=QLabel();self.guide.setWordWrap(True);self.guide.setTextFormat(Qt.PlainText)
  self.guide.setObjectName('guide')
  self.guide.hide()
  self.info=QLabel();self.info.setWordWrap(True);self.info.setTextFormat(Qt.PlainText)
  self.cards=QListWidget();self.cards.itemClicked.connect(lambda item:self.lookup(item.data(Qt.UserRole)))
  self.cards.setIconSize(QSize(46,46))
  self.importBtn=btn('核对本屏合计 → 背包',self.review)
  a.addWidget(self.importBtn);self.importBtn.hide()
  self.iconName=QLineEdit();self.iconName.setPlaceholderText('为当前选中图标命名')
  self.tagbtn=btn("记住图标",self.save_icon)
  self.garden=GardenSession()
  self.planbox=QComboBox()
  self.planbox.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
  self.planbox.setMinimumContentsLength(12)
  self.planbox.setAccessibleName('本次建造可配方案')
  self.planbox.setToolTip('选一个目标锁定亲本；切回自动推荐可解除锁定。不同方案会共用亲本，不能相加。')
  self.planbox.activated.connect(self.choose_plan)
  self.rescan=btn('重新扫描',self.reset_garden)
  self.rescan.setToolTip('清空本次记录和锁定方案，从当前画面重新统计')
  self.strategy=QComboBox();self.strategy.addItems(MODES);self.strategy.setMaximumWidth(192)
  self.strategy.setAccessibleName('花卉产出策略')
  self.strategy.setToolTip('默认按本次建造看到的花可配组数排序。选中花株后优先分析该花。')
  self.strategy.currentIndexChanged.connect(self.render)
  a.addWidget(self.image);a.addLayout(line(self.scene,self.strategy))
  plans=line(self.planbox,self.rescan);plans.setStretch(0,1);a.addLayout(plans)
  a.addWidget(self.guide);a.addWidget(self.info);a.addWidget(self.cards,1)
  a.addLayout(line(self.iconName,self.tagbtn))
  self.iconName.hide();self.tagbtn.hide()
  self.auto=QCheckBox('实时自动校准：菜谱、近期已送、背包库存（减少需核对）')
  self.auto.setChecked(True)
  self.auto.toggled.connect(self.reset_calibration)
  self.reset_calibration()
  a.addWidget(self.auto)
  b=page("菜谱")
  self.query=QLineEdit();self.query.setPlaceholderText("查菜名或食材 · 149 道")
  self.results=QListWidget();self.detail=QLabel();self.detail.setWordWrap(True)
  self.query.textChanged.connect(self.search);self.results.currentItemChanged.connect(self.describe)
  b.addWidget(self.query);b.addWidget(self.results);b.addWidget(self.detail)
  b.addLayout(line(*[btn(t,lambda t=t:self.mark(t)) for t in ['已掌握','待探索','未解锁','未知']]))
  b=page("背包")
  hint=QLabel("手动确认背包合计，未填为未知。分类标签用空格分隔，如：水果类 红色水果。\n同一份食材只会分配一次。点击记录可修改。");hint.setWordWrap(True);b.addWidget(hint)
  self.stocklist=QListWidget();b.addWidget(self.stocklist);self.stocklist.itemClicked.connect(self.edit)
  self.item=QLineEdit();self.item.setPlaceholderText('名称，如 苹果')
  self.qty=QSpinBox();self.qty.setRange(0,999999)
  self.tags=QLineEdit();self.tags.setPlaceholderText('配方分类 / 品质标签')
  b.addLayout(line(self.item,self.qty,self.tags));b.addLayout(line(btn("保存合计",self.save),btn("改为未知",lambda:self.save(True))))
  for tab,values in [('杂交',[f"{r['result']}    ←    {r['parent1']} + {r['parent2']}" for r in flowers]),('友邻',[pref(n) for n in friends])]:
   b=page(tab);q=QLineEdit();q.setPlaceholderText('按名称、亲本或标签查询')
   v=QListWidget();v.addItems(values);v.setWordWrap(True)
   if tab=='杂交':self.fsearch=q;self.ftab=b.parentWidget()
   else:self.friendlist=v;self.friendquery=q
   q.textChanged.connect(lambda t,v=v:[v.item(i).setHidden(t not in v.item(i).text()) for i in range(v.count())])
   b.addWidget(q);b.addWidget(v)
   b.addWidget(QLabel("公共资料 · 不代表当前 UID 已发现"))
  self.status=QLabel('本地处理   /   不发送游戏输入');self.status.setWordWrap(True);l.addWidget(self.status)
  self.status.setObjectName('status')
  self.fx=PanelFX(self)
  self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(120)
  self.search();self.refresh()
  if portable:
   self.stop();self.status.setText('请先打开游戏，再点击「连接游戏窗口」。未连接时可查询菜谱。')
  else:self.demo()
 def stock(self):return self.db.get(self.uid,'bag')
 def refresh(self):
  self.daily=self.db.get(self.uid,'gift:'+self.day)
  for i,n in enumerate(friends):
   it=self.friendlist.item(i)
   text=pref(n)
   if n in self.daily:text+='\n今日已送（北京 06:00 刷新）：'+'、'.join(self.daily[n])
   if it.text()!=text:it.setText(text);it.setHidden(self.friendquery.text() not in text)
  self.stocklist.clear()
  for k,(qty,tags) in self.stock().items():
   i=QListWidgetItem(f'{k}   × {qty}     '+ '  '.join(tags));i.setData(Qt.UserRole,k);self.stocklist.addItem(i)
  self.recipe_labels();self.describe();self.render()
 def edit(self,it):
  n=it.data(Qt.UserRole);q,t=self.stock()[n];self.item.setText(n);self.tags.setText(' '.join(t));self.qty.setValue(q)
 def can(self):
  if self.uid and (self.uid=='demo' or time.monotonic()-self.recent<4):return True
  self.status.setText('未确认 UID，已暂停写入');return False
 def save(self,remove=False):
  n=self.item.text().strip()
  if not n or not self.can():return
  if remove:
   with self.db.db:self.db.db.execute("delete from notes where uid=? and kind='bag' and name=?",(self.uid,n))
  else:self.db.put(self.uid,'bag',n,[self.qty.value(),self.tags.text().split()])
  self.refresh()
 def search(self):
  self.results.clear();t=self.query.text().strip()
  for n in sorted(n for n in food if t in n+fmt(n)):
   it=QListWidgetItem(n);it.setData(Qt.UserRole,n);self.results.addItem(it)
  self.recipe_labels();self.results.setCurrentRow(0)
 def recipe_labels(self):
  states=self.db.get(self.uid,'recipe')
  for i in range(self.results.count()):
   it=self.results.item(i);n=it.data(Qt.UserRole)
   state=states.get(n,'未知').replace('待探索','待掌握')
   text=f'{n}   ·   {state}'
   if it.text()!=text:it.setText(text)
 def lookup(self,n):
  if isinstance(n,str) and n.startswith("花卉:"):
   self.fsearch.setText(n[3:]);self.tabs.setCurrentWidget(self.ftab);return
  if n in food:self.query.setText(n);self.tabs.setCurrentIndex(1)
 def describe(self,*args):
  n=self.results.currentItem()
  if not n:self.detail.clear();return
  n=n.data(Qt.UserRole)
  state=self.db.get(self.uid,'recipe').get(n,'未知').replace('待探索','待掌握')
  self.detail.setText(f"{n}   ·   {food[n][0]}\n{fmt(n)}\n{state}    /    {check(n,self.stock())}")
 def mark(self,t):
  n=self.results.currentItem()
  if n and self.can():self.db.put(self.uid,'recipe',n.data(Qt.UserRole),t);self.refresh()
 def save_icon(self):
  name=self.iconName.text().strip()
  if not name or 'icon' not in self.data or not self.can():return
  import base64
  self.db.put('demo' if self.uid=='demo' else '000000000','icons',name,base64.b64encode(cv.imencode('.png',self.data['icon'])[1]).decode())
  self.iconName.clear();self.render()
 def icon_match(self,img):
  import base64
  found=[]
  for name,encoded in self.db.get('demo' if self.uid=='demo' else '000000000','icons').items():
   ref=cv.imdecode(np.frombuffer(base64.b64decode(encoded),np.uint8),1)
   score=cv.matchTemplate(img[:124],ref[:124],cv.TM_CCOEFF_NORMED)[0,0]
   if score>.88:found.append((score,name))
  return max(found)[1] if found else '尚未标注'
 def review(self):
  if not self.can():return
  owner=self.uid
  proposed=totals(self.data.get('cells',[]))
  if not proposed:
   self.status.setText('本屏没有同时确认名称和数量的物品');return
  stock=self.stock()
  dlg=QDialog(self);dlg.setWindowTitle('核对可见数量');dlg.resize(480,480)
  layout=QVBoxLayout(dlg)
  layout.addWidget(QLabel('只统计打开此窗口时可见的完整格。未显示数量的不导入。\n请逐行勾选需要覆盖的库存；其他页的同名堆叠不在本次合计内。'))
  table=QTableWidget(len(proposed),3);table.setHorizontalHeaderLabels(['选中覆盖','原记录','本屏合计 · 可改'])
  table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);layout.addWidget(table)
  for i,(name,num) in enumerate(proposed.items()):
   it=QTableWidgetItem(name);it.setCheckState(Qt.Unchecked);it.setFlags(it.flags() & ~Qt.ItemIsEditable)
   table.setItem(i,0,it);old=QTableWidgetItem(str(stock.get(name,['—'])[0]));old.setFlags(Qt.ItemIsEnabled);table.setItem(i,1,old)
   box=QSpinBox();box.setRange(0,999999);box.setValue(num);table.setCellWidget(i,2,box)
  layout.addLayout(line(btn("取消",dlg.reject),btn("仅保存勾选项",dlg.accept)))
  if not dlg.exec() or owner!=self.uid or not self.can():return
  for i,name in enumerate(proposed):
   if table.item(i,0).checkState()==Qt.Checked:
    tags=stock[name][1] if name in stock else TAGS.get(name,[])
    self.db.put(owner,'bag',name,[table.cellWidget(i,2).value(),tags])
  self.refresh()
 def focus_game(self,active):
  if self.in_game==active:return
  self.in_game=active
  if active:
   for key in 'JD':
    if win.RegisterHotKey(wintypes.HWND(int(self.winId())),ord(key),0x4003,ord(key)):self.hotkeys.add(key)
   self.keys.setText('   ·   '.join('Ctrl+Alt+'+k+(' '+label if k in self.hotkeys else ' 已占用，请用复选框') for k,label in [('J','显隐叠加层'),('D','切换详细')]))
   self.render()
  else:
   for k in self.hotkeys:win.UnregisterHotKey(wintypes.HWND(int(self.winId())),ord(k))
   self.hotkeys.clear();self.strip.hide();self.hud.hide()
 def nativeEvent(self,eventType,message):
  msg=wintypes.MSG.from_address(int(message))
  if msg.message==0x0312 and msg.wParam in (ord('J'),ord('D')) and chr(msg.wParam) in self.hotkeys:
   if msg.wParam==ord('J'):self.floatbox.toggle()
   else:self.detailbox.toggle()
   return True,0
  return super().nativeEvent(eventType,message)
 def overlay(self,*args):
  screen=None
  if self.floatbox.isChecked() and self.stream and self.in_game and self.data and self.data['scene']!='未匹配界面':
   screen=game_screen(self.stream.hwnd)
  if screen is None:
   self.strip.hide();self.hud.hide();return
  if self.hud.screen()!=screen:self.hud.setScreen(screen)
  if self.data['scene']=='星订单' and self.order_marks and not self.data['ratio']:
   g=window_rect(self.stream.hwnd,screen)
   self.hud.hide()
   if g.width()<640 or g.height()<400:self.strip.hide();return
   self.strip.show_orders(g,screen,self.data,self.order_marks)
   return
  if self.data['scene']=='烹饪' and self.marks:
   self.strip.highlight(window_rect(self.stream.hwnd,screen),screen,self.data,self.marks)
  elif self.stream and self.data.get('scene')=='建造' and self.data.get('cells') and not self.data['ratio']:
   self.strip.place(self.stream.hwnd,screen,self.data)
  else:self.strip.hide()
  g=window_rect(self.stream.hwnd,screen).intersected(screen.geometry())
  if g.width()<320 or g.height()<240:self.hud.hide();return
  self.hud.place(g,self.data['scene'])
 def choose_plan(self,index):
  self.garden.choose(self.planbox.itemData(index))
  self.render()
 def reset_garden(self):
  self.garden.reset()
  self.render()
 def plan_list(self):
  if self.planbox.view().isVisible():return
  garden=self.garden
  options=list(garden.options)
  if garden.pin and garden.pin not in options:options.insert(0,garden.pin)
  rows=[(f'自动推荐  /  本次 {len(garden.stock)} 种花 · {len(garden.options)} 个方案',None)]
  for p in options:
   cached=' · 缓存' if garden.cached(p) else ''
   rows.append((f'锁定 {p.target}  /  {p.count(garden.stock)} 组{cached}  ·  {p.a} + {p.b}',p))
  if rows!=getattr(self,'plan_rows',None):
   self.plan_rows=rows
   self.planbox.clear()
   for label,plan in rows:self.planbox.addItem(label,plan)
  self.planbox.setCurrentIndex(1+options.index(garden.pin) if garden.pin else 0)
 def render(self):
  self.order_marks=[]
  d=self.data;scroll=self.cards.verticalScrollBar().value();self.cards.clear()
  self.importBtn.setVisible(d.get('scene')=='背包')
  self.importBtn.setEnabled(bool(totals(d.get('cells',[]))))
  self.iconName.setVisible('icon' in d);self.tagbtn.setVisible('icon' in d)
  plants=d.get('scene')=='建造' and d.get('plant_tab',False)
  for w in (self.strategy,self.planbox,self.rescan):w.setVisible(plants)
  if d.get('scene')!='建造':
   self.garden.observe(d)
   if not self.garden.stock:self.plan_list()
  self.guide.setTextFormat(Qt.PlainText)
  guide=exploration(d,self.stock())
  self.guide.setText('\n'.join(guide));self.guide.setVisible(bool(guide))
  self.intro.setVisible(not d);self.quick.setVisible(not d)
  for w in (self.cards,self.scene,self.info):w.setVisible(bool(d))
  if not d:
   self.strip.hide();self.hud.hide();self.image.hide()
   self.scene.setText('等待画面');self.info.clear();return
  self.image.setVisible(not self.image.pixmap().isNull() and self.height()>=700)
  self.scene.setText(('植物  /  产出策略' if plants else d['scene'])+('   ·   试验布局' if d['ratio'] else '   ·   16:10' if d.get('extra_y') else ''))
  lines=list(d['lines'])
  if d['scene']=='赠礼':
   from gift_view import advise
   view=dict(d,saved=self.daily.get(d['friend'],[]))
   lines.extend(advise(view,friends[d['friend']],self.stock()) if d['friend'] else ['未确认友邻，暂停推荐'])
  elif d['friend']:lines.append(pref(d['friend']))
  cells=d.get('cells',[])
  items=[]
  for ix,q in enumerate(cells,1):
   label=q['label']
   if q['selected']:
    manual=self.icon_match(q['tile'])
    if manual!='尚未标注':label=manual
    lines.append('选中格  /  '+label)
   q['display']=label
   amount=str(q['qty']) if q['qty'] is not None else '—'
   text=f"{'▶' if q['selected'] else '  '} {ix:02}    {label}    × {amount}"
   it=QListWidgetItem(QIcon(pic(q['tile'],46)),text)
   if not q['ok']:it.setForeground(QColor('#9b5600'))
   if q['selected']:it.setBackground(QColor('#fff1a3'))
   it.setToolTip(f"图标相似度 {q['score']:.2f}   ·   数量 — 表示未读到")
   if q['ok'] and label in food:it.setData(Qt.UserRole,label)
   if q['ok'] and q.get('flower') and label==q['label']:
    root=q['flower']
    if any(root in [r['result'],r['parent1'],r['parent2']] for r in flowers):
     it.setData(Qt.UserRole,'花卉:'+root)
     it.setToolTip(it.toolTip()+'  ·  点击查询杂交')
   items.append(it);self.cards.addItem(it)
  if d['scene']=='建造':
   n=sum(q['ok'] for q in cells)
   lines[0]=f'已识别  {n} / {len(cells)} 格'+(f'    ·    {len(cells)-n} 格待核对' if n<len(cells) else '')
   parents=set()
   self.garden.observe(d,self.uid)
   if plants:
    tips,parents=self.garden.advice(flowers,self.strategy.currentIndex(),self.detailbox.isChecked())
    self.plan_list()
    self.guide.setTextFormat(Qt.RichText)
    self.guide.setText('<br>'.join(plant_line(line,self.garden.target if i==0 else '') for i,line in enumerate(tips)))
    self.guide.show()
   for q,it in zip(cells,items):
    q['parent_hint']=bool(usable(q) and q['flower'] in parents)
    if q['parent_hint']:
     it.setForeground(QColor('#086f9c'));it.setText(it.text()+'    /    推荐亲本')
  if d['scene']=='背包':
   sums=totals(cells)
   lines.append('本屏  ·  '+'   '.join(f'{n} ×{v}' for n,v in list(sums.items())[:4]) if sums else '暂无可确认合计')
  self.info.setText('\n'.join(lines))
  bag=self.stock();states=self.db.get(self.uid,'recipe')
  recipes=d.get('recipes',{})
  names=list(recipes)+[n for n in d['dishes'] if n not in recipes] if d['scene']=='烹饪' else d['dishes']
  detailed=self.detailbox.isChecked()
  if d['scene']=='星订单' and not d['ratio']:
   for card in d.get('orders',[]):
    kind,label=order_status(card,states,bag,check)
    self.order_marks.append(dict(card,kind=kind,label=label,
                                 recipe=fmt(card['name']) if detailed else ''))
  for idx,n in enumerate(names):
   state=recipes.get(n,states.get(n,'掌握未知'))
   if state=='待探索':state='待掌握'
   result='画面缺料' if n in d['dishes'] and d.get('state')=='缺料' else check(n,bag)
   if self.order_marks:result=self.order_marks[idx]['label']
   s=f"{n}    ·    {state}    /    {result}"
   i=QListWidgetItem(s+'\n'+fmt(n));i.setData(Qt.UserRole,n)
   if self.order_marks:i.setForeground(QColor(ORDER_COLORS[self.order_marks[idx]['kind']][1]))
   self.cards.addItem(i)
  self.cards.verticalScrollBar().setValue(scroll)
  if not self.cards.count():self.cards.addItem("切换上方标签页，查询菜谱、亲本或友邻喜好")
  body=content(d,guide,lines,bag,states,detailed,food,check,totals)
  title='星屿  /  '+d['scene']+('   ·   详细' if detailed else '')
  if plants:
   title='植物  /  '+self.strategy.currentText()+('   ·   详细' if detailed else '')
   if self.garden.pin:title+=' · 已锁定'
   elif self.garden.follow:title+=' · 跟随配对'
   body=tips
  footer=[]
  if self.stream:
   if not self.uid:footer.append('UID 确认中 · 暂停写入')
   elif d['scene'] in ('背包','烹饪'):
    sync=d.get('sync') or '自动校准已关闭'
    footer.append(sync.split(' · 滚动')[0] if 'utensil' in d else sync)
  shortcuts=['Ctrl+Alt+'+k+' '+label for k,label in [('D','精简' if detailed else '详细'),('J','隐藏')] if k in self.hotkeys]
  if shortcuts:footer.append('    '.join(shortcuts))
  recipe=None
  if d['scene']=='烹饪':
   name=d.get('target',next(iter(d['dishes']),None))
   if name in food and len(body)>1 and body[1]==fmt(name):recipe=food[name][1]
  self.marks=ingredient_marks(d,recipe,bag)
  self.hud.update_card(title,body,'\n'.join(footer),recipe,self.garden.target if plants else '');self.overlay()
 def reset_calibration(self):
  self.prev=None
  self.calibration=''
 def rollover(self,day):
  if day==self.day:return
  self.day=day;self.db.reset_gifts(day)
  # Do not re-import yesterday's still-open panel until it changes.
  self.gift_prev=None
  if self.data.get('scene')=='赠礼' and self.data.get('recent'):
   self.gift_stale=(self.uid,self.data['friend'],tuple(self.data.pop('recent')))
  self.refresh()
 def calibrate(self,d):
  u=self.gate.step('' if d['ratio'] else d['uid'])
  if self.uid!=u:
   self.item.clear();self.tags.clear();self.qty.setValue(0);self.uid=u
   self.reset_calibration()
  self.recent=time.monotonic()
  self.badge.setText('UID ····'+u[-4:] if u else 'UID 未确认 · 暂停写入')
  scene=d['scene']
  friend=d.get('friend')
  items=tuple(d.get('recent',()))
  if self.gift_stale and u:
   if self.gift_stale==(u,friend,items):d.pop('recent',None);items=()
   else:self.gift_stale=None
  if u and self.auto.isChecked() and scene=='赠礼' and friend in friends and items:
   key=(u,friend,self.day)
   if self.gift_prev and self.gift_prev[0]==key:
    self.db.add_gifts(u,self.day,friend,[n for n in items if n in self.gift_prev[1]])
   self.gift_prev=(key,items)
  else:self.gift_prev=None
  if not u or not self.auto.isChecked() or scene not in ('背包','烹饪'):
   self.reset_calibration()
   return ''
  if scene=='背包':
   cells=d['cells']
   sums=totals(cells)
   # A doubtful stack with the same candidate makes the total ambiguous.
   for q in cells:
    if not q['ok'] or q['qty'] is None or q['qty']<=0:
     sums.pop(q['name'],None)
   obs=(u,scene,tuple((q['name'],q['ok'],q['qty']) for q in cells))
   valid=bool(sums)
  else:
   recipes=d.get('recipes',{})
   obs=(u,scene,tuple(sorted(recipes.items())))
   valid=bool(recipes)
  if not valid:
   self.reset_calibration()
   return '未读到可靠数据，未校准'
  if obs!=self.prev:
   self.prev=obs;self.calibration=''
   return '校准中，请停稳画面'
  if self.calibration:return self.calibration
  if scene=='烹饪':
   saved=self.db.get(u,'recipe')
   changes=[(u,'recipe',n,json.dumps(s)) for n,s in recipes.items() if saved.get(n)!=s]
   with self.db.db:
    self.db.db.executemany("insert or replace into notes values(?,?,?,?,datetime('now','localtime'))",changes)
   self.calibration=f'已校准 {len(recipes)} 道，更新 {len(changes)} 道 · 滚动列表继续'
  else:
   stock=self.stock();changed=lower=0
   for name,num in sums.items():
    old,tags=stock.get(name,[-1,TAGS.get(name,[])])
    if num<old:lower+=1
    elif num>old:
     self.db.put(u,'bag',name,[int(num),tags]);changed+=1
   self.calibration=f'本屏校准 {len(sums)-lower} 项，更新 {changed} 项'
   if lower:self.calibration+=f' · {lower} 项减少，请核对本屏合计'
  return self.calibration
 def stop(self):
  self.gift_prev=None;self.gift_stale=None
  self.focus_game(False)
  self.rev+=1;self.pending=None
  if self.stream:
   old=self.stream;self.stream=None
   try:old.stop()
   except Exception:traceback.print_exc()
  self.intro.setText(self.intro_text)
  self.live.setText("连接游戏窗口");self.gate=Gate();self.uid='';self.data={};self.image.clear();self.refresh()
  self.badge.setText("未连接");self.status.setText('已停止 · 不写入档案')
  self.item.clear();self.tags.clear();self.qty.setValue(0);self.reset_calibration()
 def demo(self):
  self.stop();self.uid='demo';self.badge.setText('离线体验 · 独立存档');self.refresh()
  self.pending=read_sample(self.source.currentText());self.status.setText("正在分析本地样本…")
 def toggle(self):
  if self.stream:self.stop();return
  choices=windows()
  if not choices:QMessageBox.information(self,'未找到游戏','请打开标题含「星布谷地」或 Petit Planet 的游戏窗口。');return
  key,ok=QInputDialog.getItem(self,'选择要读取的窗口','只捕获选定窗口，不发送操作',list(choices),0,False)
  if not ok:return
  self.stop()
  try:self.stream=Stream(choices[key])
  except Exception as e:self.status.setText(str(e));return
  self.intro.setText('已连接，等待游戏画面…')
  self.live.setText("停止采集");self.badge.setText('UID 确认中');self.status.setText("等待窗口画面…");self.last=time.monotonic()
 def analyze(self,img):
  if not self.reader:self.reader=Reader()
  return self.reader.scan(img)
 def tick(self):
  self.rollover(gift_day())
  if self.stream:self.focus_game(win.GetForegroundWindow()==self.stream.hwnd)
  if self.stream and (self.stream.closed or win.IsIconic(self.stream.hwnd) or time.monotonic()-max(self.last,self.stream.last)>8):
   self.stop();self.status.setText("窗口不可用或画面超时，已停止采集");return
  if self.work:
   if not self.work.done():return
   f=self.work;self.work=None
   if self.job==self.rev and self.frame_day==self.day:
    try:d=f.result()
    except Exception as e:self.stop();self.status.setText(str(e));traceback.print_exc();return
    self.data=d;self.image.setPixmap(pic(self.current,228))
    msg=self.calibrate(d) if self.stream else '样本 · 不写入真实 UID'
    d['sync']=msg
    self.refresh();self.status.setText(msg or ('实时窗口 · 自动校准已关闭' if not self.auto.isChecked() else '实时窗口 · 仅供参考'))
  img=self.pending;self.pending=None
  if self.stream and self.stream.frame:
   ts,im=self.stream.frame
   if ts>self.last:self.last=ts;img=im
  if img is not None:
   self.current=img;self.job=self.rev;self.frame_day=self.day;self.work=self.pool.submit(self.analyze,img)
 def closeEvent(self,event):
  self.updates.stop();self.timer.stop();self.stop();self.strip.close();self.hud.close();self.pool.shutdown(wait=True);self.db.db.close();event.accept()
if __name__=='__main__':
 if VERSION and redirect():sys.exit(0)
 app=QApplication(sys.argv);app.setStyle('Fusion');app.setStyleSheet(style)
 p=Panel();p.show();QTimer.singleShot(1100,p.updates.start);sys.exit(app.exec())
