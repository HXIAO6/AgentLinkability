"""检索诊断专用版本。保留原两版的冻结结果。"""
from .complex_v2 import Extended, registry
from .registry import ToolRegistry


class JoinedSearch(Extended):
    def paper_search(self, keyword="", year_from=1900, year_to=2026):
        # 保持原有多词逻辑。额外匹配去掉标签内部空白的连续查询，禁止跨字段拼接。
        before = super().paper_search(keyword, year_from, year_to)
        existing = {r["id"] for r in before}
        compact = "".join(keyword.casefold().split())
        rows = super().paper_search("", year_from, year_to)
        return [r for r in rows if r["id"] in existing or compact in "".join(r["tags"].casefold().split())]


def search_registry(task, version):
    if task != "G" or version not in ("basic", "catalog"):
        raise ValueError("只用于 G 题")
    specs = registry("G", "v2").specs.copy()
    if version == "basic":
        del specs["catalog_lookup"]
    return ToolRegistry(JoinedSearch("G"), specs)
