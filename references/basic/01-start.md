# 01 从工程图到仿真程序

## 第一次使用

把 ZIP 解压成一个 `pscad-model-workbench` 目录，里面直接是 SKILL.md、agents、scripts、assets、references。支持 Skills 的宿主将整个目录放入它的技能目录，例如 Windows Codex 的 `$HOME\.codex\skills\`，刷新技能列表或开新会话。若已有同名旧版，先将旧目录备份到技能搜索目录之外，再以完整新版替换，不要把两个版本的脚本混放。独立批量技能不是本版依赖。其他代理只要能读文件、执行本地命令，就让它先读 SKILL.md，再按链接逐关操作。仅能聊天的模型不能直接操纵 Windows 软件。

在解压后的技能根目录打开 PowerShell。Python 3.10+，先检查 `python --version` 和 `python -B -X utf8 scripts/check_skill.py`。若缺少依赖，在自己的虚拟环境按 [依赖清单](../../assets/requirements.txt) 安装，再重试。自测只用临时数据；不会连接、启动 PSCAD 或改变工程。若报告失败，先处理第一项错误。需要真实仿真时还须单独确认 PSCAD、编译器、工程库和匹配的自动化组件。

给代理的第一条练习指令：

> 使用 $pscad-model-workbench。先做离线自测。只读盘点我指定的工程，列出故障类型、触发时间、持续时间、过渡电阻、控制入口、输出位置与依赖，暂不运行。找不到的字段不要猜。

## 先建立心智图

```text
工作区 .pswx ──引用── 工程 .pscx + 自定义库 .pslx
                          │ 元件实例 + 模块定义 + 图纸 + 参数 + 资源
                          ↓ Build：生成代码、线路常数、编译、链接
外部 .f/.f90/.obj/.lib ─→ 临时目录中的 .exe
                          ↓ Run：EMTDC 按步进时间求解
  电压/电流 → 测量端 → 输出通道 PGB → 图窗 / .inf + .out
```

PSCAD 是建模界面，EMTDC 是求解器。工作区不是所有文件的容器。Main 是入口页，双击模块可进入下一层。Definition 类似模板，User 是摆放在画布上的实例；改模板可能同时改几十个桥臂。master 是内置库。普通信号线传数字，电气导线连接网络节点；电流表串联、电压表跨接，不能把信号线直接接高压母线。PGB 是记录点，曲线是查看器，只有曲线没有记录点不会产生数据。

|文件|用途与动作|
|---|---|
|.pswx / .pscx / .pslx|保留相对目录，优先开工作区，或在空工作区先载库后载项目|
|.f90、数据表、DLL、OBJ、LIB、线路参数|按资源和实际路径逐个收集，二进制要核对编译器/位数；不要只复制 pscx|
|.snp|快照有初始状态和时间，修改拓扑、存储布局后优先冷启动重建|
|.gf46 等|依编译器生成的临时目录，名称不是固定约定。先查 Project.temp_folder|
|.inf / .infx、分片 .out、.psout|传统索引与文本波形或新格式；脚本只读传统格式。psout 不能改扩展名冒充 out|
|.bakx、.psmx|不要当主工程；保留原件；派生缓存不代替可编辑源|

## Windows 环境检查

以下 PowerShell 命令先进入解压后的技能目录。`$S` 固定指向技能根；`$P` 指向用户明确指定的磁盘工程。

```powershell
$S = (Get-Location).Path
$P = 'D:\cases\source\Demo.pscx'
Test-Path -LiteralPath $P
Get-Command python
python -X utf8 -c "import sys; print(sys.executable,sys.version)"
python -X utf8 -c "import mhi.pscad as m;print(m.VERSION);print(m.versions());print(m.fortran_versions())"
python -X utf8 -c "import lxml,numpy,matplotlib,openpyxl;print('offline ready')"
python -X utf8 "$S/scripts/selftest.py"
python -X utf8 "$S/scripts/batch_selftest.py"
```

测试参考为 PSCAD 5.0.0、mhi.pscad 2.3.1。不同版本先用 `help()` 或 `inspect.signature()` 核对接口。不要混用 PSCAD 4 的 mhrc.automation。若某个检测 API 不存在，去 GUI 查看版本和编译器，不等于没安装。只做离线练习可用 Python 3.10+ 虚拟环境，获准后 `python -m pip install -r assets/requirements.txt`。联机需使用装有适配版 mhi.pscad 的同一解释器，核对 `python -m pip show mhi.pscad`；优先随本机 PSCAD 配套安装的 Automation Library。不要私自升级全局环境。

启动 PSCAD 5，确认许可证可用、编译器选项匹配库、目录可写、磁盘余量足、没有阻塞对话框。多实例要分清端口。先在专用空工作区打开已知可运行的小例子，确认 Build 和 Run。若小例子也失败，先处理环境，不动目标控制器。界面语言会不同，按功能找 Workspace、Projects、Definitions、Main、Project Settings、Build Messages、Runtime Messages。没有 GUI 权限可走已有受控实例或只做离线。

## 先把问题写成验收条件

例如“接地时还有多少功率”：指定哪一极、故障阻值与位置、何时投入/清除、送端还是受端、直流还是交流、分母是额定还是故障前、统计窗口、恢复判据。文献复现要先列论文图表、标幺基值、拓扑差异及可验证指标；不把论文数值直接当成本模型结果。只要求改参数时，不顺手改控制器。
