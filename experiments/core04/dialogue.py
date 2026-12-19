"""合成对话的执行与逐轮留档。"""
from dataclasses import asdict
from agentlinkability.runner import run_session
from agentlinkability.providers import OpenAICompatibleProvider
from generate import realize,make_policy

class Memory(OpenAICompatibleProvider):
    # 保存本场上下文，生成端看不到助手内部的工具记录。
    def decide(self,messages,tools):
        self.history=list(messages)
        return super().decide(messages,tools)
    def messages(self):
        return list(self.history)

def play(settings,r,reg,opening,model):
    # 使用本场独立状态，禁止会话之间共用生成上下文。
    policy=make_policy(model,r['task'],r['history'],r['seed'])
    bot=Memory(settings)
    bot.history=opening
    dialog=opening[1:]
    turns,usage,events=[],[],[]
    retries=0
    for j in range(3):
        result=run_session(bot,bot,reg,sid=r["sid"])
        step=dict(agent=asdict(result))
        turns.append(step)
        usage.extend(result.usage)
        retries+=result.model_retries
        for e in result.events:
            events.append(dict(asdict(e),step=len(events)+1))
        status,code=result.run_status,result.failure_code
        if status!="completed": break
        answer=dict(role="assistant",content=result.final_answer)
        dialog.append(answer)
        state=step["state"]=policy(r,j,result.final_answer)
        if state["reason"]!="continue": break
        gen=step["generation"]=realize(settings,dialog,state)
        retries+=gen["retries"]
        if "usage" in gen: usage.append(gen["usage"])
        if "error" in gen:
            status,code="failed",gen["error"]
            break
        if "stop" in gen: break
        msg=dict(role="user",content=gen["text"])
        dialog.append(msg)
        bot.history.extend([answer,msg])
    return dict(opening=opening,dialog=dialog,turns=turns,tools=reg.log,
                result=dict(sid=r["sid"],events=events,usage=usage,model_retries=retries,run_status=status,failure_code=code))


