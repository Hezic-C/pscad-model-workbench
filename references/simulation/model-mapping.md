# 确认模型的控制映射

目标：在动手改参数之前，把「改哪个元件 → 影响什么物理量」这条链路确认到可验证的程度。
本文件给出一套从生成代码反推映射的方法，不依赖对模型的先验认识。

## 为什么必须做

`.pscx` 是图形化 XML，元件连线记在 `<Wire>` 里、控制关系靠坐标对齐，
纯读 XML 很难判断「这个旋钮到底控制哪几个开关」。
而生成代码 `Main.f` 是平铺直叙的赋值语句，一眼就能看出因果。

## 步骤

### 1. 生成一次代码

在副本成功生成代码后查实际临时目录；若链接失败也可能已有新 `.f`，但须核实文件时间和内容。下例为 gf46：

```
<工程>.gf46/Main.f
```

### 2. 定位控制量读取

```powershell
Select-String -LiteralPath '.\Demo.gf46\Main.f' -SimpleMatch 'CX(CXMAP'
```

得到形如：

```
Rf    = CX(CXMAP(ICX+1))
IT_2  = NINT(CX(CXMAP(ICX+2)))
```

对应上方注释里的 `! 120:[var] ... 'Rf'`、`! 130:[var_pot] ... 'Flt Location'`。
凡是 `CX()` 读的量，都是**运行时控制量**。

### 3. 找到译码逻辑

```powershell
Select-String -LiteralPath '.\Demo.gf46\Main.f' -SimpleMatch 'Channel Decoder' -Context 0,6
```

典型结果：

```fortran
IT_3 = 0
IF ((IT_2 .LE. 12).AND.(IT_2 .GT. 0)) THEN
  IT_3(IT_2) = IT_1
ENDIF
```

含义：把「档位 `IT_2`」映射成「只有第 `IT_2` 个通道为 1」。
`IT_1` 是故障使能（来自 `tfaultn` 的时间比较）。

### 4. 找到开关分配

```powershell
Select-String -LiteralPath '.\Demo.gf46\Main.f' -SimpleMatch '= IT_3('
```

```
PG1  = IT_3(1)
PG2  = IT_3(2)
P2P1 = IT_3(3)
P2P2 = IT_3(4)
```

于是得到完整映射：**档位 1→PG1、2→PG2、3→P2P1、4→P2P2**。

再用元件名确认物理含义（`pscad_probe.py` 的 `[4]` 段 + 节点标签）：

| 开关 | 节点标签 | 含义 |
|---|---|---|
| PG1 | PTG1 / 地 | 区内正极接地 |
| PG2 | PTG2 / 地 | 区外正极接地 |
| P2P1 | PP1 / NN1 | 区内双极 |
| P2P2 | PP2 / NN2 | 区外双极 |

节点标签在 XML 里是 `master:nodelabel` 元件的 `Name`。

### 5. 确认距离变量作用在哪条线段

对每条受全局变量控制的线，看 `Length` 参数：

```
Tline1   $(Tline1) [km]
Tline2   $(Tline2) [km]
Tline4   $(Tline4) [km]
Tline4_1 $(Tline3) [km]      ← $(Tline3) 实际作用于 Tline4_1
Tline3   200.0 [km]          ← 字面值，与此无关
```

结论：区内距离改 `Tline1`，区外距离改 `Tline3`；
但校验长度要读 `Tline4_1.log`，不是 `Tline3.log`。

### 6. 用差分实验兜底验证

代码看得再清楚，也要用一次实测确认参数真的生效：

| 实验 | 期望 |
|---|---|
| 过渡电阻 20 Ω vs 200 Ω（须在允许范围内） | 波形幅值显著不同 |
| 档位 1 vs 2 | 故障点位置不同，测量点响应不同 |
| 距离 50 km vs 250 km | 核对线路日志与首波传播时间，不预设谷值单调 |

若三者中任一"完全一致"，先查测点灵敏性、活动支路与参数回读，再按 [排错](../debugging/pitfalls.md) 复核。

**注意**：只做"单调性"检查是不够的。曾出现过只有线路长度在变、
档位和电阻其实一直没生效，而输出依然呈现漂亮的单调趋势，
极具迷惑性。差分实验要**逐个变量单独验证**。

## 一次性记录模板

把探查结果写进独立映射记录，不要向 JSON 加注释。以下为另一旧工程的样例，不是当前 TTfault 参数：

```
故障位置: 元件 1843671694 (var_pot 'Flt Location')
          1=PG1 区内PG / 2=PG2 区外PG / 3=P2P1 区内P2P / 4=P2P2 区外P2P
过渡电阻: 元件 970815889 (var 'Rf')，范围 0~2000 Ω
距离变量: 区内 Tline1(测量点→故障点) + Tline2(互补, =400-Tline1)
          区外 Tline3(第二换流站→故障点, 作用于线段 Tline4_1) + Tline4(互补)
故障时刻: TIME >= 0.1 s，脉冲宽 0.1 s
输出通道: U1 U0 I1 Ub1 Uf1 Ub0 Uf0 I0（各 15001 点，步长 10 μs）
```
