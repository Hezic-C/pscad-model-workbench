"""Excel 波形极值及趋势筛查。差异只作为提示，不能单独判定故障动作。"""
from __future__ import annotations

import argparse
import os
import sys

import openpyxl


def load(path, sheet=None):
    wb = openpyxl.load_workbook(path, data_only=True)
    if sheet:
        if sheet not in wb.sheetnames:
            wb.close()
            raise ValueError('没有该工作表: '+sheet)
        names = [sheet]
    else:
        names = [wb.sheetnames[0]]
        # 跳过空表（历史版本可能残留默认的空白工作表）
        for n in wb.sheetnames:
            ws = wb[n]
            if ws.max_row and ws.max_row > 1 and ws.max_column and ws.max_column > 1:
                names = [n]
                break
    ws = wb[names[0]]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not rows:
        raise RuntimeError("工作表 %s 是空的" % names[0])
    header = list(rows[0])
    while header and header[-1] is None:header.pop()
    if len(header)<2:raise ValueError("缺少时间列或数据列")
    data = []
    for r in rows[1:]:
        if r[0] is None or not isinstance(r[0], (int, float)):
            break                      # 遇到表尾说明块就停
        data.append(r[:len(header)])
    return header, data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx", nargs="+", help="结果 Excel 路径（可多个）")
    ap.add_argument("--sheet", help="工作表名，默认第一个")
    ap.add_argument("--expected", choices=["decreasing", "increasing"],
                    help="极值幅值的期望趋势（按列顺序）")
    ap.add_argument("--tol", type=float, default=0.01,
                    help="判定\"几乎相同\"的相对阈值，默认 1%%")
    args = ap.parse_args()

    failed = False
    for path in args.xlsx:
        print("=" * 74)
        print("文件:", path)
        if not os.path.exists(path):
            print("  [跳过] 文件不存在")
            failed = True
            continue

        header, data = load(path, args.sheet)
        if not data:
            print("  [跳过] 没有数据行")
            failed = True
            continue

        cols = [i for i in range(1, len(header)) if header[i] is not None]
        print("  数据点: %d | 通道列: %d" % (len(data), len(cols)))
        print("\n  %-24s %12s %12s %12s" % ("列", "最小值", "谷值时刻", "最大值"))
        stats = []
        for i in cols:
            vals = [r[i] for r in data if isinstance(r[i], (int, float))]
            ts = [r[0] for r in data if isinstance(r[i], (int, float))]
            if not vals:
                continue
            mn = min(vals)
            at = ts[vals.index(mn)]
            stats.append((header[i], mn, at, max(vals)))
            print("  %-24s %12.3f %12.6f %12.3f" % (header[i], mn, at, max(vals)))

        if len(stats) < 2:
            print("\n  只有一列，跳过差异检查")
            continue

        mags = [abs(s[1]) for s in stats]
        hi, lo = max(mags), min(mags)
        spread = (hi - lo) / hi if hi else 0.0

        print("\n  ---- 检查 ----")
        if spread < args.tol:
            failed = True
            print("  [失败] 各工况极值几乎相同（相对差异 %.2f%% < %.0f%%）"
                  % (spread * 100, args.tol * 100))
            print("         请复查实际支路、全局参数和面板映射，不能仅凭极值判定参数失效，")
            print("         必要时使用 safe 模式做逐点对照。")
        else:
            print("  [通过] 各工况存在明显差异（相对差异 %.1f%%），仍需核对激励" % (spread * 100))

        if args.expected:
            ok = True
            for a, b in zip(mags, mags[1:]):
                if args.expected == "decreasing" and not (b < a):
                    ok = False
                if args.expected == "increasing" and not (b > a):
                    ok = False
            if ok:
                print("  [通过] 极值幅值按列顺序单调%s" % args.expected)
            else:
                failed = True
                print("  [警告] 极值幅值未按列顺序单调%s：" % args.expected)
                print("         %s" % " → ".join("%.1f" % m for m in mags))
                print("         若列顺序不是按距离递增排列，请自行核对；并考虑线路折反射等因素。")

    print("\n" + "=" * 74)
    print("自检结论:", "存在问题，需人工确认" if failed else "全部通过")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
