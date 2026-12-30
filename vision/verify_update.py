"""Run without accessing a real account, live game or network."""
from pathlib import Path
import hashlib,io,sqlite3,tempfile,threading,zipfile,time
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QMessageBox
import updater as u
from panel import Panel,style

old='20261229-010101'
new='20261230-112233'

def bundle(extra='',version=new):
    raw=io.BytesIO()
    with zipfile.ZipFile(raw,'w') as z:
        for p in u.ENTRY:z.writestr('Xingyu/'+p,version if p=='VERSION.txt' else 'test')
        if extra:z.writestr(extra,'test')
    return raw.getvalue()

def release(data):
    name='Xingyu-'+new+'-Win64.zip'
    url=u.SITE+'/download/v'+new+'/'+name
    asset=dict(name=name,state='uploaded',size=len(data),digest='sha256:'+hashlib.sha256(data).hexdigest(),browser_download_url=url)
    return dict(tag_name='v'+new,assets=[asset],draft=False,prerelease=False)

def rejected(fn):
    try:fn()
    except (ValueError,OSError,zipfile.BadZipFile):return
    raise AssertionError('expected refusal')

def fetch(data,base,metadata=None):
    with patch.object(u,'request',return_value=io.BytesIO(data)):
        return u.prepare(u.parse_release(metadata or release(data),old),base,lambda amount:None,threading.Event())

def wait():
    deadline=time.monotonic()+6
    while p.updates.busy:
        app.processEvents();time.sleep(.03)
        assert time.monotonic()<deadline

test=bundle()
meta=release(test)
assert u.parse_release(meta,new) is None
assert u.parse_release(meta,'20270101-000000') is None
assert not u.parse_release(dict(meta,prerelease=True),old)
assert not u.parse_release(dict(meta,draft=True),old)
for bad in [dict(digest=None),dict(browser_download_url='http://localhost/'),dict(size=u.MAX_SIZE+1)]:
    rejected(lambda:u.parse_release(dict(meta,assets=[dict(meta['assets'][0],**bad)]),old))
rejected(lambda:u.GitHubOnly().redirect_request(None,None,302,None,None,'https://evil.invalid/'))
for data in (test[:-1],test[:-1]+b'X'):
    with tempfile.TemporaryDirectory() as td:
        rejected(lambda:fetch(data,Path(td),meta))
for data in (bundle('Xingyu/../escape'),bundle('Xingyu/C:/tmp'),bundle('Xingyu/vision/local/assistant.db'),
             bundle('Xingyu/vision/Panel.py'),bundle('Xingyu/CON'),bundle(version=old)):
    with tempfile.TemporaryDirectory() as td:
        rejected(lambda:fetch(data,Path(td)))
print('PASS versions, draft, redirect, SHA256, size, archive path, duplicate and DB checks')

with tempfile.TemporaryDirectory() as td:
    root=Path(td)/'Xingyu';root.mkdir()
    (root/'VERSION.txt').write_text(old)
    source=sqlite3.connect(':memory:')
    source.execute('CREATE TABLE demo(n TEXT)');source.execute("INSERT INTO demo VALUES ('sample')");source.commit()
    stage=Path(td)/'stage';stage.mkdir()
    folder=fetch(test,stage)
    target=u.destination(root,new);target.mkdir()
    rejected(lambda:u.activate(root,folder,new,source))
    target.rmdir()
    with patch.object(u,'launch',side_effect=OSError('test')):
        rejected(lambda:u.activate(root,folder,new,source))
    assert not (root/u.NEXT).exists() and not target.exists()
    with patch.object(u,'launch') as start:
        assert u.activate(root,folder,new,source)==target and start.call_count==1
        assert u.redirect(root) and start.call_count==2
        # The CI temp directory may be an 8.3 alias. Exercise the same
        # normalization boundary even on volumes without short names.
        alias=root/'..'/root.name
        assert u.redirect(alias) and start.call_count==3
        assert start.call_args.args[0]==target.resolve()
        marker=root/u.NEXT
        marker.write_text(old)
        assert not u.redirect(alias) and start.call_count==3
        marker.write_text(new)
    with sqlite3.connect(target/u.DB) as db:assert db.execute('select * from demo').fetchone()==('sample',)
    db.close();source.close()
    assert u.version_of(root)==old
    (root/u.NEXT).write_text('../escape')
    assert not u.redirect(root)
    print('PASS migration, conflict protection, rollback on launch error, old shortcut')
with tempfile.TemporaryDirectory() as td,patch.object(u,'ROOT',Path(td)),patch.object(u,'VERSION',old):
    app=QApplication([]);app.setStyleSheet(style)
    p=Panel(':memory:');p.timer.stop();p.stop()
    upd=p.updates
    upd.configure(False);upd.start()
    assert not upd.busy and (Path(td)/u.OFF).exists()
    upd.configure(True)
    with patch.object(u,'latest',return_value=u.parse_release(meta,old)):
        upd.start();wait()
        assert upd.button.text()=='更新可用'
    with patch.object(QMessageBox,'question',side_effect=[QMessageBox.Yes,QMessageBox.No]),patch.object(u,'request',return_value=io.BytesIO(test)):
        upd.clicked();wait()
    assert not upd.found and not p.db.db.total_changes
    with patch.object(u,'latest',side_effect=OSError()):
        upd.check(True);wait()
        assert upd.button.isEnabled() and '失败' in p.status.text()
    p.close()
print('PASS automatic check, opt-out, manual download, cancellation, offline fallback')

