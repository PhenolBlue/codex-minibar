import runpy, pathlib
m=runpy.run_path(str(pathlib.Path(__file__).with_name("stats.py")))
def win(duration, used):
    return dict(window_minutes=duration, used_percent=used, resets_at=500)
for i,plan in enumerate(("plus","prolite","pro","promax"),1):
    m["record_limits"](i, dict(limit_id="codex",plan_type=plan,primary=win(300,18),secondary=win(10080,55)))
    assert m["remaining"](100)==(["82%","45%"] if plan=="plus" else ["45%"])
assert m["remaining"](501)==["—"]
