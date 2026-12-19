"""在独立进程核对真实轨迹实验的合成样例，避免与旧实验的同名模块混用。"""
import sys,subprocess
from pathlib import Path

def test_core06_matching():
    # 模块需已冻结公开索引，源码副本若没有私有归档则明确跳过。
    root=Path(__file__).resolve().parents[1]
    if not (root/"runs/controlled/core06/agent_sessions.json").exists():
        import pytest
        pytest.skip("缺本地公开表索引")
    subprocess.run([sys.executable,"-B","experiments/core06/test_local.py"],cwd=root,check=True)

