# Paper11 · 2026-12-19

以 D:/AgentLinkability 为根目录。先读 runs/controlled/paper11/venues.md、review.md、manuscript.pdf。原稿 Paper10 保留。draft.md 是可编辑正文及文献，五张表和两张图沿用旧稿。build.py 生成 manuscript.md 和 manuscript.tex。复现时另存新版并修改脚本输出位置，避免覆盖归档。

已使用原有 .venv、系统随 Codex 提供的 Tectonic 0.17.0 和 [CTAN 的 Springer LLNCS 2.26](https://ctan.org/pkg/llncs)。类文件和按需加载的 TeX 资源位于项目 D 盘，未改全局设置。公式验算仅使用 Core10 现存的匿名化位移统计，不做抽样或模型训练。

~~~powershell
# 在副本中设置本次进程的临时路径，沿用 D 盘缓存。
$d=(Resolve-Path .tmp/paper11).Path
$env:TECTONIC_CACHE_DIR=$d
$env:TEMP=$d
$env:TMP=$d
$env:PYTHONUTF8='1'
# 用归档位移校验公式，再生成文本和版面。
& .\.venv\Scripts\python.exe -B experiments/paper11/check.py
& .\.venv\Scripts\python.exe -B experiments/paper11/build.py
tectonic --keep-logs runs/controlled/paper11/manuscript.tex
~~~

编译结果16页，末页含正文结尾及文献。作者和单位为占位，填写后重新核对正文16页、总20页。没有超宽段落或缺字记录。编译器报告默认 Fontconfig 配置缺失、图形 PDF 1.7 高于输出设置1.5及原图无障碍标签未继承。已经检查页面、字体文本及图表可见性。投稿前仍需用会议环境试编。审阅包不包含类文件，其他机器请安装官方 llncs 宏包。没有代填伦理审查结论或代表作者作承诺。
