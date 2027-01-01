"""The first principles (server_code/Principles.py) and their recordings. Same file in every course app (APP_MAKER/principles/kit).

    python tools/testing/test_principles.py      -> prints ALL OK, or the first failure
"""
import importlib
import os
import pathlib
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
_tmp = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(PROJECT / "server_code", _tmp / "app")
(_tmp / "app" / "__init__.py").write_text("")
os.environ["ANVIL_APP_YAML"] = str(PROJECT / "anvil.yaml")
sys.path[:0] = [str(HERE / "mock"), str(_tmp)]
import anvil.users  # noqa: E402

P = importlib.import_module("app.Principles")
anvil.users.CURRENT[0] = None
for s in P.SETS:
    d = P.principles_all(s["lang"])
    assert d["lang"] == s["lang"] and len(d["principles"]) >= 4 and len(d["tests"]) == 3
    assert all(p["lessons"] for p in d["principles"]) or len(s["pages"]) < len(d["principles"]), "every principle is trained somewhere"
    assert {x["kind"] for x in d["sort"]} == {"value", "rule", "principle"}
    whole = [r for r in P.Recordings.ROWS if r["page"] == d["recordings"]]
    assert len(whole) == len(d["principles"]) + 2, "the page is recorded: %d recordings" % len(whole)
    for page in s["pages"]:
        a = P.principle_for(page)
        assert a["found"] and a["say"] and a["here"] and a["lang"] == s["lang"], page
        rows = a["recording"]["rows"]
        assert len(rows) == 1 and rows[0]["lang"] == s["lang"] and not rows[0]["open"], "recorded, and only for buyers: " + page
for junk in (None, "", "no-such-page/1", {"a": 1}, 5):
    assert P.principle_for(junk) == {"found": False}
assert P.principles_all("xx")["lang"] == P.SETS[0]["lang"]
print("ALL OK")
