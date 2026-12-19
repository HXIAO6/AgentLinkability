"""从新稿和冻结表格生成 LNCS 源码和可读 Markdown，不调用实验。"""
from pathlib import Path
import csv,re
p=Path("runs/controlled/paper11")
doc=(p/"draft.md").read_text(encoding="utf-8-sig")
body,refs=doc.split("## References\n\n")
md=doc
def tex(s):
    # 保留数字引用与公式，单独转义工具名和百分号。
    s=s.replace("%",r"\%").replace("_",r"\_").replace("&",r"\&")
    s=re.sub(r"\*\*(.*?)\*\*",lambda m:r"\textbf{"+m[1]+"}",s)
    for a,b in [("α raised to the power |z|",r"$\alpha^{|z|}$"),("α raised to the power −4",r"$\alpha^{-4}$"),
                ("2α^(t+1)/(1+α)",r"$2\alpha^{t+1}/(1+\alpha)$"),("α raised to |Z − d| − |Z|",r"$\alpha^{|Z-d|-|Z|}$"),
                ("α raised to d divided by (1+α)",r"$\alpha^d/(1+\alpha)$"),("0 < α < 1",r"$0<\alpha<1$"),
                ("{−1, 0, 1}",r"$\{-1,0,1\}$"),("min(1, log(1+n)/log(101))",r"$\min(1,\log(1+n)/\log(101))$"),("α",r"$\alpha$"),("ε",r"$\varepsilon$"),("≤",r"$\leq$"),("≥",r"$\geq$"),("−","$-$"),("·",r"$\cdot$"),("–","--"),("—","---"),("’","'")]:
        s=s.replace(a,b)
    return s
# 用标准类默认字体、页边距和标题。作者信息由真实作者提供后再填。
out=[r"""\documentclass{llncs}
\usepackage{graphicx,booktabs}
\usepackage[hidelinks]{hyperref}
\begin{document}"""]
caps=["Matched linkage. Discovery is descriptive. Intervals use dependence components. The pair row counts reference accounts and positive and negative pairs. Tests are one-sided.",
"Post hoc success on the same joint decisions. The second row uses one history at a time.",
"Refitted observers on 246 sessions. Alerts count recoverable indicators. F1 denotes macro-F1 for non-completion. Bytes use compact JSON.",
"Weekly rates over 40 weeks. Errors use percentage points (pp). Rises count increases of at least five points among 30 adjacent transitions per flag.",
"Optimal success with known background. Changed subsets exclude equal count vectors. The bound precedes clipping and suppression. Simulation estimates may exceed it by sampling error."]
figs=["The scoring procedure receives only projected tool names. The evaluator uses additional metadata for matching.","Scheduled monitoring and separately authorized local incident review. Only the scheduled interface has an account-level guarantee."]
for b in body.strip().split("\n\n"):
    if b.startswith("# "):
        out.append(r"\title{"+tex(b[2:])+r"""}
\titlerunning{Linking Coding-Agent Sessions}
\author{Authors pending}
\institute{Affiliations pending}
\maketitle""")
    elif b=="## Abstract":out.append(r"\begin{abstract}")
    elif b.startswith("## "):
        if b.startswith("## 1 "):out.append(r"\keywords{Linkability \and Coding agents \and Differential privacy}\end{abstract}")
        out.append(r"\section{"+tex(b.split(" ",2)[2])+"}")
    elif b.startswith("### "):
        out.append(r"\subsection{"+tex(re.sub(r"^### (\d+\.\d+ )?","",b))+"}")
    elif b.startswith("{{figure"):
        k=int(b[8])-1
        n=["framework","release"][k]
        out.append(r"\begin{figure}[htbp]\centering\includegraphics[width=\linewidth]{"+n+r".pdf}\caption{"+tex(figs[k])+r"}\end{figure}")
        md=md.replace(b,f"![{figs[k]}]({n}.svg)")
    elif b.startswith("{{table"):
        i=int(b[7])
        rows=list(csv.reader((p/f"table{i}.csv").read_text(encoding="utf-8-sig").splitlines()))
        cap=caps[i-1]
        md=md.replace(b,f"**Table {i}.** {cap}\n\n"+"\n".join("| "+" | ".join(r)+" |" for r in [rows[0],["---"]*len(rows[0]),*rows[1:]]))
        # 缩短表头而不缩放全文或改动数字。
        short={"One-sided p":"p","95% interval":"95% CI","Accounts":"Accts.","Joint · discovery":"Discovery","Joint · replication":"Replication","Pair · separate test":"Verification","38 decisions":"38","24 decisions":"24","133 + / 139 −":"133+/139−","Assignment challenge":"Challenge","Exchange · changed only":"Exchange, changed","Move · changed only":"Move, changed","Equal vectors":"Equal","Exact counts":"Exact","Noise bound":"Bound","Final estimate":"Final","Weekly indicator":"Indicator","At least 50 requests":"50+ requests","Run of at least five":"Run of 5+","Within 5 pp":"Within 5","MAE (pp)":"MAE","P95 (pp)":"P95"}
        tab=[r"\begin{table}[htbp]\caption{"+tex(cap)+r"}\centering\small\begin{tabular}{@{}l"+"r"*(len(rows[0])-1)+r"@{}}\toprule"]
        for j,row in enumerate(rows):
            tab.append(" & ".join(tex(short.get(v,v)) for v in row)+r" \\"+(r"\midrule" if not j else ""))
        out.append("\n".join(tab+[r"\bottomrule\end{tabular}\end{table}"]))
    elif b=="{{bound}}":
        # 等先验二元判别的多数票公式，平局贡献半胜。
        out.append(r"\[ B(m)=\Pr(X>m/2)+\tfrac{1}{2}\Pr(X=m/2),\quad X\sim\mathrm{Binomial}(m,1/(1+\alpha)). \]".replace(r"\tfrac{1}{2}",r"\frac{1}{2}"))
        md=md.replace(b,"B(m) = Pr(X > m/2) + 0.5 Pr(X = m/2),  X ~ Binomial(m, 1/(1+α)).")
    elif b=="{{equation}}":
        out.append(r"\[ \Delta=s(a,p)+s(b,q)-s(a,q)-s(b,p). \]")
        md=md.replace(b,"Δ = s(a,p) + s(b,q) − s(a,q) − s(b,p).")
    else:out.append(tex(b))
out.append(r"\begin{thebibliography}{99}")
for i,line in enumerate(refs.strip().splitlines(),1):
    # 链接保留在标题中，避免在正文排版长网址。
    entry=re.sub(r"\[([^]]+)\]\(([^)]+)\)",lambda m:r"\href{"+m[2]+"}{"+m[1]+"}",tex(line.split(". ",1)[1]))
    out.append(r"\bibitem{r"+str(i)+"} "+entry)
out.append(r"\end{thebibliography}\end{document}")
assert "{{" not in md and i==15
(p/"manuscript.tex").write_text("\n\n".join(out),encoding="utf8")
(p/"manuscript.md").write_text(md,encoding="utf8")
