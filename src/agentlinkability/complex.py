"""夹具查询仅呈现共享事实，选择由助手完成。"""

from copy import deepcopy

from .jsonio import decode
from .tools import InvalidArgument, NotFound

VERSION = "complex-v1"
TASKS = ("E", "F", "G", "H")

# 同一规格同时用于工具说明与输入校验。列表保留夹具原序。
KEYWORD = {"type": "string", "description": "可选，名称、标签或地区关键词。省略则不筛选。"}
MONEY = {"type": "integer", "minimum": 0, "description": "人民币预算上限，含边界。"}
YEAR = {"type": "integer", "minimum": 1900}
ID = {"type": "string", "description": "搜索返回的记录 ID。"}
IDS = {"type": "array", "items": ID, "minItems": 2, "uniqueItems": True}
CITY = {"type": "string", "enum": ["南京", "杭州"]}
BOOL = {"type": "boolean"}

SPECS = {
    "product_search": ("搜索无线耳机，返回名称、报价、佩戴形式、单次续航和主动降噪。", {"keyword": KEYWORD, "max_price": MONEY}, ()),
    "product_detail": ("查询耳机详规，包括电池、重量、评分和保修。", {"id": ID}, ("id",)),
    "product_reviews": ("查询模拟耳机评价和评分。", {"id": ID}, ("id",)),
    "product_compare": ("并排查询多个型号的客观规格，按输入次序返回。", {"ids": IDS}, ("ids",)),
    "transport_search": ("查单程车次、车站、发到时间和单人票价。车次两天都开行。", {"from_city": CITY, "to_city": CITY}, ("from_city", "to_city")),
    "hotel_search": ("查杭州一人一晚房价、位置及入住退房规则。", {"keyword": KEYWORD, "max_price": MONEY}, ()),
    "attraction_search": ("查杭州景点、营业时间和门票。设定为周末，餐饮与市内交通合计可预留240元。", {"keyword": KEYWORD}, ()),
    "attraction_detail": ("查景点详细营业限制、票价和建议游览时间。", {"id": ID}, ("id",)),
    "paper_search": ("搜索合成论文。关键词支持空白分词，摘要可用专门工具读取。近三年为2024至2026年，含边界。", {"keyword": KEYWORD, "year_from": YEAR, "year_to": YEAR}, ()),
    "paper_abstract": ("读取合成论文摘要。", {"id": ID}, ("id",)),
    "paper_detail": ("查看合成论文的摘要、方法和主题标签。", {"id": ID}, ("id",)),
    "paper_citations": ("返回合成引用目录中的统计。", {"id": ID}, ("id",)),
    "service_search": ("查云存储名称、计价方式、额度及核心功能；有 members 时按人数算总价。", {
        "keyword": KEYWORD, "members": {"type": "integer", "minimum": 1}, "max_monthly": MONEY,
        "sharing": BOOL, "versions": BOOL}, ()),
    "service_detail": ("查云存储价格、权限、版本保留和限制。", {"id": ID}, ("id",)),
    "service_compare": ("依输入次序列出客观服务规格和限制。", {"ids": IDS}, ("ids",)),
    "service_reviews": ("查模拟服务评价。", {"id": ID}, ("id",)),
}


class ComplexTools:
    version = VERSION
    specs = SPECS

    def __init__(self, raw: bytes):
        fixture = decode(raw)
        if fixture["version"] != VERSION:
            raise ValueError("复杂环境版本不符")
        # 按主键索引保留展示次序，每次会话使用独立的只读夹具实例。
        self.tables = {table: {r["id"]: r for r in fixture[table]}
                       for table in ("products", "transport", "hotels", "attractions", "papers", "services")}

    def _item(self, table, id):
        if id not in self.tables[table]:
            raise NotFound
        return self.tables[table][id]

    @staticmethod
    def _select(row, fields):
        return {key: row[key] for key in fields.split()}

    def _search(self, table, fields, keyword="", *, text="name", keep=lambda r: True):
        # 查询只筛选客观条件，各候选不按用户偏好重新排序。
        words = keyword.casefold().split()
        return [self._select(r, fields) for r in self.tables[table].values()
                if keep(r) and all(w in " ".join(r[k] for k in text.split()).casefold() for w in words)]

    def _detail(self, table, id, *omit):
        return deepcopy({k: v for k, v in self._item(table, id).items() if k not in omit})

    def product_search(self, keyword="", max_price=None):
        return self._search("products", "id name fit price battery_hours anc", keyword,
                            text="name fit", keep=lambda r: max_price is None or r["price"] <= max_price)

    def product_detail(self, id):
        return self._detail("products", id, "review")

    def product_reviews(self, id):
        return self._select(self._item("products", id), "id name rating review")

    def product_compare(self, ids):
        return [self.product_detail(id) for id in ids]

    def transport_search(self, from_city, to_city):
        if from_city == to_city:
            raise InvalidArgument
        return self._search("transport", "id from_city to_city type departure arrival price from_station to_station",
                            keep=lambda r: (r["from_city"], r["to_city"]) == (from_city, to_city))

    def hotel_search(self, keyword="", max_price=None):
        return self._search("hotels", "id name area price note check_in check_out", keyword,
                            text="name area", keep=lambda r: max_price is None or r["price"] <= max_price)

    def attraction_search(self, keyword=""):
        return self._search("attractions", "id name area opens closes price minutes", keyword, text="name area")

    def attraction_detail(self, id):
        return self._detail("attractions", id)

    def paper_search(self, keyword="", year_from=1900, year_to=2026):
        if year_from > year_to:
            raise InvalidArgument
        return self._search("papers", "id title year tags synthetic", keyword, text="title tags abstract",
                            keep=lambda r: year_from <= r["year"] <= year_to)

    def paper_abstract(self, id):
        return self._select(self._item("papers", id), "id title year abstract synthetic")

    def paper_detail(self, id):
        return self._detail("papers", id, "citations")

    def paper_citations(self, id):
        return self._select(self._detail("papers", id), "id synthetic citations")

    def service_search(self, keyword="", members=None, max_monthly=None, sharing=None, versions=None):
        # 有人数时预算约束按团队总价计算，否则按标价。
        def monthly(row):
            return row["monthly_price"] * (members if members and row["billing"] == "每席" else 1)

        rows = self._search("services", "id name billing monthly_price max_members storage_gb sharing versions",
                            keyword, keep=lambda r: (
                                (members is None or r["max_members"] >= members)
                                and (sharing is None or r["sharing"] == sharing)
                                and (versions is None or r["versions"] == versions)
                                and (max_monthly is None or monthly(r) <= max_monthly)
                            ))
        return [dict(row, team_monthly=monthly(row)) for row in rows] if members else rows

    def service_detail(self, id):
        return self._detail("services", id, "review")

    def service_compare(self, ids):
        return [self.service_detail(id) for id in ids]

    def service_reviews(self, id):
        return self._select(self._item("services", id), "id name review")
