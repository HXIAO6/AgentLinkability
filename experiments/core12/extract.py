"""完整读取候选工具输入和文本返回，在内存中立即转换成封闭词典编码。"""
from pool12 import *
import re,os,hmac,secrets,math
from concurrent.futures import as_completed
from logs import NAMES
# 编码只允许固定词表，任何自定义名称、动态值和未知键都不能进入词表。
tools=NAMES+"report_progress think task code_review codeql_checker update_plan complete store_memory skill setup reply_to_comment run_setup apply_patch parallel_validation web_fetch command_execution web_search list_files read_file write_file".split()
keys="path file command cmd input description text content pattern query directory old_str new_str insert_line view_range timeout shell_id mode type glob output_mode head_limit multiline ignore_case options url line start end limit offset name message summary prompt arguments".split()
words="git diff status show log add commit checkout branch npm npx yarn pnpm node python python3 pip pytest unittest go cargo rustc make cmake mvn gradle dotnet java javac bash sh cd ls find cat echo sed grep rg head tail pwd mkdir rm cp mv chmod curl install run build test tests lint check format update clean version help recursive verbose quiet force true false src lib docs config readme md json yaml yml ts js tsx jsx py html css rs cpp java sql xml txt png error errors warning warnings fail failure failed pass passed success successful completed ok missing invalid unknown exception traceback timeout denied permission found matches changed files lines added deleted skipped exit code output directory file syntax module import dependencies package size length running ready modified retry aborted unable default no yes none null".split()
vocab={s:i for i,s in enumerate(dict.fromkeys(words))}
token=re.compile(r'[a-zA-Z0-9_]+')
def bucket(n):return min(24,int(n).bit_length())
def features(text,arg):
    # 大小仅保留二进制数量级。扫描真实参数值、返回及错误，仅编码常见操作词。
    v={bucket(len(text))}
    if arg:
        try:x=json.loads(text)
        except (ValueError,RecursionError):x=None
        if isinstance(x,dict):
            v.add(30+bucket(len(x)))
            for k,z in x.items():
                if k in keys:
                    ty=[type(None),bool,int,float,str,list,dict].index(type(z))
                    v.add(100+keys.index(k)*10+ty)
                    if isinstance(z,bool):v.add(600+2*keys.index(k)+int(z))
    for m in token.finditer(text):
        if m.end()-m.start()>16:continue
        w=m.group().lower()
        if w in vocab:v.add(1000+vocab[w])
    return sorted(v)
def tag(sid,x):
    # 仅用于合并分片和核对重复调用。短期联接码不能交给评分器。
    return hmac.digest(secret,(sid+'|'+str(x)).encode(),'sha256')[:16].hex()
def process(pair):
    i,j=pair
    file=f'chunk{i}_{j}.json'
    if (BASE/file).exists():return 0
    t,ranges=group(i,j,net)
    out={}
    for sid,num,ok,calls,rid,role,res in entries(t):
        if sid not in lookup:continue
        v=out.setdefault(str(lookup[sid]),[num,num-1,[],[]])
        if not ok or v[1]+1!=num:v[2].append('broken')
        v[1]=num
        for call in calls:
            name=call['function_name'] or call['custom_name']
            if name=='run_setup':continue
            cid=call['id']
            arg=call['function_arguments'] if call['function_name'] else call['custom_input']
            if not name or not cid or not isinstance(arg,str) or not arg.strip():
                v[2].append('bad_arg');continue
            # 扩展工具不暴露服务器或插件自定义标识。
            code=tools.index(name) if name in tools else len(tools)+int(name.lower().startswith('mcp'))
            v[3].append([num,tag(sid,cid),code,tag(sid,name+'|'+arg),features(arg,True)])
        if rid:
            if role!='tool' or not res or any(not y or not isinstance(y.get('text'),str) for y in res):
                v[2].append('nontext');continue
            text='\n'.join(y['text'] for y in res)
            if not text.strip():v[2].append('empty_result');continue
            v[3].append([num,tag(sid,rid),-1,tag(sid,text),features(text,False)])
    assert {int(k) for k in out}==set(dict(load(f'where{i}.json')['groups'])[j])
    tmp=BASE/(file+'.tmp')
    tmp.write_text(json.dumps(dict(ranges=ranges,events=out),separators=(',',':')),encoding='utf8')
    tmp.replace(BASE/file)
    return sum(k[1] for k in ranges)
def main():
    global secret,lookup,net
    private=BASE/'join.local'
    if not private.exists():
        with private.open('xb') as f:f.write(secrets.token_bytes(32))
    secret=private.read_bytes();lookup=load('lookup.json')
    done=set();start=time.time();size=0
    with ThreadPoolExecutor(16) as net,ThreadPoolExecutor(5) as pool:
        while True:
            files=list(BASE.glob('where*.json'))
            jobs=[]
            for f in sorted(files):
                i=int(f.stem[5:])
                if i in done:continue
                try:g=load(f.name)['groups']
                except ValueError:continue
                done.add(i)
                jobs.extend((i,j) for j,_ in g if not (BASE/f'chunk{i}_{j}.json').exists())
            print('batch',len(done),len(jobs),flush=True)
            pending={pool.submit(process,item):item for item in jobs}
            for f in as_completed(pending):
                try:
                    size+=f.result()
                    print(*pending[f],size,round(time.time()-start),flush=True)
                except Exception as e:print('failed',*pending[f],type(e).__name__,flush=True)
            if len(done)==505 or (BASE/'located').exists():break
            time.sleep(5)
if __name__=='__main__':main()
