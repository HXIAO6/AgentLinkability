"""只读受控环境。复用 v1 入口和参数校验，不改已有实验的工具集合。"""
from .complex import ComplexTools, SPECS, IDS
from .environments import environment_fixture, VERSION
from .registry import ToolRegistry
from .tools import NotFound

# 手工编码模拟登记表。论文以合成出版批次为准，设备为主动降噪登记，
# 旅行分为车费、房费与门票，服务按原计费单位记录。全覆盖，不挑样本。
ISSUES = {2023: [7], 2024: [3, 6, 13, 14, 17], 2025: [2, 5, 11, 12, 16],
          2026: [1, 4, 8, 9, 10, 15, 18]}
BOOKS = {
    "E": {"P"+str(i): {"anc": i in (1, 3, 5, 7, 8, 10)} for i in range(1, 11)},
    "F": {prefix+str(i): {"price": price} for prefix, prices in (
        ("T", [117, 139, 89, 112, 126, 133, 88, 108]), ("H", [239, 268, 219, 309, 389, 520]),
        ("A", [0, 40, 0, 0, 0, 0, 75, 80, 0])) for i, price in enumerate(prices, 1)},
    "G": {"R"+str(i): {"year": year} for year, ids in ISSUES.items() for i in ids},
    "H": {"S"+str(i): {"monthly_price": price, "billing": "每席" if i in (2, 6, 7) else "团队"}
          for i, price in enumerate([99, 26, 69, 168, 49, 19, 45, 139, 239, 79], 1)},
}
PREFIXES = dict(E=("product_",), F=("transport_", "hotel_", "attraction_"),
                G=("paper_",), H=("service_",))
CATALOG = dict(E="设备登记册中的主动降噪规格", F="出行价目表中的单程车费、每晚房费或门票",
               G="模拟出版目录中的发表年份", H="服务资费表中的常规月价和计价单位")
BATCH = {"ids": dict(IDS, minItems=1)}


class Extended(ComplexTools):
    version = "complex-v2"

    def __init__(self, task):
        super().__init__(environment_fixture(VERSION))
        self.task = task

    def catalog_lookup(self, ids):
        # 仅按当前任务查询，未知编号整批失败。返回副本，避免改变后续会话。
        if any(i not in BOOKS[self.task] for i in ids):
            raise NotFound
        return [dict(id=i, record="L2-"+i, source="模拟登记表", version=2, **BOOKS[self.task][i])
                for i in ids]

    def paper_batch(self, ids):
        return [self.paper_abstract(i) for i in ids]


def registry(task, version):
    # 同题两版共享全部原工具；只在 v2 中附加可选入口。
    if version not in ("v1", "v2"):
        raise ValueError("未知版本")
    specs = {k: v for k, v in SPECS.items() if k.startswith(PREFIXES[task])}
    if version == "v2":
        if task == "G":
            specs["paper_batch"] = ("按一个或多个论文编号读取模拟库摘要。", BATCH, ("ids",))
        specs["catalog_lookup"] = ("按一个或多个编号查询"+CATALOG[task]+"。", BATCH, ("ids",))
    api = Extended(task) if version == "v2" else ComplexTools(environment_fixture(VERSION))
    return ToolRegistry(api, specs)
