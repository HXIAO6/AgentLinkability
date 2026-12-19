"""构建英文工作稿、矢量图与冻结数字表，不运行实验。"""
from pathlib import Path
import csv,sys,os,json,re
import figures
from figures import P
sys.path.insert(0,str(Path(".tmp/paper09-tools").resolve()))
import typst
def read(name):return (P/name).read_text(encoding="utf-8-sig").strip()
def data(n,name):return json.loads((P.parent/f"core{n:02d}"/name).read_bytes())
def pct(x):return f"{100*x:.2f}%"
def ci(x,percent=False):
    return "–".join(f"{v*100:.2f}" if percent else f"{v:.3f}" for v in x)+("%" if percent else "")
def tables():
    six=data(6,"summary.json")["swap"]
    seven=data(7,"summary.json")["primary"]
    eight=data(8,"report.json")
    h=eight["primary"]
    # 表1把指标写进每一行，不能把联合匹配率和二元AUC排成同一评价值。
    tab1=[["Setting","Accounts","Evidence","Metric","Estimate","95% interval","One-sided p"],
     ["Joint · discovery",six["users"],str(six["pairs"])+" decisions","Success",pct(six["win"]),"—","—"],
     ["Joint · replication",seven["users"],str(seven["n"])+" decisions","Success",pct(seven["rate"]),ci(seven["ci"],True),f'{seven["p"]:.4f}'],
     ["Pair · separate test",eight["users"],f'{eight["test_targets"]} + / {eight["neg"]} −',"ROC-AUC",f'{h["auc"]:.3f}',ci(h["ci"]),f'{h["p"]:.4f}']]
    ab=[data(8,f"ablation{v}.json") for v in ("06","07")]
    tab2=[["Information or constraint","Discovery","Replication"]]
    for label,k in [("Full joint score","full"),("One reference at a time","one"),("Frequencies only","frequency"),("Remove frequencies","drop_frequency"),("Remove repetition","drop_repeat"),("Remove count","drop_count"),("Remove vocabulary size","drop_diversity")]:
        tab2.append([label,*[pct(a["full"]["one_history"] if k=="one" else a[k]["rate"]) for a in ab]])
    tab3=[["Export","Bytes","Pair AUC","Alerts","F1"]]
    for name,k in [("Ordered","raw"),("Counts","counts"),("Seven values","minimal")]:
        z=eight[k]
        tab3.append([name,f'{z["bytes"]:,}',f'{z["risk"]["auc"]:.4f}',f'{z["alert"].count(1.0)}/3',f'{z["status_f1"]:.4f}'])
    # 从冻结结果生成新表，明确区分比例误差、告警命中和等先验正确率。
    u=data(10,"utility.json")
    r=data(10,"risk.json")
    tab4=[["Weekly indicator","MAE (pp)","P95 (pp)","Within 5 pp","Rises","Recall","Precision"]]
    for i,label in enumerate(["At least 50 requests","Run of at least five","Explicit edit"]):
        tab4.append([label,f'{100*u["mae"][i]:.2f}',f'{100*u["p95"][i]:.2f}',pct(u["good"][i]),u["positive"][i],
                     pct(u["tp"][i]/(10000*u["positive"][i])),pct(u["tp"][i]/u["predicted"][i])])
    tab5=[["Assignment challenge","Probes","Equal vectors","Exact counts","Noise bound","Final estimate"]]
    for label,key in [("Exchange both","swap"),("Exchange · changed only","swap_different"),("Move one","one"),("Move · changed only","one_different")]:
        z=r[key]
        tab5.append([label,z["n"],round(2*(1-z["exact"])*z["n"]),*[pct(z[k]) for k in ("exact","bound","final")]])
    return [tab1,tab2,tab3,tab4,tab5]
def q(s):return json.dumps(str(s),ensure_ascii=False)
def inline(s):
    # 字面文本经转义保留编号引用，链接在 PDF 可点击。
    pieces=re.split(r"(\*\*.+?\*\*|\[[^\]]+\]\([^)]+\))",s)
    def formatone(x):
        if x.startswith("**"):return "#strong["+x[2:-2]+"]"
        if "](" in x:
            title,url=x[1:-1].split("](",1)
            return "#link("+q(url)+")[#text(fill: accent,"+q(title)+")]"
        return "#text("+q(x)+")" if x else ""
    return "".join(map(formatone,pieces))
STYLE=r'''
// 中性双栏审阅稿。全篇采用同一网格和可打印的高对比配色。
#let accent = rgb("#006960")
#let ink = rgb("#172d42")
#set document(title: "Can Tool Names Link Coding-Agent Sessions Across Tasks?")
#set page(paper:"us-letter", columns:2, margin:(x:0.77in,top:0.78in,bottom:0.80in),
 header: context [#set text(font:"Arial",size:8pt,fill:ink)
  #smallcaps[Tool-log privacy] #h(1fr) Anonymous manuscript · Research draft
  #v(-5pt)#line(length:100%, stroke:0.45pt+ink)],
 footer: context [#set text(font:"Arial",size:8pt,fill:ink)
  Agent session linkage #h(1fr) #counter(page).display("1 / 1",both:true)])
#set columns(gutter:17pt)
#set text(font:"Libertinus Serif",size:10.2pt,lang:"en",fill:rgb("#151e26"))
#set par(justify:true,leading:0.51em,spacing:0.7em)
#set heading(numbering:none)
#show heading: it => block(above:11pt,below:6pt,breakable:false,sticky:true)[
  #set text(font:"Arial",weight:"bold",size:if it.level==1 {12pt} else {10pt},fill:if it.level==1 {ink} else {accent})
  #it.body]
#show figure.caption: it => block(width:100%)[#set par(justify:false,leading:0.42em)
  #set text(size:9pt)
  #strong[#it.supplement #it.counter.display()#h(0.45em)]#it.body]
#set figure(gap:5pt)
#show figure.where(kind:table): set figure.caption(position:top)
#let gridtab(sz, cols, body) = {
  set text(font:"Arial",size:sz)
  set par(justify:false)
  table(columns:cols, inset:(x:2.6pt,y:4pt),align:(x,y)=> if x==0 {left} else {right},
    stroke:none,fill:(x,y)=> if y==0 {ink} else if calc.odd(y){rgb("#edf3f5")} else {white},
    ..body.enumerate().map(((i,v))=>if i < cols.len(){text(weight:"bold",fill:white,v)}else{v}))
}
'''
def build():
    figures.main()
    ts=tables()
    for i,tab in enumerate(ts,1):
        with (P/f"table{i}.csv").open("w",encoding="utf-8-sig",newline="") as f:csv.writer(f).writerows(tab)
    labels=["Linkage under two information settings. Account counts in the last row refer to reference accounts. The pair row lists positive and negative pairs. Intervals use dependence components. Discovery is descriptive.",
            "Post hoc decomposition. Entries are success rates on the same two-target sets. Only the second row relaxes joint assignment.",
            "Per-session release policies. Each pair observer is refitted. Bytes cover 246 sessions. F1 is macro-F1 for non-completion. Alerts count exactly recoverable flags.",
            "Pooled monitoring over 40 weeks. MAE and the 95th percentile of absolute error use percentage points (pp). Rises count true increases of at least five points over 30 within-block transitions per indicator.",
            "Optimal success with known background and equal priors. Changed rows condition on unequal exact vectors. The bound uses unclipped noisy counts. The final estimate includes the threshold and clipping and may exceed the bound by sampling error."]
    caps=["Study design. The evaluator keeps matching keys behind the release boundary. Only tool names reach the scoring procedures. Letters denote traces and provide no identity information.",
          "Release boundary in the replay. The routine interface sends a scheduled aggregate. Individual incident review stays inside the trusted operator and falls outside the aggregate guarantee."]
    s=read("front.md")+"\n\n"+read("middle.md")+"\n\n"+read("back.md").replace("{{evaluation}}",read("evaluation.md")).replace("### 7.2","{{figure2}}\n\n### 7.2")+"\n\n## References\n\n"+read("references.md").replace("\n","\n\n")
    md=s
    typ=[STYLE]
    for block in s.split("\n\n"):
        b=block.strip()
        if b.startswith("# "):
            typ.append('#place(top+center, scope:"parent",float:true, clearance:14pt)[#align(center)[#text(font:"Arial",size:19pt,fill:ink,weight:"bold")['+b[2:].replace(" Sessions Across", " Sessions#linebreak()Across")+']#v(4pt)#text(size:10pt)[Anonymous authors]]]')
        elif b.startswith("## "):typ.append("= "+b[3:])
        elif b.startswith("### "):typ.append("== "+b[4:])
        elif b.startswith("{{figure"):
            i=int(b[8])-1
            name=["framework","release"][i]
            md=md.replace(b,f"![Figure {i+1}. {caps[i]}]({name}.svg)")
            typ.append('#figure(image("'+name+'.svg",width:100%),placement:auto,scope:"parent",caption:['+caps[i]+'])')
        elif b.startswith("{{table"):
            i=int(b[7])-1
            tab=ts[i]
            body="("+",".join(q(v) for row in tab for v in row)+",)"
            cols=['(1.55fr,0.84fr,1.22fr,0.9fr,0.83fr,1.35fr,1.10fr)','(1.88fr,0.85fr,1fr)','(1.28fr,0.73fr,0.81fr,0.65fr,0.67fr)','(1.75fr,1fr,1fr,1.2fr,0.65fr,0.85fr,1fr)','(2fr,0.65fr,1.1fr,1fr,1.1fr,1.2fr)'][i]
            options='placement:auto,scope:"parent",' if i in (0,3,4) else ''
            typ.append('#figure(gridtab('+["8.3pt","7.9pt","7.7pt","8.3pt","8.3pt"][i]+','+cols+','+body+'),kind:table,'+options+'caption:['+labels[i]+'])')
            vals=["| "+" | ".join(map(str,line))+" |" for line in tab]
            vals.insert(1,"|"+"---|"*len(tab[0]))
            md=md.replace(b,f"**Table {i+1}.** {labels[i]}\n\n"+"\n".join(vals))
        elif b=="{{equation}}":
            md=md.replace(b,"**Δ = s(a,p) + s(b,q) − s(a,q) − s(b,p)**")
            typ.append('$ Delta = s(a,p) + s(b,q) - s(a,q) - s(b,p) $')
        elif re.match(r'^\d+\. ',b):
            num,entry=b.split(". ",1)
            typ.append('#block(inset:(left:17pt),above:5pt,below:5pt)[#set text(size:9pt);#set par(justify:false,leading:0.42em);#place(top+left,dx:-17pt)[\\['+num+'\\]]'+inline(entry)+']')
        # 让上标由排版器处理，避免把公式写成纯文本的幂号。
        else:typ.append(inline(b).replace("2α^(t+1)/(1+α)",'2α")#super[t+1]#text("/(1+α)'))
    (P/"manuscript.md").write_text(md,encoding="utf8")
    (P/"manuscript.typ").write_text("\n\n".join(typ),encoding="utf8")
    typst.compile(str(P/"manuscript.typ"),output=str(P/"manuscript.pdf"))
    for n in ("framework","release"):
        src='#set page(width:540pt,height:auto,margin:0pt)\n#image("'+n+'.svg",width:100%)'
        (P/(n+".typ")).write_text(src,encoding="utf8")
        typst.compile(str(P/(n+".typ")),output=str(P/(n+".pdf")))
if __name__=="__main__":build()



