"""GitHub stable release update for the portable build. No telemetry or credentials."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
import hashlib, json, re, os, subprocess, tempfile, threading, zipfile
from queue import SimpleQueue
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QMessageBox
from ba_theme import Action
import update_install as installer

REPO='Xixixiao2007/XBGD'
API=f'https://api.github.com/repos/{REPO}/releases/latest'
SITE=f'https://github.com/{REPO}/releases'
ROOT=Path(__file__).resolve().parent.parent
FORMAT=r'[0-9]{8}-[0-9]{6}'
MAX_SIZE=700*1024*1024
ARCHIVE_PREFIX='Xingyu/'
DB='vision/local/assistant.db'
NEXT='NEXT.txt'
OFF='update-check.off'
ENTRY=(*sorted(installer.REQUIRED),'vision/update_install.py',installer.SUMS)
ALLOWED={'api.github.com','github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'}

def version_of(root):
    path=root/'VERSION.txt'
    s=path.read_text('utf8').strip() if path.is_file() else ''
    return s if re.fullmatch(FORMAT,s) else ''

VERSION=version_of(ROOT)

@dataclass(frozen=True)
class Release:
    version: str
    url: str
    digest: str
    size: int

def parse_release(data,current):
    tag=data['tag_name']
    if data['draft'] or data['prerelease']:return None
    if not re.fullmatch('v'+FORMAT,tag):raise ValueError('版本号格式不符')
    version=tag[1:]
    if current and version<=current:return None
    name=f'Xingyu-{version}-Win64.zip'
    url=f'{SITE}/download/{tag}/{name}'
    for asset in data['assets']:
        if asset['name']!=name:continue
        if asset['state']!='uploaded' or asset['browser_download_url']!=url:break
        if not re.fullmatch(r'sha256:[0-9a-f]{64}',asset.get('digest') or ''):break
        if not 0<asset['size']<=MAX_SIZE:break
        return Release(version,url,asset['digest'][7:],asset['size'])
    raise ValueError('正式版附件或 GitHub 校验值不可用')

class GitHubOnly(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        dest=urlsplit(newurl)
        if dest.scheme!='https' or dest.netloc not in ALLOWED:
            raise ValueError('拒绝非 GitHub 下载地址')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def request(url):
    return build_opener(GitHubOnly()).open(Request(url,headers={
        'User-Agent':'Xingyu-Windows-Updater','Accept':'application/vnd.github+json' if url==API else 'application/octet-stream'
    }),timeout=20)

def latest(current):
    try:
        with request(API) as r:return parse_release(json.loads(r.read(2**20)),current)
    except HTTPError as e:
        if e.code==404:return None
        raise

def unpack(archive,dest,version):
    with zipfile.ZipFile(archive) as z:
        seen=set()
        infos=z.infolist()
        if len(infos)>15000 or sum(i.file_size for i in infos)>2_500_000_000:
            raise ValueError('压缩包大小异常')
        for info in infos:
            n=info.filename
            rel=n.removeprefix(ARCHIVE_PREFIX)
            if (n==rel or not rel or '\\' in rel or ':' in rel or info.is_dir()
                    or any(p in ('','.','..') or p.endswith((' ','.')) or PureWindowsPath(p).is_reserved()
                           for p in rel.split('/'))
                    or rel.casefold() in seen or rel.casefold() in (DB,NEXT.lower(),OFF)
                    or (info.external_attr>>16)&0o170000==0o120000):
                raise ValueError('压缩包路径异常')
            seen.add(rel.casefold())
        for item in ENTRY:
            if item.casefold() not in seen:raise ValueError('更新缺少启动文件')
        if z.read('Xingyu/VERSION.txt').decode().strip()!=version:raise ValueError('版本号不一致')
        z.extractall(dest)
    return dest/'Xingyu'

def prepare(release,stage,progress,cancel):
    archive=stage/'download.zip'
    h=hashlib.sha256()
    total=0
    with request(release.url) as src,archive.open('xb') as out:
        while block:=src.read(256*1024):
            if cancel.is_set():raise InterruptedError()
            total+=len(block)
            if total>release.size:raise ValueError('附件长度异常')
            h.update(block);out.write(block);progress(total*100//release.size)
    if total!=release.size or h.hexdigest()!=release.digest:
        raise ValueError('下载不完整或 SHA256 不符')
    progress(101)
    result=unpack(archive,stage,release.version)
    archive.unlink()
    return result

def destination(root,version):
    if not re.fullmatch(FORMAT,version):raise ValueError('版本号格式不符')
    return root.parent/('Xingyu-'+version)

def launch(folder):
    subprocess.Popen([str(folder/'runtime/python.exe'),'-B','-X','utf8',str(folder/'vision/panel.py')],
                     cwd=folder/'vision',creationflags=subprocess.CREATE_NO_WINDOW)

def redirect(root=ROOT):
    """Old shortcuts follow only locally installed, strictly newer sibling versions."""
    try:
        # Resolve the installation root once, before deriving sibling paths.
        # A Windows TEMP path may contain an 8.3 user directory alias.
        root=root.resolve(strict=True)
        current=root
        while version_of(current) and (current/NEXT).is_file():
            v=(current/NEXT).read_text('ascii').strip()
            if v<=version_of(current):break
            candidate=destination(current,v)
            if candidate.resolve()!=candidate or version_of(candidate)!=v:break
            if not all((candidate/f).is_file() for f in ENTRY):break
            current=candidate
        if current!=root:
            launch(current)
            return True
    except (OSError,ValueError):
        pass
    return False

def activate(root,folder,version):
    root=root.resolve(strict=True)
    folder=folder.resolve(strict=True)
    stage=folder.parent
    if stage.parent!=root.parent or stage==root:raise ValueError('暂存路径异常')
    with (stage/'owner.txt').open('x',encoding='utf8') as f:f.write(str(root))
    installer.checked_stage(root,folder)
    if version_of(root)>=version or version_of(folder)!=version or (root/NEXT).exists():
        raise ValueError('版本不匹配')
    subprocess.Popen([str(folder/installer.PYTHON),'-B','-X','utf8',str(folder/'vision/update_install.py'),
                      '--apply',str(root),str(os.getpid()),version],
                     cwd=folder,creationflags=installer.FLAGS)

class Updates(QObject):
    """The worker owns network I/O. Confirmation stays on the Qt thread."""
    def __init__(self,panel):
        super().__init__(panel)
        self.panel=panel
        self.current=VERSION
        self.button=Action('检查更新')
        self.button.setToolTip('当前版本：'+(VERSION or '源码版，仅查看发行版'))
        self.button.clicked.connect(self.clicked)
        self.events=SimpleQueue()
        self.cancel=threading.Event()
        self.busy=False
        self.found=None
        self.timer=QTimer(self,interval=150)
        self.timer.timeout.connect(self.poll)

    def configure(self,enabled):
        if not VERSION:return
        try:
            flag=ROOT/OFF
            if enabled:flag.unlink(missing_ok=True)
            else:flag.touch()
        except OSError:self.panel.status.setText('无法保存更新偏好，请检查文件夹写入权限')

    def start(self):
        if not VERSION:return
        try:
            old=installer.predecessor(ROOT)
            if old:
                msg=(f'旧更新器留下了程序副本：{old}\n'
                     '清理已核对的旧程序文件？保留原档案、个人文件和启动入口。')
                if QMessageBox.question(self.panel,'清理旧版本体',msg,
                                        QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
                    installer.retire(ROOT,old)
                    self.panel.status.setText('已清理旧版本体，个人文件与原启动入口保留')
        except (OSError,ValueError) as exc:
            self.panel.status.setText('未清理旧版本体：'+str(exc))
        if not (ROOT/OFF).exists():self.check(False)

    def clicked(self):
        if self.busy:return
        if not self.found:
            self.check(True)
            return
        update=self.found
        if not self.current:
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            QDesktopServices.openUrl(QUrl(SITE+'/latest'))
            return
        if (ROOT/NEXT).exists():
            QMessageBox.warning(self.panel,'更新','请从最新安装目录更新。')
            return
        msg=(f'{VERSION}  →  {update.version}   ·   {update.size/1048576:.1f} MB\n'
             '从 GitHub 下载并校验。确认重启后在原目录更新。\n'
             '保留个人档案，不保留旧版本体。本地修改冲突时中止。')
        if QMessageBox.question(self.panel,'下载新版',msg)!=QMessageBox.Yes:return
        self.run(True)

    def check(self,manual):
        if self.busy:return
        self.manual=manual
        self.run(False)

    def run(self,installing):
        self.busy=True
        self.button.setEnabled(False)
        self.button.setText('下载中' if installing else '检查中')
        self.timer.start()
        def worker():
            stage=None
            try:
                if not installing:
                    self.events.put(('latest',latest(self.current)))
                    return
                stage=tempfile.TemporaryDirectory(dir=ROOT.parent,prefix='.xingyu-',delete=False)
                folder=prepare(self.found,Path(stage.name),lambda p:self.events.put(('progress',p)),self.cancel)
                installer.validate(ROOT,folder,self.found.version)
                if not self.cancel.is_set():
                    self.events.put(('ready',(stage,folder)))
                    stage=None
            except Exception as exc:
                self.events.put(('error',str(exc)[:160]))
            finally:
                if stage:stage.cleanup()
        threading.Thread(target=worker,daemon=True).start()

    def poll(self):
        while not self.events.empty():
            kind,value=self.events.get_nowait()
            if kind=='progress':
                self.button.setText('解压中' if value>100 else f'下载 {value}%')
                continue
            self.busy=False;self.timer.stop()
            self.button.setEnabled(True)
            self.button.setText('检查更新')
            if kind=='latest':
                self.found=value
                if value:
                    self.button.setText('更新可用' if VERSION else '查看发行版')
                    self.button.setToolTip('GitHub · '+value.version)
                    self.panel.status.setText(f'发现新版 {value.version}，点击顶部按钮即可查看')
                    if self.manual:self.clicked()
                elif self.manual:self.panel.status.setText('GitHub 暂无更新的正式版本')
            elif kind=='ready':
                stage,folder=value
                try:
                    msg='校验通过。停止采集，在原目录替换程序并重启？\n保留个人档案，启动自测通过后清理旧程序。'
                    if QMessageBox.question(self.panel,'安装并重启',msg)==QMessageBox.Yes:
                        self.panel.stop()
                        activate(ROOT,folder,self.found.version)
                        stage=None  # the installer now owns the staging directory
                        self.panel.close()
                except Exception as exc:
                    QMessageBox.warning(self.panel,'安装未完成',str(exc))
                finally:
                    if stage:stage.cleanup()
                    self.found=None
            else:
                self.found=None
                self.panel.status.setText('更新失败，仍可使用当前版。点击检查更新重试。')
                self.button.setToolTip('更新失败：'+value)
            return

    def stop(self):
        self.timer.stop()
        self.cancel.set()
        while not self.events.empty():
            kind,value=self.events.get_nowait()
            if kind=='ready':value[0].cleanup()
