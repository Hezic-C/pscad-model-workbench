# 02 不猜 ID：先盘点，后复制，再改值

## A. 只读盘点

1. 确认磁盘文件已稳定保存；若用户有未保存工作，不能替用户保存或重载。查看 `.pswx` 的 project name/type/filepath；把相对路径从工作区目录展开。核对 `.pscx` 根 name、版本、Settings、Resource、Sub 和层级。查 `.pslx` 资源及外部程序，注意 `..` 和绝对路径可能仍指回原件。检查脚本中的 OPEN、写文件、外部命令、硬编码盘符。只在受信任副本运行。
2. 用以下命令列可见元件。脚本读每个定义的直接 schematic/User，不展开每个实例路径，也不推断电气连接。缺字段时回到 GUI、XML 层级和生成代码核实。

```powershell
python -X utf8 "$S/scripts/case.py" $P --find 'settings'
python -X utf8 "$S/scripts/case.py" $P --find 'resource'
python -X utf8 "$S/scripts/case.py" $P --find '@global'
python -X utf8 "$S/scripts/case.py" $P --find 'fault'
python -X utf8 "$S/scripts/case.py" $P --find 'var_switch'
python -X utf8 "$S/scripts/case.py" $P --find 'master:pgb'
Select-String -LiteralPath $P -SimpleMatch '$(Rf)' -Context 3,3
```

3. 手工记录 `定义页→父实例路径→id→defn→Name→参数名→当前字符串→单位→用途→受影响实例数`。ID 以本版为准。相同名字可能同时存在于图例、标签、面板 Control、开关和输出；Control.link 多指实际 User，不能改显示文字代替开关。核对 disable、图层、Scenario、模块端口以及同名信号作用域。
4. 从负载或执行器反推：故障支路 ← 开关控制端 ← 逻辑门 ← 定时器和选择开关。正向再查一次：切换是否会让正确的支路电流改变？查电阻是否直接数值、`$(Rf)` 全局替换、父模块参数、查表、运行开关还是代码常量。搜索所有消费者；若两个支路共享全局量，只改单支路时应新建独立参数并改它的引用。不会解析的表达式保留原样。

## B. 做两个独立目录

假定 `D:\cases\source` 下有 Demo.pscx、Demo.pswx、Lib 文件夹和 ctrl.f90。创建自己的 JSON，不要直接修改技能内模板。无依赖时 include 为空数组。路径相对 pscx 所在目录。

```json
{"include":["Demo.pswx","Lib","ctrl.f90"],"changes":[]}
```

将以上另存为 `D:\cases\base.json`。第二个 `edit.json` 的 changes 数组填写一条或多条**现场已核对**的记录，下面各行是格式示例，不是通用 ID：

```json
[
 {"page":"@settings","key":"time_duration","old":"2","new":"2.1"},
 {"page":"@global","id":123,"name":"Rf","key":"value","old":"50","new":"100"},
 {"page":"Main","id":456,"defn":"master:tfaultn","key":"TF","old":"1.2 [s]","new":"1.3 [s]"}
]
```

```powershell
python -X utf8 "$S/scripts/case.py" $P --plan D:\cases\base.json --out D:\cases\base01
python -X utf8 "$S/scripts/case.py" $P --plan D:\cases\edit.json --out D:\cases\edit01
```

必须是源目录外全新目录。保留工程名，分别在专用会话或不同时间打开，避免同名冲突。若必须改名，使用 PSCAD 的 Save As，再核对工作区引用、内部命名空间、输出前缀、库引用和相对资源。不要全文替换短名称。

`case.py` 按页、ID、类型、可选 Name、旧值匹配；只改直接参数；保留 CDATA，反向回读比较 XML，并记录 SHA-256 到 stage.json。它不复制未列出的依赖、不重写外部路径、不修复破损 XML、不保证新值物理合法。include 只列必要源文件或经审查的库目录，勿包含输出、链接目录、整个用户盘或无关文件。跨目录依赖先在独立工作根镜像原相对结构，在 GUI 资源树重定向并验证，再从整理好的树制作可运行副本。检查库工作路径也在副本下。

## C. 选择改法

- 普通常数：副本 GUI 双击元件→参数页→记原值和单位→改值→确定→再开核对。API 可先 `c=p.component(id); print(c.parameters())`，再 `c.parameters(**{key:new})`，回读、保存副本、检查生成代码。不能把 kV 当 V，`[s]` 和 `[ms]` 不能只改数字。
- 运行开关、旋钮：界面状态可能由 CX 映射，参数回读不一定等于实际运行值。优先用关闭的独立副本改 XML Value 后首次打开；必须重载时只对已确认来自副本且未改未运行的项目 `p.reload()`，再重新取得所有代理对象。实际效果看通道，不只看 XML。
- 新元件、控制算法、接线：按 03/04 在编辑目录中完成，保存关闭后，把该目录当新源，使用 changes 为空的计划再做干净运行目录。不要改 stage.json 的哈希来放行。
- 线路位置：确认模型是分段长度还是开关选档。分段时 L1=d，L2=L−d，核对方向、单位、两端接口、零长度边界与最短传播时延；重算线路常数并查 Tline*.log 的实际长度。不要同时改变总长和故障位置而误认为只变了一个因素。
