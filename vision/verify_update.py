"""Run without accessing a real account, live game or network."""
from pathlib import Path
import hashlib,io,sqlite3,tempfile,threading,zipfile,time
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QMessageBox
import updater as u
import update_install as ins
from panel import Panel,style

old='20261229-010101'
new='20261230-112233'

def bundle(extra='',version=new):
    raw=io.BytesIO()
    with zipfile.ZipFile(raw,'w') as z:
        entries={p:version if p=='VERSION.txt' else 'test' for p in u.ENTRY if p!=ins.SUMS}
        entries[ins.SUMS]=''.join(hashlib.sha256(v.encode()).hexdigest()+'  '+p+'\n' for p,v in entries.items())
        for p,content in entries.items():z.writestr('Xingyu/'+p,content)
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

def installed(parent):
    with zipfile.ZipFile(io.BytesIO(bundle(version=old))) as z:z.extractall(parent)
    root=(parent/'Xingyu').resolve()
    db=root/u.DB
    db.parent.mkdir(parents=True)
    source=sqlite3.connect(db)
    source.execute('CREATE TABLE demo(n TEXT)');source.execute("INSERT INTO demo VALUES ('sample')");source.commit()
    source.close()
    (root/u.OFF).touch()
    (root/'notes.txt').write_text('mine')
    return root

with tempfile.TemporaryDirectory() as td:
    root=installed(Path(td))
    db_hash=ins.digest(root/u.DB)
    stage=root.parent/'.xingyu-test1234';stage.mkdir()
    folder=fetch(test,stage)
    obsolete='vision/obsolete.py'
    (root/obsolete).write_text('old')
    with (root/ins.SUMS).open('a',encoding='utf8') as f:
        f.write(ins.digest(root/obsolete)+'  '+obsolete+'\n')
    (root/'vision/panel.py').write_text('edited')
    rejected(lambda:ins.validate(root,folder,new))
    (root/'vision/panel.py').write_text('test')
    with patch.object(u.subprocess,'Popen') as popen:
        u.activate(root,folder,new)
        assert '--apply' in popen.call_args.args[0]
    assert ins.checked_stage(root,folder)==stage
    rejected(lambda:ins.checked_stage(root,root))
    def fail(path):raise OSError('startup failure')
    rejected(lambda:ins.replace_files(root,folder,new,fail))
    assert u.version_of(root)==old and (root/obsolete).read_text()=='old'
    ins.replace_files(root,folder,new,lambda path:None)
    assert u.version_of(root)==new and not (root/obsolete).exists()
    assert not (root/u.NEXT).exists() and not u.destination(root,new).exists()
    assert (root/u.OFF).exists() and ins.digest(root/u.DB)==db_hash and (root/'notes.txt').read_text()=='mine'
    for name in (u.DB,'../escape','runtime/../../bad','NEXT.txt'):
        (root/ins.SUMS).write_text('0'*64+'  '+name)
        rejected(lambda:ins.manifest(root))
    print('PASS original path, conflict refusal, startup rollback, obsolete program removed, DB and preferences preserved')
with tempfile.TemporaryDirectory() as td:
    root=installed(Path(td))
    stage=root.parent/'stage';stage.mkdir()
    dest=u.destination(root,new)
    fetch(test,stage).rename(dest)
    assert not ins.predecessor(dest)
    (root/u.NEXT).write_text(new)
    with patch.object(u,'launch') as launch:
        assert u.redirect(root/'..'/root.name) and launch.call_args.args[0]==dest
    assert ins.predecessor(dest)==root
    (root/'vision/panel.py').write_text('edited')
    rejected(lambda:ins.retire(dest,root))
    (root/'vision/panel.py').write_text('test')
    ins.retire(dest,root)
    assert not (root/ins.PYTHON).exists() and (root/u.DB).exists() and (root/'notes.txt').is_file()
    assert dest.name in (root/ins.CMD).read_text() and not ins.predecessor(dest)
    print('PASS legacy migration, shortcut retained, no old runtime')
with tempfile.TemporaryDirectory() as td,patch.object(u,'ROOT',installed(Path(td))),patch.object(u,'VERSION',old):
    app=QApplication([]);app.setStyleSheet(style)
    p=Panel(':memory:');p.timer.stop();p.stop()
    upd=p.updates
    upd.configure(True)
    upd.configure(False);upd.start()
    assert not upd.busy and (u.ROOT/u.OFF).exists()
    upd.configure(True)
    with patch.object(u,'latest',return_value=u.parse_release(meta,old)):
        upd.start();wait()
        assert upd.button.text()=='更新可用'
    with patch.object(QMessageBox,'question',side_effect=[QMessageBox.Yes,QMessageBox.No]),patch.object(u,'request',return_value=io.BytesIO(test)):
        upd.clicked();wait()
        assert QMessageBox.question.call_count==2 and not list(u.ROOT.parent.glob(".xingyu-*"))
    assert not upd.found and not p.db.db.total_changes
    with patch.object(u,'latest',side_effect=OSError()):
        upd.check(True);wait()
        assert upd.button.isEnabled() and '失败' in p.status.text()
    p.close()
print('PASS automatic check, opt-out, manual download, cancellation, offline fallback')
