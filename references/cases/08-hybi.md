# 08 HyBi 实训：从故障开关到分极功率验收

这是特定版本的工作示例，不含用户原模型、库和商业软件。必须用实际工程重新盘点。以下历史结果仅用于学习核对方法，不是新一次运行的证明。

## 练习一：找到两个很像但功能不同的元件

从 HyBi.pswx 找到 HyBi.pscx、MMC_Library 下的 MMC_lib_2016_12_01_General.pslx、不同编译器的对象目录和外部源 bi_frt.f90。打开 Main，先找 Name 为 PTG 的全部对象，再区分：

|对象|示例 ID|真正作用|
|---|---:|---|
|master:var_switch PTG|1047274560|选择正极接地工况，Value=1 才选中|
|master:var_switch PTP|402003913|选择极间工况，PTG 试验时 Value=0|
|master:tfaultn|496194178|TF=1.2 [s]，DF=0.05 [s]，确认这一路确实接到逻辑门|
|master:fault_sw PTG|897560143|电气支路，输出 IFlt；与面板选择开关不是同一件事|
|master:fault_sw PTP|1783815189|跨极支路，输出 IFltpp|
|GlobalSubstitution Rf|551078980|值 50，两个故障开关 ROn 都使用 $(Rf)，改它影响二者|

基线可设两选择开关都为 0；单极试验 1/0，极间试验 0/1，不同时置 1。此例不代表已实现负极接地。保持同一计算步长、采样、启动和仿真时长做对照。

```powershell
$S=(Get-Location).Path
$P='D:\cases\source\HyBi.pscx'
python -X utf8 "$S/scripts/case.py" $P --find 'PTG'
python -X utf8 "$S/scripts/case.py" $P --find '496194178'
python -X utf8 "$S/scripts/case.py" $P --find '@global'
python -X utf8 "$S/scripts/case.py" $P --plan "$S/assets/hybi-ptg.json" --out D:\cases\ptg01
```

示例计划要求当前时间长字符串为 `2`、PTG/PTP 原来 0/1，且 TF、DF、Rf 正好符合表格。old 与 new 相同时是在检查前置条件。如果实际是 0.8 s 或 1.2 s 总时长，先确认文件版本，再复制计划更正 old，核准目标 new。新目录同名 HyBi，不能与原工程在一个实例混用。打开新目录 HyBi.pswx 后按 05 执行。

## 练习二：把极间电压乘正极电流改成分极测量

只在没有正确测量的副本做；若已存在，核查而不重复添加。先查生成 Main.f 与控制器参数表，确认两站数组的下标、方向、量纲与写入时序。每站建立下列四个输入、两个乘法和一个加法，输出接三个 PGB：

```text
EdcA1Gnd(1) [kV] × IA1(1) [kA] → PdcA_Pos [MW] ┐
                                                  + → PdcA1 [MW]
EdcA1Gnd(2) [kV] × IA1(2) [kA] → PdcA_Neg [MW] ┘
```

C 站替换为 EdcC1Gnd、IC1、PdcC_Pos、PdcC_Neg、PdcC1。优先显式分解、乘法、求和。历史自定义组件 WAPos/WANeg/WATotal 等在 MainOut 直接用数组；移植时不要假设另一工程有这些局部变量。复用原总通道时保留目标 ID 和原曲线引用，查它是否还参与闭环。若被控制器使用，先并行新旧测量，不能无意改变控制。分极图分别绑定正、负、合计；另图对比两站原始总量。冷启动编译后在 Main.f 查找乘积、求和及对应 PGB 赋值，验证先写入 U/I 再计算功率。

手算检查：正常 +800×3.5 + (−800)×(−3.5)=5600 MW；正极电流为零、负极不变时约 2800 MW。若图却为零，查旧公式与曲线链接。若正负抵消，查电流方向，不能直接取绝对值。实际测量不能由控制器的 `power=.5` 推断。

## 练习三：看懂状态和时间差一拍

历史 bi_frt.f90 中 hy_state 收到 TIME、DELT、IFlt、IFltpp、两站电压和电流数组。实际启动用双端差流与电压等条件，IFlt 仅记录。核对变量的真实消费者，不以注释作证。状态 0 正常、1 降压、2 保持、3 试升压、4 功率切回、5 超时。历史 24 列 poles.txt 的列号从 1 起：时间 1、状态 2、IFlt 3、A 正负电压 4/5、C 正负电压 6/7、A/C 正极电流 8/9、故障种类 19、IFltpp 20、A/C 负极电流 21/22，23/24 为能量相关统计。换版本先读 write 语句。站内调用顺序、双端无延迟假设、永久故障保护和负极单独故障均需另外审核。

```powershell
$D='D:\cases\ptg01\HyBi.gf46'
python -X utf8 "$S/scripts/waves.py" "$D/HyBi.inf" | Select-String 'Pdc'
# 仅当实际编号对应下列值时
python -X utf8 "$S/scripts/waves.py" "$D/HyBi.inf" --ids 12 13 14 --end 2.1 --window 1.1:1.19 --window 1.2:1.25 --window 1.32:1.36 --window 2:2.1 --plot --out D:\cases\plot01
python -X utf8 "$S/scripts/hybi_check.py" "$D/HyBi.inf" "$D/poles.txt" --lag 1
```

历史版本在步初动态段记日志、步末输出 PGB，故日志第 n 步对 PGB 第 n−1 步。仅在代码时序确证时用 lag 1，同步则 0。不能遍历延迟挑最漂亮结果。该专用脚本要求每步采样、同时间轴、版本相符、2.1 s 正极接地试验、指定状态序列；不检查全部保护和峰值限值。

历史数据回放参考：故障前 5643.387 MW；1.20–1.25 s 为 2813.010 MW（49.85%）；1.32–1.36 s 为 2817.112 MW（49.92%）；2.00–2.10 s 为 5637.846 MW（99.90%）。分母是故障前均值，保持阶段已在故障清除之后。历史状态变迁约 1.2005、1.202、1.36805、1.5079、1.75795 s。原日志有 270 条单步开关切换上限提示；报告中必须保留，不能据此声称已验证步长收敛。新算例不得硬编码这些得分。
