# -*- coding: utf-8 -*-
"""紫气东来 v3 · 完全一票一策（每只票用自己的B/S参数）
用法: python3 weekly_scan.py
每只票的参数全部来自【它自己】历史主升浪/顶部/退潮的统计，不混用。
"""
import subprocess, json, datetime, csv, os
import numpy as np
UA = ["-H","User-Agent: Mozilla/5.0","-H","Referer: https://finance.sina.com.cn"]

# grp: A/B/C=交易池  观=观察  险=高风险
# b_pos: 买入位置线(自身) b_dry: 买入缩量线(自身) s_pos: 卖出位置线(自身) s_vx: 卖出换手倍数(自身)
# hold: 持有上限周  stop: 止损比例
CARDS = {
 "sz002510": dict(name="天汽模",   grp="A", b_pos=0.09, b_dry=0.65, s_pos=0.90, s_vx=4.2, hold=52, stop=-0.23, weeks=35),
 "sz002154": dict(name="报喜鸟",   grp="A", b_pos=0.06, b_dry=1.10, s_pos=0.87, s_vx=4.0, hold=25, stop=-0.20, weeks=17),
 "sh600814": dict(name="杭州解百", grp="A", b_pos=0.05, b_dry=0.79, s_pos=0.88, s_vx=5.4, hold=33, stop=-0.21, weeks=22),
 "sz000551": dict(name="创元科技", grp="A", b_pos=0.13, b_dry=0.65, s_pos=0.90, s_vx=3.4, hold=39, stop=-0.21, weeks=26),
 "sz000949": dict(name="新乡化纤", grp="B", b_pos=0.23, b_dry=1.01, s_pos=0.90, s_vx=2.7, hold=37, stop=-0.23, weeks=25),
 "sh600619": dict(name="海立股份", grp="B", b_pos=0.05, b_dry=0.70, s_pos=0.90, s_vx=3.5, hold=39, stop=-0.25, weeks=26),
 "sh600838": dict(name="上海九百", grp="B", b_pos=0.05, b_dry=0.83, s_pos=0.90, s_vx=4.7, hold=36, stop=-0.23, weeks=24),
 "sh600006": dict(name="东风股份", grp="C", b_pos=0.09, b_dry=0.83, s_pos=0.90, s_vx=4.3, hold=22, stop=-0.24, weeks=15),
 "sz000026": dict(name="飞亚达",   grp="C", b_pos=0.24, b_dry=0.83, s_pos=0.90, s_vx=3.1, hold=27, stop=-0.23, weeks=18),
 "sz002181": dict(name="粤传媒",   grp="C", b_pos=0.15, b_dry=0.74, s_pos=0.77, s_vx=1.8, hold=16, stop=-0.23, weeks=11),
 "sz000802": dict(name="北京文化", grp="观", b_pos=0.05, b_dry=0.89, s_pos=0.53, s_vx=1.9, hold=12, stop=-0.25, weeks=8),
 "sz002905": dict(name="金逸影视", grp="险", b_pos=0.20, b_dry=1.06, s_pos=0.59, s_vx=1.8, hold=21, stop=-0.22, weeks=14),
 "sh600313": dict(name="农发种业", grp="观", b_pos=0.07, b_dry=0.54, s_pos=0.89, s_vx=2.8, hold=25, stop=-0.19, weeks=17),
 "sz000409": dict(name="云鼎科技", grp="观", b_pos=0.28, b_dry=1.04, s_pos=0.90, s_vx=3.9, hold=28, stop=-0.22, weeks=18),
}
def curl(url):
    for _ in range(3):
        out=subprocess.run(["curl","-s","--max-time","20",url]+UA,capture_output=True,text=True).stdout
        try: return json.loads(out)
        except Exception: pass
    return None
def weekly(sym,n=400):
    d=curl(f"https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol={sym}&scale=1200&ma=no&datalen={n}")
    return [(x["day"],float(x["close"]),float(x["volume"])) for x in d] if d else None
def main():
    ic=weekly("sh000852",400); cl=[x[1] for x in ic]; ma26=sum(cl[-26:])/26; gate=cl[-1]>ma26
    print("="*112)
    print(f"紫气东来 v3 · 完全一票一策 | {datetime.date.today()} | 中证1000 {cl[-1]:.0f}/26周线 {ma26:.0f} -> {'[ON]' if gate else '[OFF]空仓'}")
    print("="*112)
    print(f"{'组':<2}{'名称':<7}{'现价':>7}{'3年分位':>7}{'B位置线':>7}{'B缩量线':>7}{'缩量':>6}{'4周线':>7}{'S位置线':>7}{'S点价':>7}  动作")
    print("-"*112)
    out=[]
    for sym,c in CARDS.items():
        w=weekly(sym)
        if not w: print(f"{c['grp']:<2}{c['name']:<7} 数据失败"); continue
        cls=[x[1] for x in w]; vls=[x[2] for x in w]
        last=cls[-1]; w52=cls[-52:]; lo,hi=min(w52),max(w52)
        pos=(last-lo)/(hi-lo) if hi>lo else 1.0
        dry=(sum(vls[-4:])/4)/(sum(vls[-26:])/26) if sum(vls[-26:])>0 else 9
        ma4=sum(cls[-4:])/4; base=sorted(vls[-52:])[len(vls[-52:])//2]; vx=vls[-1]/base if base>0 else 0
        h156=cls[-156:] if len(cls)>=156 else cls; p3=(np.array(h156)<last).mean()*100
        sPx=lo+c["s_pos"]*(hi-lo)
        bA=(pos<=c["b_pos"]); bD=(dry<=c["b_dry"]); sHit=(pos>=c["s_pos"])
        if c["grp"] in ("观","险"): act="只跟踪"
        elif sHit or last>=sPx*0.98: act="⚠到S点：清仓"
        elif bA and bD and last>ma4:
            act="★买点成立：下周一买50%" if gate else "⛔信号成立但大盘闸关"
        elif bA and bD:
            act=f"条件已够，等收盘站上{ma4:.2f}"
        elif bA and not bD:
            act=f"位置够但缩量{dry:.2f}>{c['b_dry']:.2f}"
        else:
            act=f"位置偏高({pos:.2f}>{c['b_pos']:.2f})"
        print(f"{c['grp']:<2}{c['name']:<7}{last:>7.2f}{p3:>6.0f}%{c['b_pos']:>7.2f}{c['b_dry']:>7.2f}{dry:>6.2f}{ma4:>7.2f}{c['s_pos']:>7.2f}{sPx:>7.2f}  {act}")
        out.append([c["grp"],c["name"],sym,round(last,2),round(p3,0),c["b_pos"],c["b_dry"],round(dry,2),round(ma4,2),c["s_pos"],round(sPx,2),act])
    fn=os.path.join(os.path.dirname(os.path.abspath(__file__)),f"周报v3_{datetime.date.today()}.csv")
    with open(fn,"w",newline="",encoding="utf-8-sig") as f:
        w=csv.writer(f); w.writerow(["组","名称","代码","现价","3年分位%","B位置线","B缩量线","当前缩量","4周线","S位置线","S点价","动作"]); w.writerows(out)
    print("="*112); print("已保存:",fn)
if __name__=="__main__": main()
