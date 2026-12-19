"""仅在内存处理真实文本，按来源和日期提取可复核行为标签。"""
from fetch import ROOT,file,valid,INDEX
import re,json,hashlib
from collections import defaultdict,Counter
import pyarrow.parquet as pq
import numpy as np

DOM=[r"python|java|sql|代码|编程|程序|算法|函数|服务器|数据库|报错|软件开发|前端|linux|接口|脚本",
     r"论文|文献|课题|科研|研究|实验|学术|期刊|开题|毕业设计",
     r"旅游|旅行|景点|酒店|行程|路线|住宿|机票|攻略|自驾|出行|游玩",
     r"购买|选购|预算|性价比|买|耳机|手机|笔记本电脑|相机|品牌|汽车|产品推荐",
     r"工作|岗位|简历|职业|面试|创业|营销|市场|运营|商业|公司|企业|客户|管理",
     r"学习|课程|考试|教学|考研|留学|学生|教育|培训|数学|英语|专业",
     r"写作|小说|文章|文案|剧本|写一|故事|创作|视频|绘画|诗歌|翻译|润色",
     r"生活|运动|锻炼|健身|饮食|食谱|做饭|减肥|睡眠|朋友|恋爱"]
CHOICE=r"推荐|建议|方案|规划|计划|选择|怎么选|如何选|选哪|哪[种个款些家].{0,10}(好|合适|更|适合)|取舍|优缺点|优劣|利弊|对比|比较|值得|预算|性价比|攻略|安排|怎么办|该不该|是否应该"
LABELS=["end","switch","constraint","tradeoff","check","fact","rephrase","other"]
def label(s,context):
    # 有歧义的普通追问单列。只识别明确表达的决策需求。
    if not s: return 0
    if re.search("换个话题|另一个问题|新话题",s): return 1
    if len(s)>12 and not re.match("那|再|继续|上面|刚才|还有|请继续|你说|能否|如果|这个|这些|为什么|换|不|我想|请问|能不能|可以",s) and not any(s[i:i+3] in context for i in range(len(s)-2)): return 1
    for i,p in enumerate([r"预算|限制在|不得超过|不超过|以内|只能|必须|前提是|要求是|条件是|不能用|不考虑|只考虑|排除|我只有|如果.{0,16}(改|换|只有|只能|需要)",
             r"取舍|相比|对比|优缺点|利弊|优劣|更适合|哪个好|选哪|哪种更|性价比|替代|备选|其他方案|别的方案|还有.{0,4}推荐",
             r"出处|证据|核实|确定吗|准确吗|真的吗|可靠吗|真实性|依据|来源|查证|有误|不正确|你错了",
             r"价格|费用|多少钱|成本|需要多久|多少时间|多长时间|何时|什么时候|在哪里|地址|网址|链接|风险|有什么区别|具体参数|注意事项|支持.{1,8}吗",
             r"换个说法|重新写|简短|简洁|精简|表格|列表|重述|总结|改写|翻译|润色|格式"],2):
        if re.search(p,s): return i
    return 7

def extract(parts):
    groups=defaultdict(dict)
    totals=Counter()
    for i in parts:
        assert valid(i)
        for batch in pq.ParquetFile(file(i)).iter_batches(500,columns="language toxic redacted conversation timestamp header hashed_ip".split()):
            for row in batch.to_pylist():
                if row["language"]!="Chinese" or row["toxic"] or row["redacted"] or not row["timestamp"]: continue
                h=row["header"] or {}
                key=(row["hashed_ip"],h.get("user-agent"),h.get("accept-language"))
                if not all(key): continue
                c=[(m["role"],re.sub(r"\s+","",m["content"].lower())) for m in row["conversation"][:5] if m["content"]]
                if len(c)<2 or [v[0] for v in c[:2]]!=["user","assistant"]: continue
                totals["eligible"]+=1
                u,a=c[0][1],c[1][1]
                # 多领域交叉时按固定顺序归类，记录是否命中多域以供严格复核。
                hits=[j for j,p in enumerate(DOM) if re.search(p,u[:400])]
                if not hits: continue
                s=c[2][1] if len(c)>2 and c[2][0]=="user" else ""
                t=label(s,u+a)
                follow=label(c[4][1] if len(c)>4 and c[4][0]=="user" else "",s+c[3][1]) if t>=2 and len(c)>3 and c[3][0]=="assistant" else -1
                data=[hits[0],int(bool(re.search(CHOICE,u[:400]))),int(bool(re.search(r"[?？]|请提供|能否补充|可以告诉我|如果你需要",a[-100:]))),t,int(0<len(s)<=20),follow,int(len(hits)==1)]
                item=(row["timestamp"],data)
                digest=hashlib.sha256(u.encode()).digest()
                if digest not in groups[key] or groups[key][digest]>item: groups[key][digest]=item
    rows=[]
    for g in groups.values():
        # 统一相对日原点，以便群体基准也只能取严格早于目标日的样本。
        first=__import__('datetime').date(2023,4,9)
        rows.append([[(ts.date()-first).days,*data] for ts,data in sorted(g.values())])
    np.random.default_rng(404).shuffle(rows)
    print(dict(totals),len(rows),sum(map(len,rows)))
    return rows

if __name__=="__main__":
    import sys
    parts=list(range(int(sys.argv[1])))
    data=extract(parts)
    with (ROOT/f"rows{len(parts)}.json").open("x") as f: json.dump(data,f)


