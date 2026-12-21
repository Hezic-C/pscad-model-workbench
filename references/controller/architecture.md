# 控制器改造：从图纸找到真正执行的代码

目标是证明一条因果链，而不是找到同名字符串。先读 [通用控制约束](04-control.md)。以下是 HyBi 两个样例的实查结果，文件名和序号不是跨项目常量。

## 读图的两个方向

```text
从目标反查：实际桥臂电压 ← 子模块门极 ← 插入数 ← 上下桥臂参考 ← 电流环 ← 参考选择
从输入正查：端电压/电流 → 检测及状态变量 → 站级参考/能量环/直流偏置 → 上述执行链
```

先从 Main 找换流站与线路，双击进入当前实例，不从库中未使用的定义开始。给每条信号建一行记录：`方向 | 单位与基值 | 采样段 | 写入位置 | 消费者 | 受限后的实际值 | 观测通道`。例如 C 站功率参考加了扰动，但被限幅器或故障能量环接管时，线路不一定出现相同扰动。分别在叠加前后、限幅后、实际电流处设观察量。

## 只读扫描

```powershell
# 在技能根目录执行；按磁盘版本替换，--build 只传本版本的构建目录
$D='D:\study\BipoleFRT'
python -B -X utf8 scripts/controller_map.py "$D/HyBi.pscx" --source "$D/bi_frt.f90" --build "$D/HyBi.gf46" --hybi
# 非 HyBi：用自己的例程前缀，省略 --hybi；不传 --build 时只查源侧
python -B -X utf8 scripts/controller_map.py 'D:\study\Demo.pscx' --prefix my_ --source 'D:\study\control.f90'
```

输出依次看 `resource_urls`、`definitions[].instances`、`signatures`、`generated` 和 `issues`。`--hybi` 检查六个入口是否齐全、实参数量与指定源是否相符。实例清单是按定义短名匹配的候选，需核对库命名空间、实例数量及图层。扫描仅针对普通 Fortran CALL、简单续行和显式子程序；不解析复杂宏、带引号的逗号、接口重载和所有固定格式。生成代码行号仅供查证；编译成功、函数类型和调用次数仍需另验。

## HyBi 的六个入口与定位锚点

|元件定义 → 生成文件|源侧接口|要检查的输出|
|---|---|---|
|FRTState → Main.f|`hy_state(t,dt,iflt,ipp,va,vc,ia,ic,y)`|前两项为秒；四组长度 2 的两极测量，y 是转成实数的状态。故障支路电流只记日志。|
|FRTPower → VSC_mF1.f|`hy_cmd(1,PRefC1,PRefC1F)`|C 站，输出再乘比例量进入 PRefC，不是直接给线路加电压。|
|FRTVolt → VSC_mB3.f|`hy_cmd(2,VdcRefA1,VdcRefA1F)`|A 站，输出再换算为 VdcRef。不要按 injA 的变量名猜站别。|
|CapEq → VSCConverter 及 _2|`hy_eq(Edc,VcapEq)`|影响单元的等效电压及共享 mix、eq。|
|EnergyId → VSCControl1 及 _2|`hy_id(idref,IdEnergy)`|检查后续控制确实用 IdEnergy，并记录是否进入限幅。|
|DiscreteRef / _1、FiringBlockVSC / _1 → MMC_Pole_NLC 及 _2|`hy_nlc(x,n,enable)`、`hy_fire(n,idx,dim,iarm,blk,lo,hi,vt,vb)`|前者把实数参考转为整数；后者接整数索引、上下触发数组和两组实数电容电压向量。|

按例程名计六类，不是六次运行调用。两份样例各有 9 个定义段调用、15 处生成代码静态调用点。站级模块会实例化多次；静态点数不是每步动态次数。

## 在哪里改，改完看哪里

1. 先保存可回退的基线。只改检测阈值或状态转移：改副本外部源 `hy_state`，不重画桥臂。只改参考叠加：改 `hy_cmd`，保留 `station=k;arm=0`。只改能量接管：同时检查 `hy_eq` 与 `hy_id`。若要改插入、电平、排序，先读 [执行层](modulation.md)。不要同时改四层后用一张功率图猜原因。
2. 有接口：核对 `.pscx` 内 `SourceResource.url`、资源属性、Definition 中 Fortran 段、生成 `.mak` 里的真实编译路径和链接对象。没有接口：在工程副本内建本地定义，先做 `y=x` 的透传块，端口按参考量原类型、维数和单位声明；输入接原信号，输出接原消费者，去掉旧并联驱动，增加旁路开关和观测点。用定义的 Fortran 动态段调用 `CALL my_ref($Xin,$Yout)`，先证明旁路等价，再启用算法。编译器不会自动把任意 `.f90` 文件加入工程。
3. 需要新信号时，在定义端口、所有实例接线、`CALL` 实参和外部形参中同步添加。定义脚本的 `$Vref` 在不同元件中可能表示不同量。历史 `FRTState` 还直接使用 Main 局部名；迁移优先改显式输入，不依赖偶然调度。新控制状态应按实例隔离，不让多次桥臂调用多推进一次时间。
4. 看本轮 makefile。样例 GF46 的自由格式源使用 `-ffree-form -fdefault-real-8 -fdefault-double-8`；不能对其他工程一律套用。若主工程默认实数与对象库位宽不一致，即使链接成功也可能得到异常值。两份样例都定义 `pole_logic` 和同名过程，**同一工程只能链接一套**，分开构建目录，避免复用 `.mod/.o`。`MMC_Firing_Ctrl` 由匹配的外部库提供。
5. 查调用顺序：历史 `Main.f` 先 `VSC_mB3Dyn`、`VSC_mF1Dyn`，后 `HY_STATE`，支路电流还可能在输出段更新。于是本步计算的状态常在下一步被 `hy_cmd` 消费。对每处诊断量标清“本步/上步”，禁止用搜索最佳延迟冒充证据。已知日志例子见 [回读](../analysis/controller-logs.md)。
6. 把修改完成的**编辑目录**作为 `case.py` 的新输入，依赖清单中加入新源、工作区、库和需要的数据；`changes` 可为空。新运行副本不能带旧编译目录。核对源哈希，按 [运行](../simulation/05-run.md) 操作。脚本不处理任意原理图重接线，图形修改需在编辑副本内完成并回读。
