import json

from orb.compare import FIRST_TRADE, KEEP
from orb.data import synthetic
from orb.market import CONTRACTS
from orb.site import SLIPPAGE, build, write
from orb.strategy import Settings


def test_dashboard_numbers_agree_with_each_other(tmp_path):
    days = synthetic(FIRST_TRADE + 600).days
    split = FIRST_TRADE + 450
    setups = ({"range_minutes": 5, "target_r": 10.0, "stop": "midpoint"},)
    content = build(days, split, CONTRACTS["MNQ"], Settings(), setups=setups, learners=("linear",), workers=1)

    cut, stats = content["cut"], content["stats"]["chosen"]
    assert content["dates"][cut] == days[split].date.isoformat()
    assert len(content["dates"]) == len(content["chosen"]) == len(content["worst"]) == len(content["everything"])
    assert stats["early"]["net"] == round(sum(content["chosen"][:cut]))
    assert stats["later"]["net"] == round(sum(content["chosen"][cut:]))
    assert stats["early"]["trades"] + stats["later"]["trades"] == len(content["trades"])
    assert content["versions"] == len(KEEP)
    assert content["curves"]["linear"][0] == 0
    assert content["curves"]["linear"][-1] == round(sum(content["chosen"]))
    assert [c["cents"] for c in content["costs"]] == list(SLIPPAGE)
    assert content["costs"][0]["later"] == stats["later"]["net"]  # the headline uses the first level

    write(tmp_path / "docs" / "data.js", content)
    text = (tmp_path / "docs" / "data.js").read_text()
    assert json.loads(text.removeprefix("window.ORB = ").removesuffix(";\n")) == content
