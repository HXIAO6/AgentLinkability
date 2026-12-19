"""按论文栏宽绘制矢量流程图。图中工具序列只作示意，不显示样本数据。"""
from pathlib import Path
from html import escape
P=Path("runs/controlled/paper10")
ink="#172d42"
teal="#006960"
ochre="#90460f"
slate="#435669"
def start(h):
    global buf
    buf=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 {h}" width="1080" height="{h}"><rect width="100%" height="100%" fill="white"/>']
def rect(x,y,w,h,fill,edge="none"):
    buf.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="{fill}" stroke="{edge}" stroke-width="1.6"/>')
def txt(x,y,t,size=20,color=ink,bold=False,align="start"):
    buf.append(f'<text x="{x}" y="{y}" font-family="Arial" font-size="{size}" font-weight="{700 if bold else 400}" text-anchor="{align}" fill="{color}">{escape(t)}</text>')
def arrow(x,y,u,v,color=ink,dash=False):
    # 箭头仅水平或垂直向下，虚线标示只在评估端存在的标签联系。
    d='stroke-dasharray="6 5"' if dash else ""
    buf.append(f'<path d="M{x} {y} L{u} {v}" fill="none" stroke="{color}" stroke-width="2.5" {d}/>')
    points=f"{u-10},{v-6} {u},{v} {u-10},{v+6}" if v==y else f"{u-6},{v-10} {u},{v} {u+6},{v-10}"
    buf.append(f'<polygon points="{points}" fill="{color}"/>')
def done(name):
    (P/(name+".svg")).write_text("".join(buf)+"</svg>",encoding="utf8")
def main():
    start(364)
    txt(12,27,"01   DATA CUSTODIAN",19,ink,True)
    txt(361,27,"02   RELEASE",19,teal,True)
    txt(696,27,"03   PASSIVE OBSERVER",19,ink,True)
    rect(10,47,304,166,"#f0f4f8","#acbdcc")
    txt(27,80,"Cloud-agent sessions",22,ink,True)
    for i,s in enumerate(["First execution per task","Named requests only","Deduplicate within session"]): txt(27,117+32*i,s,19,slate)
    arrow(314,130,354,130)
    rect(359,47,286,166,"#e4f3f0","#67a69b")
    txt(376,80,"Tool names only",22,teal,True)
    txt(376,115,"view  →  grep  →  edit",21,ink)
    txt(376,153,"No text, IDs, paths,",19,teal)
    txt(376,181,"arguments or results",19,teal)
    arrow(646,130,688,130)
    rect(694,47,376,166,"#f0f4f8","#acbdcc")
    txt(712,80,"Two distinct questions",22,ink,True)
    txt(712,114,"Joint     A,B ↔ p,q",21,ink,True)
    txt(712,141,"Which assignment scores higher?",19,slate)
    txt(712,177,"Pair      s(a,p)",21,ink,True)
    txt(712,201,"How strong is a single link?",19,slate)
    arrow(158,214,158,253,ochre,True)
    arrow(882,214,882,253,ink)
    rect(10,257,635,97,"#fcf2e8","#c28456")
    txt(26,290,"Evaluator only  /  match context and retain labels",21,ochre,True)
    txt(26,326,"Account · project · branch · model · task class · date",20,ochre)
    arrow(646,303,689,303,ochre,True)
    rect(694,257,376,97,ink)
    txt(712,290,"Aggregate evaluation",21,"#ffffff",True)
    txt(712,325,"Assignment success  /  ROC-AUC",19,"#ffffff")
    done("framework")
    start(316)
    txt(12,28,"TRUSTED OPERATOR",19,ink,True)
    txt(747,28,"EXTERNAL MONITOR",19,teal,True)
    rect(12,48,252,126,"#f0f4f8","#acbdcc")
    txt(28,83,"Session flags",22,ink,True)
    txt(28,118,"Volume · run · edit",20)
    txt(28,148,"Local account key",19,slate)
    arrow(265,110,313,110)
    rect(317,48,376,126,"#e4f3f0","#67a69b")
    txt(334,82,"One vector per account",22,teal,True)
    txt(334,116,"OR flags   →   sum   →   add noise",20)
    txt(334,149,"Budget ledger · cached response",19,teal)
    arrow(694,110,744,110)
    rect(748,48,320,126,"#e4f3f0","#67a69b")
    txt(764,82,"Scheduled report",22,teal,True)
    txt(764,116,"Four noisy counts or",20)
    txt(764,149,"an unavailable marker",20)
    arrow(139,174,139,218,ochre,True)
    rect(12,221,681,82,"#fcf2e8","#c28456")
    txt(28,253,"Incident review  /  separate authorization",21,ochre,True)
    txt(28,282,"Local window · short retention · access audit",19,ochre)
    txt(748,253,"No external access",21,slate,True)
    txt(748,282,"to incident records",19,slate)
    buf.append('<path d="M720 9 V92 M720 128 V306" stroke="#73908d" stroke-width="2" stroke-dasharray="6 5"/>')
    done("release")
if __name__=="__main__":main()

