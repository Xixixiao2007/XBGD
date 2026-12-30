"""Offline portable installer. Runs from the verified staging copy, never the live app."""
from pathlib import Path, PureWindowsPath
import ctypes, hashlib, os, re, shutil, subprocess, sys, time

SUMS='SHA256SUMS.txt'
CMD='启动星屿助手.cmd'
PYTHON='runtime/python.exe'
FORMAT=r'[0-9]{8}-[0-9]{6}'
REQUIRED={'VERSION.txt',PYTHON,CMD,'vision/panel.py','vision/updater.py'}
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def manifest(root):
    entries={}
    seen=set()
    if (root/SUMS).resolve()!=root/SUMS:raise ValueError('清单路径异常')
    for line in (root/SUMS).read_text('utf8').splitlines():
        sha,sep,name=line.partition('  ')
        key=name.casefold()
        if (not sep or not re.fullmatch('[0-9a-f]{64}',sha) or '\\' in name or ':' in name
            or any(p in ('','.','..') or p.endswith((' ','.')) or PureWindowsPath(p).is_reserved()
                   for p in name.split('/'))
            or key in seen or key in (SUMS.lower(),'next.txt','update-check.off')
            or key.startswith('vision/logs/') or key.endswith(('.db','.sqlite','.sqlite3','.log','.db-wal','.db-shm','.db-journal'))
            or (root/name).resolve()!=root/name):
            raise ValueError('清单路径异常：'+name)
        entries[name]=sha
        seen.add(key)
    if not REQUIRED<=entries.keys():raise ValueError('程序清单不完整')
    return entries

def version(path):
    v=(path/'VERSION.txt').read_text('utf8').strip()
    if not re.fullmatch(FORMAT,v):raise ValueError('版本号异常')
    return v

def validate(root,folder,expected):
    if version(folder)!=expected or expected<=version(root) or (root/'NEXT.txt').exists():
        raise ValueError('更新版本不符或已有旧版跳转，请从最新目录更新')
    old,new=manifest(root),manifest(folder)
    if 'vision/update_install.py' not in new:raise ValueError('新版缺少安装模块')
    # A file not listed in the old manifest belongs to the user.
    for name in old.keys()|new.keys():
        src=root/name
        if src.resolve()!=src or (name in new and digest(folder/name)!=new[name]):
            raise ValueError('新版校验异常：'+name)
        if src.exists() and (name not in old or digest(src)!=old[name]):
            raise ValueError('原文件有本地修改，未覆盖：'+name)
    return old,new

def replace_files(root,folder,expected,finish):
    """Back up only changed program files until startup validation succeeds."""
    old,new=validate(root,folder,expected)
    backup=folder.parent/'rollback'
    backup.mkdir()
    moved=[]
    created=[]
    try:
        for name in sorted(old.keys()|new.keys())+[SUMS]:
            dest=root/name
            if name in new and new[name]==old.get(name) and dest.is_file():continue
            if dest.exists():
                saved=backup/name
                saved.parent.mkdir(parents=True,exist_ok=True)
                dest.replace(saved)
                moved.append((dest,saved))
            if name in new or name==SUMS:
                dest.parent.mkdir(parents=True,exist_ok=True)
                with dest.open('xb') as out:
                    created.append(dest)
                    with (folder/name).open('rb') as src:shutil.copyfileobj(src,out)
                if name in new and digest(dest)!=new[name]:raise ValueError('写入校验失败：'+name)
        finish(root)
    except Exception:
        for dest in reversed(created):dest.unlink(missing_ok=True)
        for dest,saved in reversed(moved):saved.replace(dest)
        shutil.rmtree(backup)
        raise
    # Backup stays in the private staging directory until the helper exits.

def wait_for(pid):
    from ctypes import wintypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=kernel.OpenProcess(0x100000,False,int(pid))
    if not handle:
        if ctypes.get_last_error()==87:return  # process has already exited
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if kernel.WaitForSingleObject(handle,60000)!=0:raise TimeoutError('程序仍在运行')
    finally:kernel.CloseHandle(handle)

def restart(root):
    cmd=[str(root/PYTHON),'-B','-X','utf8']
    # Exercise the real UI imports and initialization, but never the user's database.
    smoke="from panel import *; app=QApplication([]); p=Panel(':memory:'); p.close()"
    subprocess.run(cmd+['-c',smoke],cwd=root/'vision',check=True,timeout=75,creationflags=FLAGS)
    subprocess.Popen(cmd+['panel.py'],cwd=root/'vision',creationflags=FLAGS)

def checked_stage(root,folder):
    stage=folder.parent
    if (not re.fullmatch(r'\.xingyu-[a-z0-9_]{8,}',stage.name) or folder.name!='Xingyu'
        or root.parent!=stage.parent or root==stage or folder.resolve()!=folder
        or (stage/'owner.txt').read_text('utf8')!=str(root)):
        raise ValueError('更新暂存目录不匹配')
    return stage


def predecessor(root):
    """Only a unique direct link created by the previous side-by-side updater."""
    if not re.fullmatch('Xingyu-'+FORMAT,root.name):return None
    links=[]
    for old in root.parent.iterdir():
        if old==root or not re.fullmatch(r'Xingyu(?:-'+FORMAT+')?',old.name):continue
        marker=old/'NEXT.txt'
        if not marker.is_file() or marker.resolve()!=marker:continue
        if 'Xingyu-'+marker.read_text('ascii').strip()!=root.name:continue
        if (old/SUMS).is_file() and version(old)<version(root):
            links.append(old)
    if len(links)==1:return links[0]

def retire(root,old):
    """After consent, retire an untouched legacy package, never its data or extras."""
    if predecessor(root)!=old:raise ValueError('旧版指向已更改')
    previous,current=manifest(old),manifest(root)
    if not previous.keys()<=current.keys():raise ValueError('旧版含额外组件，请手动核对')
    for name,sha in previous.items():
        if digest(old/name)!=sha or digest(root/name)!=current[name]:
            raise ValueError('旧版或新版包含本地修改：'+name)
    # Retain a tiny shortcut in the previous location. No wildcards or directory
    # removal in the old installation; only move verified files to private temp.
    import tempfile
    temp=Path(tempfile.mkdtemp(prefix='.xingyu-legacy-',dir=root.parent))
    moved=[]
    try:
        for name in [*previous,SUMS,'NEXT.txt']:
            dst=temp/name
            dst.parent.mkdir(parents=True,exist_ok=True)
            (old/name).replace(dst)
            moved.append(name)
        with (old/CMD).open('x',encoding='ascii') as f:
            f.write('@echo off\ncd /d "%~dp0..\\'+root.name+'\\vision" || exit /b 1\n'
                    '"..\\runtime\\python.exe" -B -X utf8 panel.py\n')
    except Exception:
        for name in reversed(moved):(temp/name).replace(old/name)
        shutil.rmtree(temp)
        raise
    shutil.rmtree(temp)

def main(action,install,pid,expected):
    root=Path(install).resolve(strict=True)
    folder=Path(__file__).resolve().parents[1]
    stage=checked_stage(root,folder)
    if action=='--clean':
        # Executed by the installed interpreter once the staged runtime unlocks.
        wait_for(pid)
        for attempt in range(6):
            try:
                shutil.rmtree(stage)
                return
            except OSError:
                if attempt==5:raise
                time.sleep(1)
    if action!='--apply':raise ValueError('未知操作')
    cleanup=True
    try:
        wait_for(pid)
        replace_files(root,folder,expected,restart)
    except Exception as exc:
        cleanup=not (stage/'rollback').exists()
        msg=('未切换版本，请从原入口重试。' if cleanup else '回退未完成，请保留恢复文件：'+str(stage/'rollback'))
        ctypes.windll.user32.MessageBoxW(None,msg+'\n'+str(exc),'星屿手记 · 更新未完成',0x10)
    finally:
        if cleanup:
            subprocess.Popen([str(root/PYTHON),'-B','-X','utf8',str(Path(__file__).resolve()),
                              '--clean',str(root),str(os.getpid()),expected],cwd=root,creationflags=FLAGS)

if __name__=='__main__':main(*sys.argv[1:])
