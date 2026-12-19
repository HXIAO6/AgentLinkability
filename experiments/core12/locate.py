"""为候选定位分片与行组。仅缓存本地页脚和行号对应关系，日志不含身份。"""
from pool12 import *
from concurrent.futures import as_completed
def find(i):
    file=f'where{i}.json'
    if (BASE/file).exists():return len(load(file)['groups'])
    url,n=info(L,i)
    old=Path(f'runs/controlled/core06/agent_session_logs{i}.meta')
    if 75<=i<185 and not any(v[0] in lookup for v in read(f'log{i}.json')):
        save(file,dict(groups=[],ranges=[]));return 0
    if old.exists():end=old.read_bytes()[4:]
    else:
        a,size,h=json.loads((BASE.parent/f'core07/part{i}.json').read_bytes())['ranges'][0]
        end=get(url,a,n)
        assert size==len(end) and hashlib.sha256(end).hexdigest()==h
    parts=[(0,b"PAR1"),(n-len(end),end)]
    pf=pq.ParquetFile(View(n,parts))
    m=pf.metadata
    jobs=[]
    for j in range(m.num_row_groups):
        c=m.row_group(j).column(0)
        assert c.path_in_schema=='session.id'
        a=c.dictionary_page_offset or c.data_page_offset
        jobs.append((a,net.submit(get,url,a,a+c.total_compressed_size)))
    parts.extend((a,f.result()) for a,f in jobs)
    groups=[]
    for j in range(m.num_row_groups):
        ids=set(pf.read_row_group(j,columns=['session.id']).flatten()['session.id'].to_pylist())
        hits=sorted(lookup[key(x)] for x in ids if key(x) in lookup)
        if hits:groups.append([j,hits])
    if groups and not old.exists():(BASE/f'foot{i}.bin').write_bytes(b"PAR1"+end)
    save(file,dict(groups=groups,ranges=[[a,len(v),hashlib.sha256(v).hexdigest()] for a,v in parts[1:]]))
    return len(groups)
if __name__=='__main__':
    lookup=load('lookup.json')
    with ThreadPoolExecutor(10) as net,ThreadPoolExecutor(5) as pool:
        jobs={pool.submit(find,i):i for i in [*range(75,185),0,*range(1,75),*range(185,505)]}
        for f in as_completed(jobs):
            try:print(jobs[f],f.result(),flush=True)
            except Exception as e:print(jobs[f],type(e).__name__,flush=True)
