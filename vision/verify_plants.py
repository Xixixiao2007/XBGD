"""Stand-alone, no personal data, no game window. Run in vision/."""
from panel import *
from plant_plan import plant_tab
from PySide6.QtTest import QTest
from PySide6.QtCore import QPoint

def item(n,v,selected=False,ok=True,kind='株'):
 return dict(ok=ok,name=n+kind,flower=n,qty=v,selected=selected)

def plan(cells,mode=0):
 return recommend(cells,flowers,mode,True)

a,b=item('黄雏菊',8),item('白雏菊',21)
bud=item('黄雏菊',1,kind='花苞')
c,d=item('炽橙向日葵',2),item('奶黄向日葵',2)
cells=[a,b,bud,c,d]
text,names=plan(cells)
assert names=={'白雏菊','黄雏菊'} and '9 组' in text[0] and '淡粉雏菊' in text[0]
assert '淡粉向日葵' in plan(cells,1)[0][0]
assert '10 组' in plan(cells,2)[0][0]
assert '淡粉向日葵' in plan([a,b,dict(c,selected=True),d])[0][0]
assert '紫霞百合' in plan([item('青百合',5)])[0][0] and '2 组' in plan([item('青百合',5)])[0][0]
assert not plan([item('青百合',1)])[1]
assert not plan([item('青百合',None),dict(a,ok=False),item('青百合',9,kind='')])[1]
assert '本屏缺' in plan([a])[0][0]
assert '核对' in plan([dict(a,selected=True,qty=None),b])[0][0]
assert not plan([a,dict(b,label='白雏菊',display='自定义')])[1]
assert not plan([])[1]
print('PASS visible pair counts, grade, selection, self, bud, unknown, manual alias')
for row in (1033,1119):
 screen=np.zeros((1440,2560,3),np.uint8)
 screen[row+31:row+41,72:152]=[94,213,248]
 assert not plant_tab(screen,row)
 screen[row+31:row+41,1556:1636]=[94,213,248]
 screen[row+31:row+41,72:152]=0
 assert plant_tab(screen,row)
 assert not plant_tab(screen,2152-row)
app=QApplication([])
app.setStyle('Fusion');app.setStyleSheet(style)
p=Panel(':memory:');p.timer.stop();p.stop()
for widget in (p,p.hud,p.strip):widget.setAttribute(Qt.WA_DontShowOnScreen)
p.show();app.processEvents()
for w,h in [(1920,1080),(1707,1067),(1280,800),(960,600)]:
 g=QRect(-w,104,w,h);p.hud.update_card('建造',['识别 12 / 14 格'],'测试')
 p.hud.place(g,'建造');app.processEvents()
 pos=p.hud.geometry()
 assert pos.left()>=g.x()+w*.30 and pos.right()<g.x()+w*.71 and pos.y()<g.y()+h*.03
 # Identical labels at either end must use exactly the same geometry and font.
 p.strip.base=2560
 p.strip.cells=[dict(display='同名沙发',selected=False,ok=True,x=x) for x in (160,2400)]
 p.strip.resize(w,round(44*w/2560))
 im=p.strip.grab().toImage()
 for fraction in (160/2560,2400/2560):
  assert im.pixelColor(round(fraction*im.width()),im.height()-3).alpha()>0
assert all(x.windowFlags()&Qt.WindowTransparentForInput for x in (p.strip,p.hud))
p.fx_toggle.setChecked(True)
QTest.mousePress(p.detailbox,Qt.LeftButton,pos=QPoint(7,9))
QTest.qWait(95)
assert p.fx.timer.isActive() and any(p.fx.buf)
QTest.mouseRelease(p.detailbox,Qt.LeftButton,pos=QPoint(7,9))
assert p.detailbox.isChecked()
p.fx_toggle.setChecked(False)
QTest.qWait(50)
assert p.fx.isHidden() and not p.fx.timer.isActive()
assert not p.db.db.total_changes
p.close()
print('PASS layout, labels, transparent HUD, panel-only native effects and opt-out')

