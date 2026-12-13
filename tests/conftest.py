"""测试共用正式夹具的只读副本。"""

import pytest

from agentlinkability.inputs import DATA_DIR, load_inputs
from agentlinkability.planner import plan_one
from agentlinkability.registry import ToolRegistry
from agentlinkability.tools import OfficeTools


@pytest.fixture
def fixture_bytes():
    return (DATA_DIR / "fixtures" / "office-v1.json").read_bytes()


@pytest.fixture
def registry(fixture_bytes):
    return ToolRegistry(OfficeTools(fixture_bytes))


@pytest.fixture
def inputs():
    return load_inputs()


@pytest.fixture
def single_plan(inputs):
    return plan_one(inputs, "v7m4", "M0")
