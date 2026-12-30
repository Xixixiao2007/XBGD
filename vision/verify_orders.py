"""Offline checks for the per-card overlay; no capture or player data needed."""
from panel import *
from game_hud import order_status,ORDER_COLORS
from unittest.mock import patch
from types import SimpleNamespace

name='香米糕'
stock={'小麦':[1,['谷物类']],'稻米':[1,[]],'奶':[1,[]]}
def result(qty,learned='已掌握',bag=stock):
 return order_status(dict(name=name,qty=qty),{name:learned},bag,check)[0]
assert result(1,'待探索',{})=='ready'
assert result(0)=='cook' and result(0,'待探索')=='learn'
assert result(0,'已掌握',dict(stock,奶=[0,[]]))=='short'
assert result(0,'已掌握',{})=='check' and result(0,'未知')=='check'
assert result(0,'已掌握',{'香米糕':[1,[]]})=='check'
assert result(None,'已掌握',{'香米糕':[1,[]]})=='check'
assert len(set(ORDER_COLORS.values()))==5
app=QApplication([]);app.setStyleSheet(style)
p=Panel(':memory:');p.timer.stop();p.stop()
for view in (p.hud,p.strip):view.setAttribute(Qt.WA_DontShowOnScreen)
p.stream=SimpleNamespace(hwnd=0,stop=lambda:None)
p.in_game=True
p.data=dict(scene='星订单',width=2560,extra_y=160,ratio=False,lines=[],friend='',dishes=[name,name],
            orders=[dict(name=name,x=238,y=412,qty=1),dict(name=name,x=1746,y=412,qty=0)])
with patch('panel.game_screen',return_value=app.primaryScreen()),patch('panel.window_rect',return_value=QRect(0,0,1280,800)):
 p.render();app.processEvents()
 assert [m['kind'] for m in p.order_marks]==['ready','check']
 assert p.hud.isHidden() and not p.strip.isHidden()
 assert p.strip.windowFlags()&Qt.WindowTransparentForInput
 for details in (False,True):
  p.detailbox.setChecked(details);app.processEvents()
  image=p.strip.grab().toImage()
  for m in p.order_marks:
   def alpha(dx,dy):
    return image.pixelColor(round((m['x']+dx)*image.width()/2560),round((m['y']+dy)*image.height()/1600)).alpha()
   assert alpha(0,0)>0 and alpha(290,90)>0
   assert (alpha(200,250)>0)==details
   assert not any(alpha(270,y) for y in (0,47,140,210,310,392))
 p.floatbox.setChecked(False)
 assert p.strip.isHidden() and p.hud.isHidden()
 p.floatbox.setChecked(True)
 p.data.update(dishes=[],orders=[])
 p.render()
 assert p.strip.isHidden() and not p.order_marks
p.close()
print('PASS five states, duplicate cards, visible stock priority, clear game labels, detail and hide')

