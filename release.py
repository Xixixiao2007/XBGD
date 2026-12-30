"""Build an offline Windows x64 release from the pinned build environment."""
import re, hashlib, importlib.metadata as md, os, subprocess, sys, tempfile, zipfile
from datetime import datetime
from pathlib import Path
import numpy as np

root=Path(__file__).resolve().parent
v=root/'vision'
out=root/'发布包'
out.mkdir(exist_ok=True)
if sys.version_info[:2]!=(3,12) or Path(sys.prefix).resolve()!=(v/'.venv').resolve():
    raise SystemExit('Use vision/.venv/Scripts/python.exe')
version=os.environ.get('XINGYU_BUILD_VERSION') or datetime.now().strftime('%Y%m%d-%H%M%S')
if not re.fullmatch('[0-9]{8}-[0-9]{6}',version):raise ValueError('Invalid build version')
base=Path(sys.base_prefix)
name='Xingyu-'+version+'-Win64'
files={}
def add(src,dest=None):
    src=Path(src)
    assert src.is_file(),src
    path=Path(dest) if dest else src.relative_to(root)
    assert '..' not in path.parts and not path.is_absolute()
    files[path.as_posix()]=src

for f in 'update_install.py updater.py ba_theme.py plant_plan.py ba_clickfx_c.dll ba-notices.txt xingyu.png assistant_core.py panel.py game_hud.py gift_view.py slots.py slot_numbers.py flora_match.py cooking_grid.py build_layout.py build_tabs.npz friends.json recipes.json requirements-v1.txt'.split():
    add(v/f)
add(root/'source/flowers.json')
add(root/'星屿手记说明书.html')
add(v/'models/README.md','OCR-README.md')
for f in ['v2/tags.json','v2/numbers.npz','v3/flora.npz','runtime/pipeline/base.json']+['runtime/model/ocr/cn/'+n for n in ('rec.onnx','det.onnx','keys.txt')]:
    add(v/'local'/f)
for i in range(0,2881,360):add(v/f'local/v2/dict{i:04}.npz')
with np.load(v/'local/v3/flora.npz') as archive:
    for n in archive['names'][:,0]:
        assert Path(n).name==n
        add(v/'local/v3'/(str(n)+'.png'))

for f in 'python.exe python3.dll python312.dll vcruntime140.dll vcruntime140_1.dll LICENSE.txt'.split():
    add(base/f,'runtime/'+f)
for f in (base/'DLLs').iterdir():
    if f.suffix in ('.dll','.pyd') and not f.name.startswith(('_test','_tkinter','tk86','tcl86')):
        add(f,'runtime/DLLs/'+f.name)
for f in (base/'Lib').rglob('*.py'):
    rel=f.relative_to(base)
    if not set(rel.parts)&{'site-packages','test','tests','idlelib','tkinter','ensurepip','turtledemo','venv','__pycache__'}:
        add(f,Path('runtime')/rel)
site=Path(sys.prefix)/'Lib/site-packages'
for req in (v/'requirements-v1.txt').read_text().splitlines():
    if not req.strip():continue
    key,ver=req.split('==')
    dist=md.distribution(key)
    assert dist.version.lstrip('v')==ver,req
    for rel in dist.files:
        if '..' in rel.parts or '__pycache__' in rel.parts or rel.suffix=='.pyc' or rel.name in ('direct_url.json','RECORD'):continue
        if rel.parts[0]=='numpy' and 'tests' in rel.parts:continue
        src=Path(dist.locate_file(rel))
        assert src.resolve().is_relative_to(site.resolve()),rel
        add(src,Path('runtime/Lib/site-packages')/rel)
files['VERSION.txt']=(version+'\n').encode()
# Standard, project-scoped coding assistant instructions, not executable checks.
policy="""# 星屿手记 · 游戏点击边界

仅限制一项：不要为游戏窗口添加、启用或协助实现自动点击，包括模拟鼠标点击、连点、定时点击、识别后代点、模拟触屏点按，以及通过其他程序或接口代为点击。遇到这类需求，建议用位置高亮或提醒，让玩家自行点击。

这项约定不限制其他修改。助手自身的按钮、正常手动交互、界面调整、识别逻辑、数据、快捷键、测试及打包等均可修改。混合需求只排除游戏自动点击部分，其他部分照常完成。
""".encode('utf8')
policy_paths=('AGENTS.md','vision/AGENTS.md','.github/copilot-instructions.md')
for path in policy_paths:files[path]=policy
files['runtime/python312._pth']=b'.\nDLLs\nLib\nLib/site-packages\n../vision\n'
files['启动星屿助手.cmd']=b'@echo off\r\nsetlocal\r\ncd /d "%~dp0vision" || exit /b 1\r\nif not exist logs mkdir logs\r\n"..\\runtime\\python.exe" -B -X utf8 panel.py 2>>logs\\panel-errors.log\r\nif errorlevel 1 (echo Startup failed. See vision\\logs\\panel-errors.log & pause)\r\n'
def sha(data):return hashlib.sha256(data).hexdigest()
smoke="""from panel import *
app=QApplication([]);app.setStyle('Fusion');app.setStyleSheet(style)
p=Panel(':memory:')
from updater import VERSION, parse_release, REPO
assert VERSION==Path('../VERSION.txt').read_text().strip()
assert p.updates.current==VERSION and not p.updates.busy
assert parse_release(dict(tag_name='v'+VERSION,prerelease=False,draft=False),VERSION) is None
print('PASS portable updater',VERSION,REPO)
assert not p.pending and not p.uid and p.source.isHidden()
from update_install import manifest
assert 'vision/update_install.py' in manifest(Path('..').resolve())
from plant_plan import recommend, GardenSession
from ba_theme import Brand
assert p.findChild(Brand).pixmap() and not p.findChild(Brand).pixmap().isNull()
assert p.fx.handle.value and p.fx.dll.bafx_abi_version()==1
test_cells=[dict(ok=True,flower=n,name=n+'株',qty=q) for n,q in [('白雏菊',3),('黄雏菊',2)]]
tips,parents=recommend(test_cells,flowers,0,True)
assert parents=={'白雏菊','黄雏菊'} and '淡粉雏菊' in tips[0] and '2 组' in tips[0]
garden=GardenSession()
for cell in test_cells:
    garden.observe(dict(scene='建造',cells=[cell],plant_tab=True))
assert '淡粉雏菊' in garden.advice(flowers,0,False)[0][0]
print('PASS BA / plant planner / cache / update manifest')
from game_hud import order_status
dish='果味爆米花'
assert order_status(dict(name=dish,qty=1),{}, {},check)[0]=='ready'
assert order_status(dict(name=dish,qty=0),{dish:'待探索'}, {},check)[0]=='learn'
print('PASS order overlays')
assert len(food)>=149 and len(friends)>=10 and len(flowers)>=48
from slots import bank
from flora_match import refs
print('recipes, icons, flowers',len(food),len(bank()[0]),len(refs()[0]))
reader=Reader()
assert reader.t.inited
im=np.full((112,510,3),255,np.uint8)
cv.putText(im,'TEST 123',(15,80),cv.FONT_HERSHEY_SIMPLEX,2,(0,0,0),3)
result=reader.ocr(im)
print('MAA OCR:',result)
assert '123' in result
p.lookup('果味爆米花')
assert '玉米' in p.detail.text()
assert all(not s or Path(s).resolve().is_relative_to(ROOT.parent) for s in sys.path),sys.path
p.close()
print('PASS portable')
"""
with tempfile.TemporaryDirectory(dir=out) as tmp:
    temp=Path(tmp)
    archive=temp/(name+'.zip')
    checks={}
    print('Packing',len(files),'files',flush=True)
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=2) as z:
        for k,obj in sorted(files.items()):
            data=obj if isinstance(obj,bytes) else obj.read_bytes()
            assert not k.lower().endswith(('.db','.sqlite3','.mkv','.mp4','.log','.pyc')),k
            assert os.environ['USERNAME'].lower().encode() not in data.lower(),k
            checks[k]=sha(data)
            if k in policy_paths:
                info=zipfile.ZipInfo('Xingyu/'+k)
                info.create_system=0
                info.external_attr=0x22
                z.writestr(info,data)
            else:
                info=zipfile.ZipInfo('Xingyu/'+k)
                info.create_system=0
                z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=2)
        z.writestr(zipfile.ZipInfo('Xingyu/SHA256SUMS.txt'),''.join(f'{h}  {k}\n' for k,h in checks.items()))
    print('Verifying extracted files',flush=True)
    with zipfile.ZipFile(archive) as z:
        for path in policy_paths:
            assert z.read('Xingyu/'+path)==policy
            assert z.getinfo('Xingyu/'+path).external_attr & 2
        assert b'utf8 panel.py' in z.read('Xingyu/启动星屿助手.cmd')
        z.extractall(temp)
    folder=temp/'Xingyu'
    for k,h in checks.items():assert sha((folder/k).read_bytes())==h,k
    command=[str(folder/'runtime/python.exe'),'-B','-X','utf8','-c',smoke]
    # Smoke-test a benign edit only on the extracted, disposable copy.
    panel=folder/'vision/panel.py'
    panel.write_bytes(panel.read_bytes()+b'\n# local UI customization test\n')
    print('PASS policy files; testing editable source',flush=True)
    r=subprocess.run(command,cwd=folder/'vision',stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=100)
    print(r.stdout,flush=True)
    r.check_returncode()
    digest=hashlib.file_digest(archive.open('rb'),'sha256').hexdigest()
    target=out/archive.name
    assert not target.exists()
    archive.rename(target)
    target.with_suffix('.sha256').write_text(f'{digest}  {target.name}\n',encoding='utf8')
    target.with_suffix('.test.txt').write_text(f'{len(checks)} files verified\n{smoke}\n{r.stdout}exit {r.returncode}\n',encoding='utf8')
    print(target,target.stat().st_size,digest)
