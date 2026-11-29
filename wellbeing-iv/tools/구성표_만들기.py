# -*- coding: utf-8 -*-
"""프로그램 자료 → 「맞춤 영양수액 구성표」 docx 다시 만들기 (구성표 docx + 한장정리 docx)

  cd wellbeing-iv
  python tools/구성표_만들기.py          (node 와 npm docx 패키지 필요)
"""
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import catalog as C  # noqa: E402
import engine as E   # noqa: E402

cat = C.default_catalog()
for k in cat["order"]:
    p = cat["programs"][k]
    for t, T in p["tiers"].items():
        r = E.build_recipe(k, t, {"sbp": 120}, [], cat)
        T["volume_ml"] = r["volume_ml"]
        T["bag_min"] = [b["minutes"] for b in r["bags"]]
        if T.get("rotation"):   # 회차마다 바뀌는 조제(마운자로 4주 순환)
            T["rot_info"] = []
            for i, rot in enumerate(T["rotation"]):
                rr = E.build_recipe(k, t, {"sbp": 120}, [], cat, n=i + 1 + len(T["rotation"]))  # 1회차 추가분 빼고
                T["rot_info"].append({"name": rot["name"], "bags": rot["bags"], "volume_ml": rr["volume_ml"],
                                      "min": rr["minutes"], "bag_min": [b["minutes"] for b in rr["bags"]]})
    p["oral_plan"] = E.oral_plan(k, cat)
with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
    json.dump(cat, f, ensure_ascii=False)
out = os.path.join(ROOT, "웰빙내과_맞춤영양수액_구성표.docx")
subprocess.check_call(["node", os.path.join(HERE, "make_docx.js"), f.name, out])
one = os.path.join(ROOT, "웰빙내과_맞춤영양수액_한장정리.docx")
subprocess.check_call(["node", os.path.join(HERE, "one_page.js"), f.name, one])
os.unlink(f.name)
