from collections import Counter
from datetime import date
import random
import pytest
from app.planner import allocate, AllocationError

START=date(2026,12,7)

def dish(id,slot="any"):
    return {"id":id,"default_slot":slot}

@pytest.mark.parametrize("days",[7,21])
def test_preserves_selection_and_slots(days):
    dishes=[dish(i,"lunch" if i<days//2 else "dinner" if i<days else "any") for i in range(days*2)]
    result=allocate(dishes,START,days,random.Random(42))
    assert Counter(i["dish_id"] for i in result["items"])==Counter(d["id"] for d in dishes)
    assert len({(i["date"],i["slot"]) for i in result["items"]})==days*2
    assert all(dishes[i["dish_id"]]["default_slot"] in (i["slot"],"any") for i in result["items"])
    assert result["repetitions"]==0

def test_avoids_adjacent_days_with_repeated_dishes():
    dishes=[dish(i) for i in range(7) for _ in range(2)]
    result=allocate(dishes,START,7,random.Random(42))
    assert result["repetitions"]==0

def test_impossible_repetition_is_reported():
    assert allocate([dish(1)]*14,START,7,random.Random(1))["repetitions"]>0

@pytest.mark.parametrize("dishes,start",[
    ([dish(1)]*15,START),
    ([dish(1,"lunch")]*8+[dish(2)]*6,START),

])
def test_rejects_invalid_plan(dishes,start):
    with pytest.raises(AllocationError):
        allocate(dishes,start,7)

def test_incomplete_non_monday_preferences():
    result=allocate([dish(1,"lunch")|{"rules":{"weekdays":[5]}},dish(2)|{"rules":{"first_days":1}}],date(2026,12,8),7,random.Random(3))
    assert len(result["items"])==2 and result["rule_violations"]==0
    assert next(i for i in result["items"] if i["dish_id"]==1)["date"]=="2026-12-12"
    assert next(i for i in result["items"] if i["dish_id"]==2)["date"]=="2026-12-08"

@pytest.mark.parametrize("days",[7,21])
def test_partial_fills_earliest_compatible_days(days):
    for seed in range(10):
        result=allocate([dish(1,"lunch"),dish(2,"lunch"),dish(3),dish(4),dish(5)],START,days,random.Random(seed))
        assert [i["date"] for i in result["items"]]==["2026-12-07"]*2+["2026-12-08"]*2+["2026-12-09"]
        assert result["rule_violations"]==0
