# -*- coding: utf-8 -*-
"""
pscad_probe.py — 离线探查 PSCAD 5 工程（.pscx / .psmx），不需要启动 PSCAD。

用途：拿到一个陌生工程时，先搞清楚"改什么、改成多少、能读出什么"。

输出四部分：
  1. 仿真设置      time_duration / PlotType / output_filename
  2. 运行时控制量  var / var_pot / switch 组件（改 Value 必须走 XML + reload，见 references）
  3. 全局替换变量  GlobalSubstitution 的 name / id / value（编译期生效）
  4. 输电线路      TLine 组件的 Name / Length 表达式（含 $(VAR) 引用）
  5. 输出通道      .psmx 里的 Analog 通道清单

用法：
    python pscad_probe.py 工程.pscx
    python pscad_probe.py 工程.pscx --fortran 工程.gf46/Main.f
    python pscad_probe.py 工程.pscx --json > probe.json
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys


# ---------------------------------------------------------------- XML 解析
def read_xml(path):
    with open(path, "rb") as fp:
        raw = fp.read()
    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "replace")


RE_USER = re.compile(r'<User\b([^>]*)>(.*?)</User>', re.S)
RE_PARAM = re.compile(r'<param\s+name="([^"]*)"\s+value="([^"]*)"')
RE_SUB = re.compile(r'<Sub\b([^>]*classid="GlobalSubstitution"[^>]*)>(.*?)</Sub>', re.S)


def attr(tag, name):
    m = re.search(r'\b%s="([^"]*)"' % name, tag)
    return m.group(1) if m else ""


def scan_components(xml):
    """扫描所有 <User> 元件，返回 [{id, defn, params}]。"""
    out = []
    for m in RE_USER.finditer(xml):
        tag, body = m.group(1), m.group(2)
        out.append({
            "id": attr(tag, "id"),
            "defn": attr(tag, "defn") or attr(tag, "name"),
            "params": dict(RE_PARAM.findall(body)),
        })
    return out


def scan_globals(xml):
    out = []
    for m in RE_SUB.finditer(xml):
        p = dict(RE_PARAM.findall(m.group(2)))
        out.append({"id": attr(m.group(1), "id"),
                    "name": p.get("name", ""),
                    "value": p.get("value", ""),
                    "desc": p.get("descrip", "")})
    return out


def project_settings(xml):
    keys = ("time_duration", "PlotType", "output_filename", "time_step", "sample_step", "StartType", "MrunType", "SnapType", "SnapTime", "startup_filename", "startup_duration")
    res = {}
    for k in keys:
        m = re.search(r'<param\s+name="%s"\s+value="([^"]*)"' % k, xml)
        res[k] = m.group(1) if m else None
    return res


def scan_channels(project_path):
    """.psmx 里的 <Analog name="..." .../> 通道清单。"""
    psmx = os.path.splitext(project_path)[0] + ".psmx"
    if not os.path.isfile(psmx):
        return [], None
    txt = read_xml(psmx)
    chans = []
    for m in re.finditer(r'<Analog\b([^>]*)/?>', txt):
        t = m.group(1)
        nm = attr(t, "name")
        if nm:
            chans.append({"name": nm, "index": attr(t, "index"),
                          "unit": attr(t, "unit"), "id": attr(t, "id")})
    return chans, psmx


# ---------------------------------------------------------------- Fortran 辅助
def scan_fortran(path):
    """从生成的 Main.f 提取 CX() 运行时控制量、通道译码逻辑与开关分配。"""
    txt = read_xml(path)
    controls = []
    for m in re.finditer(r'^\s*! \d+:\[(\w+)\]\s*(.*)$', txt, re.M):
        if m.group(1) in ("var", "var_pot", "switch", "var_switch", "push_button", "choice"):
            controls.append({"type": m.group(1), "title": m.group(2).strip()})

    # 形如  Rf = CX(CXMAP(ICX+1))   /   IT_2 = NINT(CX(CXMAP(ICX+2)))
    cx_reads = re.findall(r'^\s*(\w+)\s*=\s*(?:NINT\()?CX\(CXMAP\(ICX\+(\d+)\)\)', txt, re.M)

    # “Channel Decoder” 之后的译码块
    mux_block = ""
    mm = re.search(r'Channel Decoder(.*?)(?:\n\s*\n)', txt, re.S)
    if mm:
        mux_block = mm.group(1).strip("\n")

    # 开关状态赋值（PG1 = IT_3(1) 等）
    assigns = re.findall(r'^\s*(\w+)\s*=\s*IT_\d+\((\d+)\)', txt, re.M)

    return {"cx_reads": cx_reads, "controls": controls,
            "mux_block": mux_block, "switch_assign": assigns}


# ---------------------------------------------------------------- 可驱动性评估
def is_number(txt):
    try:
        float(str(txt).strip())
        return True
    except ValueError:
        return False


def assess(comps, globs, settings, channels, lines):
    """判断这个工程能否被自动化驱动，并给出改造清单。

    返回 [(项目, 状态, 依据, 建议)]，状态取值 ok / partial / need。
    """
    items = []
    gs_names = {g["name"] for g in globs}
    if settings.get('StartType') not in ('0',None) or settings.get('MrunType') not in ('0',None) or settings.get('SnapType') not in ('0',None):
        items.append(('批跑启动方式','need','检测到快照、快照写入或多次运行','在单独副本设置单次冷启动、关闭快照写入、核实总时长；不要只改启动开关。'))

    fault_sw = [c for c in comps if "fault_sw" in c["defn"].lower()]
    var_pots = [c for c in comps if "var_pot" in c["defn"].lower()]
    has_mux = any("mux_array" in c["defn"].lower() for c in comps)
    has_tap = any("datatap" in c["defn"].lower() for c in comps)
    sliders = [c for c in comps
               if "Value" in c["params"]
               and re.search(r'(master:var|var_switch)', c["defn"], re.I)]

    # 1) 故障位置 / 场景切换
    if var_pots and has_mux and has_tap and len(fault_sw) >= 2:
        names = ", ".join(c["params"].get("Name", "?") for c in fault_sw[:6])
        knob = var_pots[0]["params"].get("Name", "?")
        items.append(("故障位置切换", "ok",
                      "旋钮 '%s'(id=%s) + mux_array/datatap 译码，全模型共检出 %d 个故障开关，须核对映射（%s）"
                      % (knob, var_pots[0]["id"], len(fault_sw), names),
                      "候选而非最终映射；复核面板 link 和译码后再填 components.fault_location"))
    elif len(fault_sw) == 1:
        items.append(("故障位置切换", "partial",
                      "只有 1 个故障开关，没有场景选择器",
                      "若只需固定故障点：无需改造，只扫距离与电阻即可。\n"
                      "    若需切换故障类型/位置：给该开关加一个 Slider(0/1) 作投切控制，\n"
                      "    或在库里加一个旋钮 + mux_array 做档位译码（见 references/simulation/model-retrofit.md 第 2 节）"))
    else:
        items.append(("故障位置切换", "need",
                      "未识别完整旋钮译码链；先核对 Slider、自定义逻辑和生效支路",
                      "若确实缺少切换入口，可添加：旋钮(master:var_pot) → mux_array(N 路) → datatap → 各故障开关，\n"
                      "    详见 references/simulation/model-retrofit.md 第 2 节"))

    # 2) 故障距离（线路长度是否参数化）
    var_lines = [ln for ln in lines if "$(" in str(ln["length"])]
    fixed_lines = [ln for ln in lines if "$(" not in str(ln["length"])]
    if var_lines:
        st = "ok" if not fixed_lines else "partial"
        items.append(("故障距离扫描", st,
                      "%d 条线路用全局变量（%s），%d 条为字面值"
                      % (len(var_lines), ", ".join(l["name"] for l in var_lines[:5]), len(fixed_lines)),
                      "无需改造；spec 的 distance.var 用变量名，注意 gs_verify_map 要指向真正受控的线段名。\n"
                      "    若还想让字面值那条也可扫，把它也改成 $(变量)"))
    else:
        items.append(("故障距离扫描", "need",
                      "%d 条线路的 Length 全是字面值（如 '200.0 [km]'），无法用变量扫描" % len(lines),
                      "需要参数化：把故障点两侧线段（含源侧与对侧）的 Length 改成 $(TlineX) [km]，\n"
                      "    并在 Global Substitutions 里新增这些变量；两段之和必须等于线路总长。\n"
                      "    详见 references/simulation/model-retrofit.md 第 1 节"))

    # 3) 过渡电阻
    refs = {}
    for c in fault_sw:
        ron = c['params'].get('ROn', '').strip()
        hit = re.fullmatch(r'\$\(([^)]+)\)\s*(?:\[[^]]+\])?', ron)
        if hit and hit[1] in gs_names:
            refs.setdefault(hit[1], []).append(c['params'].get('Name', '?'))
    slider_refs = [s for s in sliders if s['params'].get('Name') and any(
        c['params'].get('ROn', '').strip() == s['params']['Name'] for c in fault_sw)]
    if refs:
        items.append(('过渡电阻调节', 'ok' if len(refs)==1 else 'partial',
                      '; '.join('$(%s) → %s' % (key, ', '.join(names)) for key,names in refs.items()),
                      '按目标支路填写 cases[].globals 或 rf_global；确认实际参与运行的开关。'))
    elif slider_refs:
        items.append(('过渡电阻调节', 'ok', '滑块 ID: '+str([s['id'] for s in slider_refs]),
                      'components.rf 指向滑块元件，使用 safe 模式。'))
    else:
        items.append(('过渡电阻调节','need','未识别到已绑定的过渡电阻变量',
                      '先查故障支路，必要时用 params 直接改 ROn 或按改造指南处理。'))

    # 4) 波形输出
    pt = str(settings.get("PlotType"))
    of = settings.get("output_filename") or ""
    if pt in ("1", "OUT") and of:
        items.append(("波形输出", "ok", "PlotType=%s, output_filename=%s" % (pt, of),
                      "无需改造"))
    else:
        items.append(("波形输出", "need", "PlotType=%s, output_filename=%r" % (pt, of),
                      "工程设置 → Runtime：在副本选传统 OUT 并填文件名；\n"
                      "    或运行时由脚本设 prj.parameters(PlotType=1, output_filename='xxx.out')\n"
                      "    详见 references/simulation/model-retrofit.md 第 4 节"))

    # 5) 输出通道
    if channels:
        items.append(("输出通道", "ok", "%d 个通道（如 %s）"
                      % (len(channels), ", ".join(c["name"].split(":")[-1] for c in channels[:6])),
                      "此为同名 .psmx 候选，最终以本次 .inf/.infx 为准"))
    else:
        items.append(("输出通道", "partial", "未从同名 .psmx 获得 Analog 通道，需核对 PGB 和当轮索引",
                      "在图纸上查现有 Output Channel；确实缺少时才新增并接线，\n"
                      "    详见 references/simulation/model-retrofit.md 第 5 节"))

    return items


# ---------------------------------------------------------------- 主流程
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", help=".pscx 或 .psmx 路径")
    ap.add_argument("--fortran", help="生成的 Main.f 路径（可选，用于确认运行时控制量）")
    ap.add_argument("--grep", help="只显示名称匹配该正则的控制量 / 线路 / 通道")
    ap.add_argument("--all", action="store_true", help="打印全部运行时控制量（默认只列前 30 条 + 旋钮）")
    ap.add_argument("--assess", action="store_true",
                    help="只输出「模型可驱动性评估 + 改造清单」（喂给 AI 时用这个）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    proj = os.path.abspath(args.project)
    xml = read_xml(proj)
    comps = scan_components(xml)
    selectors = [{'id':attr(t,'id'), 'link':attr(t,'link'), 'name':attr(t,'name')}
                 for t in re.findall(r'<Control\b([^>]*)>', xml) if attr(t,'classid')=='Selector']
    globs = scan_globals(xml)
    panel_sliders = [{'id':attr(t,'id'), 'link':attr(t,'link'), 'name':attr(t,'name')}
                     for t in re.findall(r'<Control\b([^>]*)>',xml) if attr(t,'classid')=='Slider']
    settings = project_settings(xml)
    channels, psmx = scan_channels(proj)

    # 运行时控制量：带 Value 且定义名像 var / var_pot / switch
    runtime = [c for c in comps
               if "Value" in c["params"]
               and re.search(r'(var_pot|master:var|switch|push_button|choice)', c["defn"], re.I)]
    runtime.sort(key=lambda c: c["params"].get("Group", ""))

    # 线路：带 Length 参数的元件
    lines = [{"id": c["id"], "name": c["params"].get("Name", ""),
              "length": c["params"].get("Length", "")}
             for c in comps if "Length" in c["params"]]

    result = {
        "project": proj,
        "settings": settings,
        "runtime_controls": [
            {"id": c["id"], "defn": c["defn"],
             "name": c["params"].get("Name", ""),
             "group": c["params"].get("Group", ""),
             "value": c["params"].get("Value", "")}
            for c in runtime],
        "global_substitutions": globs, "selectors": selectors, "panel_sliders": panel_sliders,
        "lines": lines,
        "channels": channels,
    }
    if args.fortran and os.path.exists(args.fortran):
        result["fortran"] = scan_fortran(args.fortran)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    for slider in panel_sliders:
        print('Slider 面板 id={id} → 滑块元件 id={link} ({name})'.format(**slider))
    for sel in selectors:
        print('Selector 面板 id={id} → 旋钮元件 id={link} ({name})'.format(**sel))
    if args.assess:
        items = assess(comps, globs, settings, channels, lines)
        mark = {"ok": "[可驱动]", "partial": "[部分]", "need": "[需改造]"}
        print("=" * 78)
        print("模型可驱动性评估")
        print("=" * 78)
        print("工程:", proj)
        print()
        for name, st, why, how in items:
            print("%s %s" % (mark[st], name))
            print("    依据: %s" % why)
            print("    建议: %s" % how)
            print()
        bad = [i for i in items if i[1] == "need"]
        part = [i for i in items if i[1] == "partial"]
        print("-" * 78)
        if not bad:
            print("结论: 可直接驱动。" + ("（有 %d 项建议确认）" % len(part) if part else ""))
            print("      按 SKILL.md 第 2 步写 spec 即可开跑。")
        else:
            print("结论: 有 %d 项需要改造，改造后才能全自动驱动：" % len(bad))
            for name, _, _, _ in bad:
                print("      - %s" % name)
            print("      逐条操作步骤见 references/simulation/model-retrofit.md")
        return

    print("=" * 78)
    print("工程:", proj)
    print("=" * 78)
    print("\n[1] 仿真设置")
    for k, v in settings.items():
        print("    %-20s %s" % (k, v))

    print("\n[2] 运行时控制量（优先检查对应面板 Selector；无映射时使用 safe）")
    knob = [c for c in runtime if "var_pot" in c["defn"].lower()]
    plain = [c for c in runtime if "var_pot" not in c["defn"].lower()]
    if args.grep:
        rx = re.compile(args.grep, re.I)
        knob = [c for c in knob if rx.search(c["params"].get("Name", ""))]
        plain = [c for c in plain if rx.search(c["params"].get("Name", ""))]
    if not runtime:
        print("    （无）")
    if knob:
        print("    ▸ 旋转开关 / 选择器（通常用于切换故障场景，优先关注）")
        for c in knob:
            print("      id=%-12s %-24s Value=%-6s Group=%s"
                  % (c["id"], c["params"].get("Name", ""),
                     c["params"].get("Value", ""), c["params"].get("Group", "")))
    shown = plain if (args.all or args.grep) else plain[:30]
    print("    ▸ 滑块 / 开关（共 %d 个%s）"
          % (len(plain), "" if len(shown) == len(plain) else "，显示前 %d 个，用 --all 看全部" % len(shown)))
    for c in shown:
        print("      id=%-12s %-24s Value=%-8s Group=%s"
              % (c["id"], c["params"].get("Name", ""),
                 c["params"].get("Value", ""), c["params"].get("Group", "")))

    print("\n[3] 全局替换变量（编译期生效，可安全用 API 赋值）")
    for g in globs:
        print("    id=%-12s %-12s = %-12s %s"
              % (g["id"], g["name"], g["value"], g["desc"]))

    print("\n[4] 输电线路（Name / Length 表达式）")
    for ln in lines:
        print("    id=%-12s %-14s %s" % (ln["id"], ln["name"], ln["length"]))

    print("\n[5] 输出通道（%s）共 %d 个" % (os.path.basename(psmx or "-"), len(channels)))
    for ch in channels:
        print("    %-3s %-30s %s" % (ch["index"], ch["name"], ch["unit"]))

    if "fortran" in result:
        f = result["fortran"]
        print("\n[6] Fortran 中的运行时控制量（Main.f）")
        if f["cx_reads"]:
            for name, idx in f["cx_reads"]:
                print("    %-10s = CX(CXMAP(ICX+%s))" % (name, idx))
        else:
            print("    （未发现 CX() 读取，可能没有运行时控制量）")
        if f["mux_block"]:
            print("\n    译码逻辑（Channel Decoder 之后）：")
            for line in f["mux_block"].splitlines()[:10]:
                print("      " + line.rstrip())
        if f["switch_assign"]:
            print("\n    开关状态分配：")
            for var, idx in f["switch_assign"]:
                print("      %-6s = IT_3(%s)" % (var, idx))
        print("\n    提示：出现 CX(...) 说明这些量是运行时控制量——")
        print("          用 Component.parameters(Value=...) 改它不会生效，")
        print("          必须把 Value 写进 pscx XML 再 prj.reload()。")


if __name__ == "__main__":
    main()
