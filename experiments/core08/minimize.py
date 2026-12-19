"""本地最小化示例。每个输入行是一场会话的整数工具编号数组，每行只输出七个值。"""
import json,sys
# 依次为 view、bash、edit、str_replace_editor、grep、rg、glob、create、
# read_bash、write_bash、stop_bash、search、replace、insert。命令按渠道归类，不解析参数。
FAMILY=(0,2,1,1,3,3,3,1,2,2,2,3,1,1)

class Summary:
    def __init__(self):
        # 会话内只保留阈值判定所需的有界计数，不保存明细序列。
        self.count=[0]*4
        self.last=None
        self.run=0
        self.repeat=False
        self.total=0
    def add(self,tool):
        if type(tool)!=int or not 0<=tool<len(FAMILY):raise ValueError("非法工具编号")
        group=FAMILY[tool]
        self.count[group]=min(20,self.count[group]+1)
        self.total=min(50,self.total+1)
        self.run=min(5,self.run+1) if tool==self.last else 1
        self.last=tool
        self.repeat|=self.run==5
    def values(self):
        return [sum(n>=threshold for threshold in (1,5,20)) for n in self.count]+[
               int(self.total>=50),int(self.repeat),int(self.count[1]>0)]

def release(tools):
    s=Summary()
    for tool in tools:s.add(tool)
    return s.values()
if __name__=="__main__":
    # 不记录原文、外部标识、时间或异常输入值。调用方应在导出前隔离可联接行序。
    for line in sys.stdin:
        data=json.loads(line)
        if not isinstance(data,list):raise ValueError("仅接收编号数组")
        print(json.dumps(release(data),separators=(",",":")))

