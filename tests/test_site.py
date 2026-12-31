import json
from datetime import date

from orb.compare import FIRST_TRADE, KEEP
from orb.data import synthetic
from orb.market import CONTRACTS
from orb.site import SLIPPAGE, TARGETS, build, write
from orb.strategy import Settings


def test_dashboard_numbers_agree_with_each_other(tmp_path):
    days = synthetic(FIRST_TRADE + 600).days
    split = FIRST_TRADE + 450
    setups = ({"range_minutes": 5, "target_r": 10.0, "stop": "midpoint"},)
    content = build(days, split, CONTRACTS["MNQ"], Settings(fee_per_side=0), setups=setups, learners=("linear",), workers=1)

    cut, stats = content["cut"], content["stats"]["chosen"]
    assert content["dates"][cut] == days[split].date.isoformat()
    assert len(content["dates"]) == len(content["chosen"]) == len(content["worst"]) == len(content["everything"])
    assert stats["early"]["net"] == round(sum(content["chosen"][:cut]))
    assert stats["later"]["net"] == round(sum(content["chosen"][cut:]))
    assert stats["early"]["trades"] + stats["later"]["trades"] == len(content["trades"])
    for part in ("early", "later"):
        assert stats[part]["trades"] > 50  # otherwise everything here compares nothing with nothing
        everyday, mwf, tth = (content["days"][name][part] for name in ("all", "mwf", "tth"))
        assert everyday == stats[part]
        weekdays = [date.fromisoformat(content["dates"][i]).weekday() for i, _ in content["trades"] if (i < cut) == (part == "early")]
        assert mwf["trades"] == sum(d in (0, 2, 4) for d in weekdays)
        assert tth["trades"] == sum(d in (1, 3) for d in weekdays)
        assert abs(mwf["net"] + tth["net"] - everyday["net"]) <= 1  # each is rounded
    assert content["versions"] == len(KEEP)
    assert content["curves"]["linear"][0] == 0
    assert content["curves"]["linear"][-1] == round(sum(content["chosen"]))
    assert [t["target"] for t in content["targets"]] == list(TARGETS)
    assert [t["days"] for t in content["targets"] if t["used"]] == [content["days"]]
    assert content["targets"][0]["days"] != content["days"]
    assert [c["cents"] for c in content["costs"]] == list(SLIPPAGE)
    assert content["costs"][0]["later"] == stats["later"]["net"]  # the headline uses the first level

    write(tmp_path / "docs" / "data.js", content)
    text = (tmp_path / "docs" / "data.js").read_text()
    assert json.loads(text.removeprefix("window.ORB = ").removesuffix(";\n")) == content
