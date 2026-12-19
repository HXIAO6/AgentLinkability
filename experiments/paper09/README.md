# Paper09 · 2026-12-19

唯一根目录 D:/AgentLinkability，基线 f39008d。先读 runs/controlled/paper09/论文主线与创新点.md 和 manuscript.pdf。未改变 Core06、07、08，未运行模型或新增实验。论文版本与代码一同保留。未指定会议，使用自制英文双栏审稿版。本文档不代替会务要求。

## 本地文件

- runs/controlled/paper09/front.md、middle.md、back.md、references.md 为正文编辑源。合成 manuscript.md、manuscript.typ、manuscript.pdf。Typst 源可与两个 SVG 单独排版。paper09_review.zip 只含英文论文、插图和表格，无逐条数据、身份映射、脚本或本地绝对路径清单。未外发。
- figures.py 为图形绘制代码。framework 是已评测的方法，release 是拟议的受信任发布路径。表1来自 core06/summary.json、core07/summary.json、core08/report.json，表2来自 core08/ablation06.json 和 ablation07.json，表3来自 core08/report.json。第6节固定与重训双向比较来自 core08/joint.json。按原结果取整。审核使用已有聚合数据，不读原始命令、参数、正文或用户记录。
- release.py 为概念实现，假设单个受信管理域、时钟和不可回滚持久账本。生产环境的去重、准入、密钥、时序安全、防回滚及审计都需要独立部署。脚本主入口只在项目 .tmp 生成临时合成示例，自动结束，禁止将可重建演示账本当成真实隐私预算。日志 prototype.log 只对应合成输入接口检查。
- 引用1至7和10查阅预印本摘要或数据卡、来源网页。8、9为已发表的理论来源。references.md 是带原链接的引用表，未做系统综述或穷尽性新颖性排查。

## 工具与构建

使用已有 D 盘 .venv。额外在 D:/AgentLinkability/.tmp/paper09-tools 安装 typst 0.15.2，未变动全局或原虚拟环境依赖。首次普通下载中断，经 PyPI 分段下载并核对已公布的 SHA-256 98b69d80bf15ce36528b89e68a83a5af130071865f0bf96e24c118fa114592ec 后本地安装，wheel 保留在 .tmp。校样用既有 PyMuPDF 和 Pillow。只读取系统已有字体，未在 C 盘新增项目文件。

~~~powershell
# 仅在下一份工作副本重排，本轮归档已固定。build 会重写该目录的派生稿。
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe -B experiments/paper09/build.py
# 只检查合成输入下的原型接口，不接触研究数据。
.\.venv\Scripts\python.exe -B experiments/paper09/release.py
~~~

后续编辑时另开版本，将 figures.py 的 P 指向新目录，复制四个编辑源和脚本，保留旧散列。新增实际引用时标明对应出版或预印本版本，避免让工程示意图看起来像实测部署。
