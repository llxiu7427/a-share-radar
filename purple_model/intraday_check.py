# -*- coding: utf-8 -*-
"""紫气东来 · 盘中确认器（每周五 14:30-14:55 跑）
用法: python3 intraday_check.py
原理: 周线4周均线在盘中会"跟着今天的价格走"，
     要判断"今天收盘能否站上4周线"，等价于判断：
     实时价 > (前3个完整周收盘价之和)/3
     这个数字在盘中是固定的，就是"触发价"。
"""
import subprocess, json, datetime, csv, os
import numpy as np
UA=["-H","User-Agent: Mozilla/5.0","-H","Referer: https://finance.sina.com.cn"]
S=dict(name="",b_pos=0,b_dry=0,s_pos=0,weeks=0,grp="")
CARDS={
 "sz000551": dict(name="创元科技", grp="A", b_pos=0.13, b_dry=0.65, s_pos=0.90, weeks=26),
 "sh600006": dict(name="东风股份", grp="C", b_pos=0.09, b_dry=0.83, s_pos=0.90, weeks=15),
 "sz002510": dict(name="天汽模",   grp="A", b_pos=0.09, b_dry=0.65, s_pos=0.90, weeks=35),
 "sz002154": dict(name="报喜鸟",   grp="A", b_pos=0.06, b_dry=1.10, s_pos=0.87, weeks=17),
 "sh600814": dict(name="杭州解百", grp="A", b_pos=0.05, b_dry=0.79, s_pos=0.88, weeks=22),
 "sz000949": dict(name="新乡化纤", grp="B", b_pos=0.23, b_dry=1.01, s_pos=0.90, weeks=25),
 "sh600619": dict(name="海立股份", grp="B", b_pos=0.05, b_dry=0.70, s_pos=0.90, weeks=26),
 "sh600838": dict(name="上海九百", grp="B", b_pos=0.05, b_dry=0.83, s_pos=0.90, weeks=24),
 "sz000026": dict(name="飞亚达",   grp="C", b_pos=0.24, b_dry=0.83, s_pos=0.90, weeks=18),
 "sz002181": dict(name="粤传媒",   grp="C", b_pos=0.15, b_dry=0.74, s_pos=0.77, weeks=11),
}
def curl(u):
    for _ in range(3):
        o=subprocess.run(["curl","-s","--max-time","20",u]+UA,capture_output=True,text=True).stdout
        try: return json.loads(o)
        except Exception: pass
    return None
def daily(sym,n=1000):
    d=curl(f"https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol={sym}&scale=240&ma=no&datalen={n}")
    return [(x["day"],float(x["close"]),float(x["volume"]),float(x["high"]),float(x["low"])) for x in d] if d else None
def realtime(syms):
    q=",".join(syms)
    out=subprocess.run(["curl","-s","--max-time","20",f"https://qt.gtimg.cn/q={q}"]+UA,capture_output=True).stdout.decode("gbk","ignore")
    res={}
    for line in out.split(";"):
        if '"' not in line: continue
        p=line.split('"')[1].split("~")
        if len(p)<40: continue
        res[p[2]]=dict(name=p[1],px=float(p[3]),chg=float(p[32]),vol=float(p[36]),high=float(p[33]),low=float(p[34]))
    return res
def wk(days):
    """按自然周(周一到周日)分组 -> [(weekkey, close_last, vol_sum, high, low)]"""
    g={}
    for d,c,v,hh,ll in days:
        dt=datetime.date.fromisoformat(d)
        k=dt.isocalendar()[:2]
        g.setdefault(k,{"c":None,"v":0,"h":0,"l":9e9,"last":""})
        g[k]["c"]=c; g[k]["v"]+=v; g[k]["h"]=max(g[k]["h"],hh); g[k]["l"]=min(g[k]["l"],ll); g[k]["last"]=d
    return [(k,v) for k,v in sorted(g.items())]
def main():
    today=datetime.date.today(); now=datetime.datetime.now()
    curwk=today.isocalendar()[:2]
    week_done = (today.weekday()==4 and now.hour>=15) or today.weekday()>4
    print("="*104)
    print(f"紫气东来 · 盘中确认器   {today} {datetime.datetime.now().strftime('%H:%M')}")
    # 大盘
    ic=daily("sh000852",400)
    icw=wk(ic); done=[w for w in icw if (w[0]!=curwk or week_done)]
    ma26=sum(x[1]["c"] for x in done[-26:])/26
    rti=realtime(["sh000852"])
    ipx=rti.get("000852",{}).get("px",None)
    if ipx is None:
        ipx=done[-1][1]["c"]
    print(f"大盘闸: 中证1000 {ipx:.0f} / 26周线 {ma26:.0f} -> {'[ON]可开仓' if ipx>ma26 else '[OFF]空仓'}  (还差 {(ma26/ipx-1)*100:+.1f}%)")
    print("="*104)
    print(f"{'组':<2}{'名称':<7}{'实时价':>8}{'触发价':>8}{'差距':>7}{'站上?':>5}{'位置':>6}{'缩量':>6}{'3年分位':>7}  动作")
    print("-"*104)
    out=[]; syms=list(CARDS.keys())
    rt=realtime(syms)
    for sym,c in CARDS.items():
        dd=daily(sym)
        if not dd: print(f"{c['grp']:<2}{c['name']:<7} 数据失败"); continue
        ws=wk(dd); done=[w for w in ws if (w[0]!=curwk or week_done)]; cur=[w for w in ws if w[0]==curwk and not week_done]
        closes=[w[1]["c"] for w in done]
        trig=sum(closes[-3:])/3 if len(closes)>=3 else np.nan
        hi=max(w[1]["h"] for w in done[-52:]); lo=min(w[1]["l"] for w in done[-52:])
        vols=[w[1]["v"] for w in done]
        v26=sum(vols[-26:])/26 if len(vols)>=26 else np.nan
        curvol=cur[0][1]["v"] if cur else 0
        v4=(sum(vols[-3:])+curvol)/4 if len(vols)>=3 else np.nan
        dry=v4/v26 if v26 else np.nan
        r=rt.get(sym[2:]); px=r["px"] if r else closes[-1]
        pos=max(0.0,(px-lo)/(hi-lo)) if hi>lo else 1
        hist=[x[1] for x in dd[-750:]]
        p3=(np.array(hist)<px).mean()*100
        above = px>trig
        limit_up = round(px*1.1,2) if sym[:2]=="sh" and sym[2] in "603" or sym[:2]=="sz" else round(px*1.1,2)
        impossible = limit_up < trig
        bA=pos<=c["b_pos"]; bD=dry<=c["b_dry"]
        if c["grp"] in ("观","险"): act="只跟踪"
        elif pos>=c["s_pos"]: act="⚠到S点"
        elif bA and bD and above and ipx>ma26: act="★★确认买点：收盘前买50%"
        elif bA and bD and above: act="⛔确认成立但大盘闸关"
        elif bA and bD: act=f"埋伏区：等站上{trig:.2f}"
        elif bA and not bD: act=f"缩量不够({dry:.2f}>{c['b_dry']:.2f})"
        else: act=f"位置偏高({pos:.2f})"
        tip = "  ←今日涨停也达不到，只能埋伏" if impossible and not above else ""
        print(f"{c['grp']:<2}{c['name']:<7}{px:>8.2f}{trig:>8.2f}{(px/trig-1)*100:>6.1f}%{'是' if above else '否':>5}{pos:>6.2f}{dry:>6.2f}{p3:>6.0f}%  {act}{tip}")
        out.append([c["grp"],c["name"],sym,round(px,2),round(trig,2),round((px/trig-1)*100,1),"是" if above else "否",round(pos,2),round(dry,2),round(p3,0),act])
    fn=os.path.join(os.path.dirname(os.path.abspath(__file__)),f"盘中_{today}.csv")
    with open(fn,"w",newline="",encoding="utf-8-sig") as f:
        w=csv.writer(f); w.writerow(["组","名称","代码","实时价","触发价","差距%","站上","位置","缩量","3年分位%","动作"]); w.writerows(out)
    print("="*104); print("已保存:",fn)
if __name__=="__main__": main()
