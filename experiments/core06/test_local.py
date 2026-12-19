"""合成数据检查匹配边界，测试仅本模块运行，不使用真实样本或网络。"""
from score import *
from dataclasses import replace

def item(i,user,repo,day,kind):
    return Row(i,user,repo,("model",None,True),"entry",day,day,i,"branch",i,kind,i)
def main():
    a=item(1,0,1,1,2)
    p=item(2,0,2,9,3)
    n=item(3,1,2,10,3)
    def matched(trio):
        return list(groups(trio,"cross",True,True))
    assert matched([a,p,n])==[(a,p,[n])]
    for change in [dict(uid=0),dict(repo=3),dict(env=("other",None,True)),dict(branch="x"),dict(task=2),
                   dict(event="other"),dict(day=1),dict(day=24),dict(template=1),dict(pr=2),dict(kind=4)]:
        assert not matched([a,p,replace(n,**change)])
    assert not matched([replace(a,kind=3),p,n])
    sim=metric({1:feature([0,0],2),2:feature([0,0],2),3:feature([1],2),4:feature([1],2)})
    assert report(matched([a,p,n]),sim)[0]["win"]==1
    assert report(matched([a,p,n]),lambda i,j:0)[0]["win"]==.5
    assert swap([replace(a,repo=2),p,n,item(4,1,2,2,2)],sim)[0]["win"]==1
    assert not swap([a,p,n,item(4,1,2,2,2)],sim)[1]
    assert np.all(feature([],2)==0)
    print("通过匹配、时间、分支、环境、标题、PR、任务、计分和双向互换检查")
if __name__=="__main__":main()

