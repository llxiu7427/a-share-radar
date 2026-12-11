"""从当日 5 分钟数据里算分时特征：尾盘、均价、强弱。

用法：
  python scripts/minute_features.py 2026-12-11            # 全部
  python scripts/minute_features.py 2026-12-11 002068 000555
"""
import gzip, os, sys
import pandas as pd

ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "minute")


def load(day):
    path = os.path.join(ROOT, f"{day}.csv.gz")
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path, dtype={"code": str})
    df = df[df["time"].str.startswith(day)]
    return df


def features(df):
    out = []
    for code, g in df.groupby("code"):
        g = g.sort_values("time")
        if len(g) < 20:
            continue
        close = float(g["close"].iloc[-1])
        vwap = float((g["close"] * g["volume"]).sum() / max(1, g["volume"].sum()))
        hi, lo = float(g["high"].max()), float(g["low"].min())
        rng = hi - lo if hi > lo else 1e-9
        # 尾盘 30 分钟（最后 6 根）
        tail = g.tail(6)
        tail_ret = (float(tail["close"].iloc[-1]) / float(tail["close"].iloc[0]) - 1) * 100
        # 最后 1 小时相对于全天最高点的位置
        pos = (close - lo) / rng * 100
        # 最高点出现的时间
        hi_time = str(g.loc[g["high"].idxmax(), "time"])[-8:-3]
        out.append({
            "code": code, "close": round(close, 2),
            "vs_vwap": round((close / vwap - 1) * 100, 2),
            "tail30": round(tail_ret, 2),
            "day_pos": round(pos, 0),
            "hi_time": hi_time,
            "bars": len(g),
        })
    return pd.DataFrame(out)


def main():
    day = sys.argv[1] if len(sys.argv) > 1 else None
    if not day:
        files = sorted(os.listdir(ROOT)) if os.path.isdir(ROOT) else []
        if not files:
            print("没有分时数据"); return
        day = files[-1][:10]
    df = load(day)
    if df is None or df.empty:
        print(f"{day} 无数据"); return
    codes = sys.argv[2:]
    if codes:
        df = df[df["code"].isin(codes)]
    f = features(df)
    f = f.sort_values("tail30", ascending=False)
    print(f"{day} 分时特征（{len(f)} 只）")
    print(f"{'代码':<8}{'收盘':>8}{'vs均价':>8}{'尾盘30min':>10}{'日内位置':>8}{'最高时间':>8}")
    for _, r in f.iterrows():
        print(f"{r.code:<8}{r.close:>8.2f}{r.vs_vwap:>+8.2f}{r.tail30:>+10.2f}{r.day_pos:>7.0f}%{r.hi_time:>9}")
    print("\n尾盘跳水（< -2%）:", "、".join(f[f.tail30 < -2].code.tolist()) or "无")
    print("尾盘拉升（> +2%）:", "、".join(f[f.tail30 > 2].code.tolist()) or "无")


if __name__ == "__main__":
    main()
