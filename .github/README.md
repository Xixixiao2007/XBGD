# 星屿手记 · XBGD

星布谷地 Windows x64 只读叠加助手。只捕获你选择的游戏窗口，在本机识别画面，不代替玩家操作。

[下载免安装版](https://github.com/Xixixiao2007/XBGD/releases/latest) · [查看 HTML 说明书源码](../星屿手记说明书.html)

下载发行版中名为 **Xingyu-…-Win64.zip** 的附件，全部解压后双击 **启动星屿助手.cmd**。GitHub 自动生成的 Source code 不带 Python 运行环境。历史用户请先备份自己电脑上的数据库。

### 自动更新

免安装版默认在启动后检查本仓库的 GitHub 正式版，也可以在顶部关闭「启动检查」或手动检查。确认后自动下载并按 GitHub 附件大小、SHA256 和版本校验，确认重启后在原目录替换清单内的程序文件，保留档案和个人文件。启动自测成功后清理旧程序，不再保留每版副本；替换或自测失败尝试回退。旧更新器首次升级到此版仍会建立独立目录，若检测到唯一指向当前版本的旧安装，新版会询问是否清理已校验的旧程序并保留旧入口。源码版不会覆盖本地代码。

### 游戏内提示

- **星订单**：绿框有成品，蓝框可做，橙框待掌握，红框缺料，灰框需核对。详细模式在订单内显示配方，每单独立判断。
- **建造**：顶部居中显示识别结果，底栏名称统一高度，选中项黄色标记。
- **植物**：进入植物分类，滚到花卉。可选配对最多、高阶优先、同色扩繁；青蓝标记推荐亲本，选中花株可优先分析。单行和展开多行都能读，同一次建造跨页记住花株和花苞。黄底大字是目标花，可锁定配对，种完一边仍提醒补种。缓存需核对，组数不是产量。
- **烹饪**：探索配方、同色食材候选、厨具核对；另有星订单、背包核对、好友赠礼与杂交查询。
- **快捷键**：游戏前台 Ctrl+Alt+J 隐藏或显示，Ctrl+Alt+D 切换详细。助手窗口内的光效可以关闭。

### 从源码运行

Windows x64，Python 3.12。使用 PowerShell 在仓库根目录运行：

```powershell
py -3.12 -m venv vision\.venv
vision\.venv\Scripts\python.exe -m pip install -r vision\requirements-v1.txt
vision\.venv\Scripts\python.exe -X utf8 vision\verify_plants.py
vision\.venv\Scripts\python.exe -X utf8 vision\verify_update.py
vision\.venv\Scripts\python.exe -X utf8 vision\verify_orders.py
.\启动星屿助手.cmd
```

使用原版 Python.org Windows x64 安装和锁定依赖后，在仓库根目录运行 `vision\.venv\Scripts\python.exe -X utf8 release.py` 生成免安装版并执行解压自测。仓库只包含运行所需的公共识别资源，不含开发用游戏截图或个人档案。请勿提交运行后的 vision/local、日志或个人信息。

### 界面与资料

按 [BA Frontend Style v3.4.0](https://github.com/Tommhy0/ba-frontend-style/tree/b9b415879c2cf20572f0964ad2b4ceec3a1f0009) 适配 Qt Widgets。标题采用该仓库的本地生成器，原生光效库由同版本 assets/BA-ClickFX-Portable 用 VS 2022 x64 Release 编译（BAFX_SHARED=ON，BAFX_D3D11=OFF，BAFX_OPENGL=OFF，CMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded）。[相关许可](../vision/ba-notices.txt)。

非官方项目。公共识别资料和配方参考 [planet_wiki](https://github.com/jesongit/planet_wiki)、[星布谷地 BWIKI](https://wiki.biligame.com/xbgd/杂交)、[鲜花培育](https://bugu.nsun200512.cc/flowers)，[OCR 模型说明](../vision/models/README.md)。资料为本地快照，实际游戏规则和识别结果请自行核对。
