# 10 PSCAD V5 操作卡：按问题选工具

以 Windows、PSCAD 5.0 系列为主。界面汉化或小版本可能改变菜单名称，用英文关键词在本机 F1 帮助核对。以下是 GUI 方法与工程经验；**不是所有功能都已由脚本自动化**。只需讲解时，挑与问题有关的卡片回答，不代替用户修改实例。

|你遇到的事|先看|
|---|---|
|每次只看故障后 10 ms，却得从零等一遍|01、02、13|
|改了 Rf 或旋钮，但每次结果一样|03、04、05、14|
|在大工程里来回找测点、画图、量波头|06–09|
|同时维护原保护、主动注入和无保护对照|10、11、15|
|很多距离和故障组合，要稳定导出|11–14，再读 [批量流程](../simulation/09-batch.md)|

## 01｜Snapshot：把稳态当作可复用的起跑线

```text
冷启   0 ── 充电 / 解锁 / 稳定 ─── 1.189 ─── 1.190 ───────── 1.200 ───── 1.210 s
                                  取基准     存快照           故障        结束
续跑                                          └── 10 ms ──────┴─ 10 ms ──┘
时长                                               Duration = 0.020 s
```

1. 在独立副本进入 **Project Settings → Runtime**。先选择 **Standard** 从零启动，`Duration of Run` 设到要验证的终点（例 1.21 s）。先看故障前 Udc、电流、能量和控制状态是否稳定。若 1.19 s 还在爬坡，延后故障或另选已稳定时刻，不能把“接近故障”当作稳态。
2. 在 **Timed Snapshot** 选单次保存（Single），填快照时刻 1.19 s 和专用文件名。标记模型版本、步长、运行点和参数。执行一遍，确认 `.snp` 的实际目录、时间戳、文件大小，归档到不会被清理临时目录影响的位置。保留这次冷启动波形。
3. 改 **Start-up Method → From Snapshot**，选刚存的文件。关闭本次不需要的 Timed Snapshot 写入，避免复写。`Duration of Run` 填**续跑长度** `1.21−1.19=0.02 s`，不要填 1.21 s。保持原时间逻辑时故障仍在 1.20 s。检查 Remove Time Offset 选项和实际导出的时间列，图上 0.010 s 可能对应绝对 1.200 s；有的结果第一点是 1.19002 s，不应强造 1.19 s 样本。
4. 同一工况冷启动与续跑按物理时刻对齐，比较故障前均值/纹波、动作序列、第一波峰和跳闸时刻。快照不是操作系统内存镜像；外部 Fortran 的自定义状态、文件句柄、定时器和首次初始化尤其要实测。保护复归、数据写出也要检查。
5. 换拓扑、线路、求解步长、元件存储布局、外部控制代码、工作点或故障前控制历程时，默认重建。只改故障后才起作用的开关参数也需抽查冷启动一致性。不把旧快照跨工程直接套用。工作台批跑仅支持单次冷启动，不能把此卡当成自动复用承诺。

## 02｜两种步长：先确认是“没有算到”还是“没有存到”

Runtime 的 **Solution Time Step** 是 EMTDC 求解间隔；**Channel Plot Step** 是送图、存盘间隔，应为前者整数倍。20 μs 表示每秒 50,000 次采样；若求解 20 μs、输出 100 μs，则每五步才输出一次，100 μs 脉冲可能只剩一个点。图窗放大不会补回样本。

研究波头先令两者相等，记录首个越阈点、峰值和时刻，再将两者一起减半复算代表工况。再单独改变输出步长检查抽样影响。阈值、去噪规则、时间窗和标幺基准要相同。50 kHz 采样不是“可以无误差观测 50 kHz”。短线路还需核对传播时延及线路模型的步长要求。

## 03｜Global Substitutions：用一个参数表管理整套工况

打开该工程的 **Global Substitutions** 编辑表，确认当前活动列/变量组。例：`Rf=200`、`CLR=0.15`、`Tline1=5`、`Tline2=395`。在元件字段引用 `$(Rf)`、`$(Tline1)`，单位在字段里统一给出一次。`Tf`、`Tsample`、波阻抗也可按需参数化，但同名变量不会自动绑定 Runtime 或其他元件。

验收：改一次数值并构建，核对两个线路日志和生成代码中对应的开关。把 `Tline1` 改成 20 km 时，若总长 400 km，另一段应改成 380 km。只改全局表、不改原来写死的字段不会生效。不要把编译时替换与运行时控制混为一谈。

## 04｜Parameter Grid：一次找到漏改的开关

**View → Panes → Parameter Grid**，在目标元件上右键 **View Parameter Grid**。以故障开关为例，先按实例名、模块路径和 ID 辨认 PG1、PG2、P2P1、P2P2，比对 ROn、关断电阻、初态和单位。若四个里一个仍是字面量，先定位那一行，输入一项试改并回读，再扩展多行。还可盘点图框、曲线或仿真任务。没有右键选项的对象不强行套用。禁止把未实例化的模板、旁路开关一起改掉。

## 05｜面板与图纸：能动的控件不一定是你改的那个

沿 `Control.id → Control.link → User.id → 译码 → 开关` 追踪。向面板加入控件可用 Ctrl 拖入对应控制元件。Selector 的 `position(3)` 是第三个位置，实际输出取决于 F3；Slider 的 `value(3.0)` 是数值。改图纸 `Value` 是改默认参数，不能代替活动面板。按 1→3→1 切换，记录支路状态和故障电流。脚本用法见 [控制接口](../simulation/pscad-api.md)。

## 06｜Bookmarks：让接手的人三次点击找到关键链路

在画布空白处右键 **Add Bookmark**，在 **View → Panes → Bookmarks** 中管理、命名并点击跳回。建议建“故障译码”“R1/R2 测量”“稳态基准”“保护出口”“MMC 解锁”几个书签。可在总览页用 Components → Bookmarks 放置跳转链接，双击链接跳转。书签是图纸导航，不是波形的时间游标。

## 07｜Smart Paste：不用重复搭测量元件

复制已有 **Output Channel**，粘到不同位置：原理图空白处会复制元件，已有 Graph 上会增加曲线，空白 Graph Frame 上会新建带曲线的图，Control Panel 上会创建仪表。也可按住 Ctrl 从输出通道拖到目标图；若本机改过快捷键，检查 Controls and Curve Creation 选项。复制模块到另一工程时检查 Paste Special → Paste Transfer、定义引用、图层和外部资源。复制标签后检查是否意外同名连接。

## 08｜Markers：用 X、O 量波头，不用截图估时间

选中 Graph Frame 后按 **M** 显示游标；在横轴点选大致位置再按 **X**、**O** 设置两点。也可用图的 Preferences → Show Markers 和时间轴菜单。把 X 放在故障动作边沿，O 放在规定阈值的首个到达点，读取 Δt，注意显示的是时间差还是倒数频率。按 **L** 锁定两游标间距，移动同宽窗口检查另一处，再按一次解锁。20 μs 采样下不要声称仅凭图窗获得 1 μs 精度。

## 09｜Copy Data to Clipboard：只复制最关心的 2 ms

在有曲线数据的图上右键 **Copy Data to Clipboard**：`All` 复制图中全部可用数据；`Visible Area` 取当前视野；`Between Markers` 只取两游标间数据（先显示游标）。例如 X=1.199 s、O=1.201 s。粘到表格后核对首末时刻、时间列和点间距。**Copy Graph 是图片/图对象，并非数值**。只看一段用剪贴板；要复算论文结果，保留原始索引和分片。

## 10｜Layers：切换对照试验前，先看什么还在求解

在 Layers 面板给相互替代的控制支路分组，例如 `FRT`、`Injection`、`Bypass`。标准状态：**Enabled** 参与编译；**Disabled** 排除编译和仿真，仍可选；**Invisible** 同样排除，且不可见、不可选。Invisible 不只是隐藏图形。单元件 Disable 与图层状态相互独立，还要看自定义配置与任务覆盖。切换前检查输出端是否悬空或有两个驱动；宜保留共用测量链。每套配置分别编译、存档并核对实际出口，不能只凭颜色下结论。

## 11｜Simulation Sets：管理几个独立工程

工作区 **Simulation Sets → 右键 New → 在新建集合右键 Include Project**，逐个加入所需项目，核对每个 Task 的运行时长、覆盖设置、图层、输出及外部进程。例：完整模型和简化模型可做两个任务。同一集合的任务可并行；Run All 时多个集合依次执行。受本机资源与许可限制，先消除固定文件名冲突，不运行未知前后置命令。这是 GUI 功能，不是脚本的并行开关。

## 12｜Multiple Run、仿真集、Python：用一个调度入口

|需要|优先选|检查|
|---|---|---|
|同一电路已有内部多次运行或顺序变量逻辑|Multiple Run 或既有运行配置|内部序号、参数表、每次复位及输出命名|
|几份独立模型一起运行|Simulation Sets|任务覆盖、资源竞争和各自输出目录|
|故障档位 × Rf × 距离，归档多通道|[Python 批量流程](../simulation/09-batch.md)|每个外部工况只对应一次 EMTDC 运行|

不要把内部多次运行和外部循环同时打开，否则总次数、输出序号和工况标签可能错位。

## 13｜PSOUT 和传统 OUT：先选下游工具

若要用配套工具整理多次运行，可保留 `.psout`。本包脚本要 **传统文本 OUT**：Runtime 的 Save Channels to Disk 选择对应选项并设输出前缀。`.inf/.infx` 是通道目录，`.out` 才是数值。`.psmx` 只作候选清单。重命名 PSOUT 不能转换格式；若用户只有 PSOUT，用可用的官方读取/导出工具，或经同意在副本重跑。大量通道先抽取必要量，检查写盘速度和容量，不能擅自加大步长牺牲波头。

## 14｜看生成的代码：当图纸说不清谁在控制谁

先确认本轮 `temp_folder`，查看 `Main.f` 和相关模块 `.f` 的变量读取、译码、控制逻辑调用顺序、开关分配；从本次 `.infx` 的 Analog `index`、`dim`、`name`、`unit` 找向量和模块实例。谱系应能从测量端追到输出列。若 `Ub1` 在 GUI 与脚本中不同，先查同名、方向、单位、分片和时间轴。**修改源工程或外部源，不改自动生成的 .f；下次构建会覆盖它。**

## 15｜Component Wizard：把验证过的算法封成模块

在副本画布空白处右键 **Component Wizard**，或 **View → Panes** 打开；选择定义类型和所属工程，先建小模块。例：`WaveSep` 输入正负极 U/I 与稳态基准，参数是阻抗和方向，输出正反行波。标明标量/数组、类型、单位、方向、初值与复位。创建定义和实例后，先喂零增量、已知阶跃和反向电流验证，再接入 R1/R2。多实例不得共用应独立的保持值。修改共享 Definition 前先列出所有受影响实例。

### 官方帮助入口（离线可用本机同名章节）

- [Runtime：步长与快照](https://pscad.com/webhelp-v502-ol/PSCAD/Application_Project_Options/Project_Settings/Runtime.htm) · [Parameter Grid](https://www.pscad.com/webhelp-v5-ol/PSCAD/The_Application_Environment/Parameter_Grid_Pane.htm) · [Bookmarks](https://www.pscad.com/webhelp-v5-ol/PSCAD/Features_and_Operations/Projects/Adding_Bookmarks.htm)
- [Smart Paste](https://www.pscad.com/webhelp-v5-ol/PSCAD/Features_and_Operations/Smart_Paste.htm) · [Drag and Drop](https://www.pscad.com/webhelp-v501-ol/PSCAD/Features_and_Operations/Drag_and_Drop.htm) · [Markers](https://www.pscad.com/webhelp-v5-ol/PSCAD/Online_Plotting_and_Control/Markers.htm) · [Graphs](https://www.pscad.com/webhelp-v5-ol/PSCAD/Online_Plotting_and_Control/Graphs.htm)
- [Layers](https://pscad.com/webhelp-v502-ol/PSCAD/The_Application_Environment/Layers_Pane/Advanced_Layering.htm) · [Simulation Sets](https://www.pscad.com/webhelp-v5-ol/PSCAD/Parallel_and_High_Performance_Computing/Simulation_Sets.htm) · [Component Wizard](https://pscad.com/webhelp-v502-ol/PSCAD/The_Application_Environment/Component_Wizard_Pane.htm) · [V5 输出格式与功能](https://www.pscad.com/software/pscad/v5-features)
