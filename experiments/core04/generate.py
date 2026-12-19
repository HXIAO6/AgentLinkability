"""复用 Core03 同一文字网关，替换为当前轮次提示。导入不会发请求。"""
from urllib.request import build_opener
from agentlinkability.providers import _NoRedirect,OpenAICompatibleProvider,ModelError
from simulator import prompt,make_policy
import json,re
class TextOnly:
    # 同一网关与解码设置，移除用户端没有权限使用的工具字段。
    def __init__(self):
        self.client=build_opener(_NoRedirect())
    def open(self,req,timeout):
        body=json.loads(req.data)
        del body["tools"],body["tool_choice"]
        req.data=json.dumps(body,ensure_ascii=False).encode()
        return self.client.open(req,timeout=timeout)

def realize(settings,dialog,state):
    messages=prompt(dialog,state)
    bot=OpenAICompatibleProvider(settings,TextOnly())
    for retry in range(2):
        try:
            d=bot.decide(messages,[])
            break
        except ModelError as e:
            if retry or not e.retryable: return dict(error=e.code,retries=retry)
    s=(d.content or "").strip()
    item=dict(raw=s,usage=d.usage,retries=retry)
    if d.finish_reason!="stop" or not s: return dict(**item,error="SIM_EMPTY")
    if "[结束]" in s: return dict(**item,stop="satisfied")
    if len(s)>120 or any(s==m["content"] for m in dialog) or re.search(r"工具调用|调用工具|[a-z]+_(search|detail|reviews|compare|abstract|citations)|^助手[：:]",s):
        return dict(**item,stop="invalid")
    return dict(**item,text=s)


