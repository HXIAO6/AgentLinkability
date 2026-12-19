"""用相同快照的名称列核对工具归属和初始化，不读取参数及输出第二次。"""
from extract import *
import extract
from concurrent.futures import as_completed
extra="apply_patch run_command todo_write todowrite todoread websearch webfetch read write multi_edit multiedit ls shell execute_command list_directory search_files find_files read_many_files patch update_plan exit_plan_mode enter_plan_mode ask_user list_dir search_code get_file_contents get_job_logs actions_get actions_list pull_request_read search_pull_requests issue_read search_issues list_issues get_commit list_commits list_pull_requests list_branches get_repository_tree secret_scanning code_search get_me create_pull_request".split()
known=list(dict.fromkeys(tools+extra))
prefixes=['github-mcp-server-','runtime-tools-','engine-tools-','mcp__github__','mcp__','mcp_']
def encode(name):
    if name in ('run_setup','run_custom_setup_step'):return -2
    n=name.lower()
    scope=0
    for k,p in enumerate(prefixes,1):
        if n.startswith(p):
            n=n[len(p):];scope=k;break
    return scope*1000+(known.index(n) if n in known else 999)
def annotate(pair):
    i,j=pair
    file=f'labels{i}_{j}.json'
    if (BASE/file).exists():return 0
    url,n=info(L,i)
    f=Path(f'runs/controlled/core06/agent_session_logs{i}.meta')
    if not f.exists():f=BASE/f'foot{i}.bin'
    end=f.read_bytes()[4:]
    parts=[(0,b"PAR1"),(n-len(end),end)]
    pf=pq.ParquetFile(View(n,parts))
    g=pf.metadata.row_group(j)
    pref="data.choices.list.element.delta.tool_calls.list.element."
    names=["session.id",pref+"id",pref+"function_name",pref+"custom_name"]
    jobs=[]
    for k in range(g.num_columns):
        c=g.column(k)
        if c.path_in_schema not in names:continue
        a=c.dictionary_page_offset or c.data_page_offset
        jobs.append((a,net.submit(get,url,a,a+c.total_compressed_size)))
    assert len(jobs)==4
    parts.extend((a,f.result()) for a,f in jobs)
    t=pf.read_row_group(j,columns=names,use_threads=False).flatten()
    target=dict(load(f'where{i}.json')['groups'])[j]
    out={str(k):{} for k in target}
    for raw,ch in zip(t['session.id'].to_pylist(),t['data.choices'].to_pylist()):
        if not ch:continue
        sid=key(raw)
        if sid not in lookup:continue
        labels=out[str(lookup[sid])]
        for x in ch:
            for v in (x.get('delta') or {}).get('tool_calls') or []:
                if not v:continue
                name=v['function_name'] or v['custom_name']
                if name and v['id'] and name!='run_setup':
                    code=encode(name);cid=tag(sid,v['id'])
                    if labels.setdefault(cid,code)!=code:labels[cid]=-3
    save(file,dict(labels=out,ranges=[[a,len(v),hashlib.sha256(v).hexdigest()] for a,v in parts[2:]]))
    return sum(len(v) for a,v in parts[2:])
if __name__=='__main__':
    extract.secret=(BASE/'join.local').read_bytes()
    lookup=load('lookup.json')
    jobs=[(i,j) for i in range(505) for j,_ in load(f'where{i}.json')['groups'] if not (BASE/f'labels{i}_{j}.json').exists()]
    with ThreadPoolExecutor(7) as net,ThreadPoolExecutor(4) as pool:
        pending={pool.submit(annotate,p):p for p in jobs}
        for f in as_completed(pending):
            try:print(*pending[f],f.result(),flush=True)
            except Exception as e:print('failed',*pending[f],type(e).__name__,flush=True)
