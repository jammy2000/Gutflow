# -*- coding: utf-8 -*-
"""수액실 시험:  cd wellbeing-iv/tests && python -m unittest discover"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import catalog as C  # noqa: E402
import engine as E   # noqa: E402
import server as SV  # noqa: E402


class CatalogTest(unittest.TestCase):
    cat = C.default_catalog()

    def test_merged_programs(self):
        """11-21: 같은 조합은 하나로 — 면역·갱년기 / 피로·감기 / 활력·숙취 / 백옥·간 / 어지러움 / 장염"""
        names = [self.cat["programs"][k]["name"] for k in self.cat["order"]]
        self.assertEqual(names, ["마운자로 동행 수액", "면역증강 · 갱년기", "피로회복 · 감기몸살", "활력 · 숙취회복",
                                 "백옥 · 간기능개선", "어지러움 (혈류개선)", "장염"])
        self.assertIn("gut", self.cat["later"])          # 장면역강화: 디펩티벤 입고 뒤
        for old in ["meno", "cold", "hangover", "liver"]:  # 이미 시작한 옛 코스도 열림
            self.assertIn(old, self.cat["programs"])
            self.assertNotIn(old, self.cat["order"])

    def test_no_duplicate_recipes(self):
        seen = {}
        for pk in self.cat["order"]:
            for tk, t in self.cat["programs"][pk]["tiers"].items():
                key = json.dumps(t["bags"], sort_keys=True)
                seen.setdefault(key, []).append((pk, tk))
        dups = [v for v in seen.values() if len(v) > 1 and len({p for p, _ in v}) > 1]
        # 겹쳐도 남기는 것: 장염(원장님 가격·홍보영상), 마운자로 동행(주 1회 주사와 같이 파는 상품)
        for v in dups:
            self.assertTrue({"gi", "glp1"} & {p for p, _ in v}, v)

    def test_glp1_four_week_rotation(self):
        """11-29: 매주 써프라민+삐콤, 1·3주 마늘/신데렐라, 2·4주 글루타치온+마그네슘+라노빈"""
        p = self.cat["programs"]["glp1"]
        self.assertTrue(all(o["per_week"] == 1 for o in p["course_options"]))
        t = p["tiers"]["basic"]
        self.assertEqual(len(t["rotation"]), 2)
        def keys(n):
            r = E.build_recipe("glp1", "basic", {"sbp": 120}, [], self.cat, n=n)
            return r, [[i["key"] for i in b["items"]] for b in r["bags"]], [b["base"] for b in r["bags"]]
        for n in [1, 3]:
            r, ks, bases = keys(n)
            self.assertEqual(bases[:2], ["SUP100", "NS100"])
            self.assertEqual(ks[0], ["bcx", "masi", "fursul"])     # 써프라민+삐콤+마시+마늘
            self.assertEqual(ks[1], ["thioctic"])                  # 신데렐라 단독
            self.assertIn("1·3주차", r["rotation_name"])
        r, ks, bases = keys(1)                                       # 1회차만: 라노빈 측관 + 비타민D 근육
        self.assertEqual(bases[2:], ["PUSH", "SHOT"])
        self.assertEqual(ks[2:], [["lanovin"], ["vitd_inj"]])
        r, ks, bases = keys(3)
        self.assertEqual(bases, ["SUP100", "NS100"])
        for n in [2, 4]:
            r, ks, bases = keys(n)
            self.assertEqual(bases, ["SUP100", "NS100"])           # 2백, 근육주사 없음
            self.assertEqual(ks, [["bcx", "masi"], ["vichi"]])
            self.assertIn("2·4주차", r["rotation_name"])
        t1 = E.emr_text({"total": 4}, {"n": 1, "vitals": {"sbp": 120}}, keys(1)[0])
        self.assertIn("정맥 측관: 라노빈 1A", t1)
        self.assertIn("피하/근육: 비타민D 주사 1A", t1)
        self.assertIn("2.5mg", p["shot"]["choices"])
        sups = [r["sup"] for r in E.oral_plan("glp1")["with"]]
        for k in ["protein", "creatine", "probiotic"]:
            self.assertIn(k, sups)

    def test_glp1_emr_has_dose_weight_and_week(self):
        r = E.build_recipe("glp1", "basic", {"sbp": 120}, [], self.cat, n=2)
        t = E.emr_text({"total": 4}, {"n": 2, "vitals": {"sbp": 120, "weight": "70.2", "glp1": "5mg"}}, r)
        self.assertIn("마운자로 5mg 피하주사", t)
        self.assertIn("BW 70.2kg", t)
        self.assertIn("2·4주차", t)

    def test_thioctic_alone(self):
        c, _, _ = E.mix_conflicts([{"base": "NS100", "add": [["thioctic", 1], ["fursul", 1]]}], self.cat)
        self.assertIn("ala_any", [x["rule"] for x in c])
        c, _, _ = E.mix_conflicts([{"base": "SUP100", "add": [["thioctic", 1]]}], self.cat)
        self.assertIn("carrier", [x["rule"] for x in c])

    def bags(self, pk, tk):
        return self.cat["programs"][pk]["tiers"][tk]["bags"]

    def test_base_rule(self):
        """기본 = N/S 100 한 백에 삐콤 + 마그네슘, 프리미엄 = 같은 백 + 써프라민 100 단독"""
        for pk in [k for k in self.cat["order"] if k != "glp1"]:   # 마운자로는 4주 순환(따로 시험)
            for tk, t in self.cat["programs"][pk]["tiers"].items():
                first = t["bags"][0]
                keys = [k for k, _ in first["add"]]
                self.assertEqual(first["base"], "NS100", (pk, tk))
                self.assertIn("bcx", keys, (pk, tk))
                self.assertIn("masi", keys, (pk, tk))
                sup = [b for b in t["bags"] if b["base"] == "SUP100"]
                if tk == "premium":
                    self.assertEqual(len(sup), 1, (pk, tk))
                    self.assertEqual(sup[0]["add"], [], (pk, tk))      # 써프라민은 단독
                else:
                    self.assertEqual(sup, [], (pk, tk))

    def test_vitc_separate_when_glutathione(self):
        for pk in self.cat["order"]:
            for tk, t in self.cat["programs"][pk]["tiers"].items():
                for b in t["bags"]:
                    keys = [k for k, _ in b["add"]]
                    self.assertFalse("vichi" in keys and "meritc" in keys, (pk, tk))
        keys = [[k for k, _ in b["add"]] for b in self.bags("vitality", "basic")]
        self.assertEqual(keys[1], ["meritc"])                             # C 따로 백

    def all_keys(self, pk, tk):
        return [k for b in self.bags(pk, tk) for k, _ in b["add"]]

    def test_additions(self):
        for pk in ["immune", "fatigue", "vitality"]:
            for tk in ["basic", "premium"]:
                self.assertIn("meritc", self.all_keys(pk, tk), pk)
        for pk in ["white", "vitality"]:
            for tk in ["basic", "premium"]:
                self.assertIn("vichi", self.all_keys(pk, tk), pk)
        self.assertEqual(dict(self.bags("white", "premium")[0]["add"])["vichi"], 2)   # 백옥 프리미엄 1200
        self.assertIn("jinko", self.all_keys("dizzy", "basic"))

    def test_no_laennec_yet(self):
        for pk in self.cat["order"]:
            for tk in self.cat["programs"][pk]["tiers"]:
                self.assertNotIn("laennec", self.all_keys(pk, tk), (pk, tk))

    def test_only_clinic_stock(self):
        stock = {"NS100", "SUP100", "SHOT", "PUSH", "meritc", "masi", "bcx", "lanovin", "fursul", "jinko", "vichi", "thioctic", "vitd_inj",
                 "dipeptiven", "laennec"}
        self.assertEqual(set(C.ING), stock)
        self.assertNotIn("hisi", C.ING)

    def test_b1_b12_added(self):
        """라노빈(B12)·푸르설타민(마늘주사)"""
        for pk in ["fatigue", "vitality"]:
            for tk in ["basic", "premium"]:
                self.assertIn("fursul", self.all_keys(pk, tk), pk)
        for tk in ["basic", "premium"]:
            self.assertIn("lanovin", self.all_keys("dizzy", tk))

    def test_lanovin_never_with_c_gsh_or_surpramin(self):
        for pk in self.cat["order"]:
            for tk, t in self.cat["programs"][pk]["tiers"].items():
                for b in t["bags"]:
                    keys = [k for k, _ in b["add"]]
                    if "lanovin" in keys:
                        self.assertNotIn("meritc", keys, (pk, tk))
                        self.assertNotIn("vichi", keys, (pk, tk))
                        self.assertNotEqual(b["base"], "SUP100", (pk, tk))

    def test_b1_check_removes_fursul(self):
        r = E.build_recipe("fatigue", "basic", {"sbp": 120}, ["b1x"])
        self.assertIn("fursul", [i["key"] for b in r["bags"] for i in b["items"] if i["removed"]])

    def test_requested_schedules(self):
        P = C.PROGRAMS
        self.assertEqual(P["gi"]["course_options"][0]["total"], 1)
        self.assertEqual(P["white"]["course_options"][0]["per_week"], 2)
        self.assertEqual((P["immune"]["course_options"][0]["total"], P["immune"]["course_options"][0]["per_week"]), (6, 2))

    def test_gi_prices_fixed_by_director(self):
        t = C.PROGRAMS["gi"]["tiers"]
        self.assertEqual((t["basic"]["price"], t["plus"]["price"], t["premium"]["price"]), (35000, 60000, 90000))

    def test_every_recipe_uses_known_ingredients(self):
        for pk, p in C.PROGRAMS.items():
            for tk, t in p["tiers"].items():
                for bag in t["bags"]:
                    self.assertTrue(C.ING[bag["base"]].get("base"), (pk, tk, bag["base"]))
                    for k, q in bag["add"]:
                        self.assertIn(k, C.ING, (pk, tk, k))
                        self.assertFalse(C.ING[k].get("base"))
                        self.assertGreater(q, 0)

    def test_every_program_continues_orally(self):
        for pk, p in C.PROGRAMS.items():
            plan = E.oral_plan(pk, subtype="D" if pk == "gut" else None)
            self.assertTrue(plan["with"] or plan["after"], pk)
            for r in plan["with"] + plan["after"]:
                self.assertIn(r["sup"], C.SUPPLEMENTS, (pk, r["sup"]))

    def test_gut_uses_dipeptiven_every_tier(self):
        for tk in C.PROGRAMS["gut"]["tiers"]:
            self.assertIn("dipeptiven", self.all_keys("gut", tk))

    def test_dipeptiven_carrier_ratio_ok_in_defaults(self):
        for pk, p in C.PROGRAMS.items():
            for tk in p["tiers"]:
                r = E.build_recipe(pk, tk, {"sbp": 120})
                self.assertFalse([w for w in r["warns"] if "바탕액" in w], (pk, tk, r["warns"]))

    def test_package_price(self):
        self.assertEqual(C.package_price(50000, 4, 10), 180000)
        self.assertEqual(C.package_price(35000, 1, 10), 35000)

    def test_overrides(self):
        cat = C.apply_overrides(C.default_catalog(),
                                {"programs": {"fatigue": {"tiers": {"basic": {"price": 55000}}}},
                                 "supplements": {"vitd": {"price": 15000}}, "package_discount": 20})
        self.assertEqual(cat["programs"]["fatigue"]["tiers"]["basic"]["price"], 55000)
        self.assertEqual(cat["supplements"]["vitd"]["price"], 15000)
        self.assertEqual(cat["package_discount"], 20)
        self.assertEqual(C.PROGRAMS["fatigue"]["tiers"]["basic"]["price"], 50000)  # 원본은 그대로

    def test_custom_ingredient(self):
        cat = C.apply_overrides(C.default_catalog(), {"ingredients": {"x_1": {
            "name": "라에넥", "unit": "A", "generic": "태반", "groups": ["placenta"]}}})
        self.assertEqual(cat["ingredients"]["x_1"]["name"], "라에넥")


class RecipeTest(unittest.TestCase):
    def names(self, r, removed=False):
        return [it["key"] for b in r["bags"] for it in b["items"] if it["removed"] == removed]

    def test_low_sbp_removes_magnesium(self):
        r = E.build_recipe("fatigue", "basic", {"sbp": 100})
        self.assertIn("masi", self.names(r, removed=True))
        r = E.build_recipe("fatigue", "basic", {"sbp": 101})
        self.assertIn("masi", self.names(r))

    def test_very_low_bp_stops(self):
        self.assertTrue(E.build_recipe("cold", "basic", {"sbp": 85})["stops"])

    def test_pregnancy_stops_and_removes_ginkgo(self):
        r = E.build_recipe("dizzy", "basic", {"sbp": 120}, ["preg"])
        self.assertTrue(r["stops"])
        self.assertIn("jinko", self.names(r, removed=True))

    def test_g6pd_removes_vitamin_c(self):
        r = E.build_recipe("cold", "basic", {"sbp": 120}, ["g6pd"])
        self.assertIn("meritc", self.names(r, removed=True))

    def test_renal_removes_surpramin_bag(self):
        r = E.build_recipe("fatigue", "premium", {"sbp": 120}, ["renal"])
        self.assertTrue(r["bags"][-1]["removed"])                         # 써프라민 백
        self.assertIn("masi", self.names(r, removed=True))
        cat = C.apply_overrides(C.default_catalog(), {"programs": {"gi": {"tiers": {"basic": {"bags": [
            {"base": "SUP100", "add": []}]}}}}})
        r = E.build_recipe("gi", "basic", {"sbp": 120}, ["renal"], cat)
        self.assertEqual(r["volume_ml"], 0)
        self.assertTrue(any("모두 빠짐" in w for w in r["warns"]))

    def test_sulfite_removes_bcomplex_and_surpramin(self):
        r = E.build_recipe("fatigue", "premium", {"sbp": 120}, ["sulfite"])
        self.assertTrue(r["bags"][-1]["removed"])
        self.assertIn("bcx", self.names(r, removed=True))

    def test_anticoag_removes_ginkgo(self):
        r = E.build_recipe("dizzy", "premium", {"sbp": 120}, ["anticoag"])
        self.assertIn("jinko", self.names(r, removed=True))

    def test_dipeptiven_weight_limit(self):
        r = E.build_recipe("gut", "premium", {"sbp": 120, "weight": 15})
        self.assertTrue(any("한도" in w for w in r["warns"]))
        r = E.build_recipe("gut", "premium", {"sbp": 120, "weight": 60})
        self.assertFalse(any("한도" in w for w in r["warns"]))

    def test_donation_removes_laennec_when_added(self):
        cat = C.apply_overrides(C.default_catalog(), {"programs": {"meno": {"tiers": {"basic": {"bags": [
            {"base": "NS100", "add": [["bcx", 1], ["masi", 5]]}, {"base": "SHOT", "add": [["laennec", 2]]}]}}}}})
        r = E.build_recipe("meno", "basic", {"sbp": 120}, ["donate"], cat)
        self.assertIn("laennec", self.names(r, removed=True))

    def test_notices(self):
        r = E.build_recipe("fatigue", "basic", {"sbp": 120})
        self.assertTrue(any("비타민C" in n for n in r["notices"]))

    def test_slow_check(self):
        base = E.build_recipe("cold", "basic", {"sbp": 120})["minutes"]
        r = E.build_recipe("cold", "basic", {"sbp": 120}, ["first"])
        self.assertEqual(r["minutes"], int(round(base * 1.5)))

    def test_volume(self):
        r = E.build_recipe("white", "basic", {"sbp": 120})
        self.assertEqual(r["volume_ml"], 100 + 2 + 5)
        r = E.build_recipe("white", "premium", {"sbp": 120})
        self.assertEqual(r["volume_ml"], 100 + 2 + 5 + 100)


class MixTest(unittest.TestCase):
    """같이 섞으면 안 되는 조합"""
    cat = C.default_catalog()

    def conf(self, bags):
        return E.mix_conflicts(bags, self.cat)

    def test_defaults_have_no_forbidden_pairs(self):
        self.assertEqual(E.check_catalog(self.cat), [])

    def test_vitc_with_b12(self):
        c, _, ids = self.conf([{"base": "NS100", "add": [["meritc", 10], ["lanovin", 1]]}])
        self.assertEqual([x["rule"] for x in c], ["vitc_b12"])
        self.assertIn("vitc_b12", ids)

    def test_split_bags_ok_but_rule_listed(self):
        c, _, ids = self.conf([{"base": "NS100", "add": [["meritc", 10]]},
                               {"base": "NS100", "add": [["lanovin", 1]]}])
        self.assertEqual(c, [])
        self.assertIn("vitc_b12", ids)  # 옆 칸에서 강조

    def test_mg_with_bicarbonate_products(self):
        c, notes, _ = self.conf([{"base": "NS100", "add": [["masi", 10], ["vichi", 1], ["bcx", 1]]}])
        self.assertEqual(c, [])                                   # 11-21: 삐콤·비치라이트·Mg 같은 백 가능
        self.assertIn("mg_bicarb", [x["rule"] for x in notes])
        c, _, _ = self.conf([{"base": "NS100", "add": [["vichi", 1], ["meritc", 20]]}])
        self.assertIn("gsh_vitc", [x["rule"] for x in c])        # 비치라이트 × C 는 금지
        c, notes, _ = self.conf([{"base": "NS100", "add": [["masi", 10], ["meritc", 10]]}])
        self.assertEqual(c, [])                                   # 11-20: 같은 백 가능(주의)
        self.assertIn("mg_vitc", [x["rule"] for x in notes])

    def test_gsh_with_b12(self):
        c, _, _ = self.conf([{"base": "NS100", "add": [["vichi", 1], ["lanovin", 1]]}])
        self.assertIn("gsh_b12", [x["rule"] for x in c])

    def test_surpramin_with_b12(self):
        c, _, _ = self.conf([{"base": "SUP100", "add": [["lanovin", 1]]}])
        self.assertIn("aa_b12", [x["rule"] for x in c])

    def test_dipeptiven_alone_in_amino_acid(self):
        c, _, _ = self.conf([{"base": "SUP100", "add": [["dipeptiven", 20], ["bcx", 1]]}])
        self.assertIn("dipep_any", [x["rule"] for x in c])
        c, _, _ = self.conf([{"base": "NS100", "add": [["dipeptiven", 20]]}])
        self.assertIn("carrier", [x["rule"] for x in c])
        c, _, _ = self.conf([{"base": "SUP100", "add": [["dipeptiven", 20]]}])
        self.assertEqual(c, [])

    def test_ginkgo_alone(self):
        c, _, _ = self.conf([{"base": "NS100", "add": [["jinko", 1], ["masi", 10]]}])
        self.assertIn("ginkgo_any", [x["rule"] for x in c])

    def test_care_rule_is_note_not_conflict(self):
        c, notes, _ = self.conf([{"base": "SUP100", "add": [["bcx", 1]]}])
        self.assertEqual(c, [])
        self.assertIn("aa_bcx", [x["rule"] for x in notes])

    def test_dipeptiven_ratio(self):
        cat = C.apply_overrides(C.default_catalog(),
                                {"programs": {"gut": {"tiers": {"basic": {"bags": [
                                    {"base": "SUP100", "add": [["dipeptiven", 30]]}]}}}}})
        r = E.build_recipe("gut", "basic", {"sbp": 120}, [], cat)
        self.assertTrue(any("바탕액" in w for w in r["warns"]))

    def test_recipe_reports_conflict_after_bad_edit(self):
        cat = C.apply_overrides(C.default_catalog(),
                                {"programs": {"cold": {"tiers": {"basic": {"bags": [
                                    {"base": "NS100", "add": [["meritc", 20], ["lanovin", 1]]}]}}}}})
        r = E.build_recipe("cold", "basic", {"sbp": 120}, [], cat)
        self.assertTrue(r["conflicts"])
        self.assertTrue(E.check_catalog(cat))


class MathTest(unittest.TestCase):
    def test_drip(self):
        d = E.drip(250, 50, 20)
        self.assertEqual(d["gtt_per_min"], 100)
        self.assertEqual(d["ml_per_hr"], 300)
        self.assertEqual(E.drip(0, 10)["gtt_per_min"], 0)

    def test_plan_dates(self):
        self.assertEqual(E.plan_dates("2026-11-16", 4, 2), ["2026-11-16", "2026-11-19", "2026-11-23", "2026-11-26"])
        self.assertEqual(E.plan_dates("2026-11-16", 3, 1), ["2026-11-16", "2026-11-23", "2026-11-30"])
        self.assertEqual(E.plan_dates("2026-11-16", 1, 0), ["2026-11-16"])

    def test_next_due(self):
        self.assertEqual(E.next_due([], "2026-11-16", 4, 2), "2026-11-16")
        self.assertEqual(E.next_due(["2026-11-16"], "2026-11-16", 4, 2), "2026-11-19")
        self.assertIsNone(E.next_due(["2026-11-16"], "2026-11-16", 1, 0))

    def test_ibs(self):
        self.assertEqual(E.ibs_sss(50, 5, 50, 50, 50)["total"], 250)
        self.assertEqual(E.ibs_sss(50, 5, 50, 50, 50)["grade"], "중간")
        self.assertEqual(E.ibs_subtype(30, 10), "C")
        self.assertEqual(E.ibs_subtype(10, 40), "D")
        self.assertEqual(E.ibs_subtype(30, 40), "M")
        self.assertEqual(E.ibs_subtype(10, 10), "U")

    def test_gut_oral_by_subtype(self):
        c = [r["sup"] for r in E.oral_plan("gut", subtype="C")["with"]]
        d = [r["sup"] for r in E.oral_plan("gut", subtype="D")["with"]]
        self.assertIn("psyllium", c)
        self.assertIn("probiotic_d", d)
        self.assertNotIn("psyllium", d)
        self.assertIn("glutamine", c)
        self.assertIn("peppermint", [r["sup"] for r in E.oral_plan("gut", subtype="D", focus=["pain"])["after"]])

    def test_own_product_switch(self):
        """기획 v0.1: 자체 제품이 「판매중」이 되면 시판 대신 자체 제품 (홍길동 마운자로 가짜 코스)"""
        sups = [r["sup"] for r in E.oral_plan("glp1")["with"]]
        self.assertIn("protein", sups)                    # 개발중 → 시판 그대로
        cat = C.apply_overrides(C.default_catalog(), {"supplements": {"wb_m": {"own_status": "판매중"},
                                                                       "wb_v": {"own_status": "판매중"}}})
        w = E.oral_plan("glp1", cat)["with"]
        ks = [r["sup"] for r in w]
        self.assertIn("wb_m", ks)
        self.assertNotIn("protein", ks)
        self.assertNotIn("creatine", ks)                  # 단백질·크레아틴 → 근육 지킴 하나로
        self.assertEqual(ks.count("wb_m"), 1)
        self.assertIn("wb_v", ks)                         # 행 own: 마운자로 B군 → 멀티
        self.assertEqual([r["from"] for r in w if r["sup"] == "wb_m"], ["protein"])
        # 피로 프로그램의 B군은 보충제 기본 own(wb_b) — 개발중이면 그대로
        self.assertIn("bcomplex", [r["sup"] for r in E.oral_plan("fatigue", cat)["with"]])

    def test_glp1_probiotic_optional_and_g03(self):
        w = {r["sup"]: r for r in E.oral_plan("glp1")["with"]}
        self.assertTrue(w["probiotic"]["optional"])       # P-08: 장 불편이 있을 때만
        self.assertTrue(w["iron"]["optional"])
        # 홍마루(장염 뒤) — 중심정맥관 등 → 보울라디 빼기
        after = [r["sup"] for r in E.oral_plan("gi", checks=["probio_risk"])["after"]]
        self.assertNotIn("probiotic_d", after)
        self.assertIn("probiotic_d", [r["sup"] for r in E.oral_plan("gi")["after"]])
        self.assertIn("vitd", [r["sup"] for r in E.oral_plan("gut", subtype="D")["with"]])

    def test_emr_width(self):
        r = E.build_recipe("dizzy", "premium", {"sbp": 98})
        t = E.emr_text({"total": 4}, {"n": 1, "vitals": {"sbp": 98, "dbp": 60}, "start_time": "10:00",
                                      "end_time": "10:45", "reactions": ["혈관통"]}, r)
        for line in t.split("\n"):
            self.assertLessEqual(E._w(line), E.EMR_WIDTH, line)
        self.assertIn("45분", t)
        self.assertIn("제외: 마시주", t)
        self.assertIn("2) N/S 100mL + 진코발", t)
        self.assertIn("3) 써프라민 100mL", t)


class AppTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = SV.App(SV.DB(os.path.join(self.tmp.name, "t.sqlite3")))
        self.pid = self.app.add_patient({"chart_no": "S0001", "name": "홍길동"})["id"]

    def tearDown(self):
        self.tmp.cleanup()

    def test_course_flow_to_oral(self):
        cid = self.app.add_course(self.pid, {"program": "fatigue", "tier": "basic", "start_date": "2026-11-16"})["id"]
        co = self.app.course(cid)
        self.assertEqual(co["total"], 4)
        self.assertEqual(co["price"], 180000)
        for i, d in enumerate(["2026-11-16", "2026-11-19", "2026-11-23", "2026-11-26"]):
            res = self.app.add_session(cid, {"vitals": {"sbp": 120}, "d": d})
            self.assertEqual(res["n"], i + 1)
        self.assertEqual(self.app.course(cid)["status"], "경구유지")
        with self.assertRaises(ValueError):
            self.app.add_session(cid, {"vitals": {"sbp": 120}})

    def test_stop_needs_doctor(self):
        cid = self.app.add_course(self.pid, {"program": "cold", "tier": "basic"})["id"]
        with self.assertRaises(ValueError):
            self.app.add_session(cid, {"vitals": {"sbp": 120}, "checks": ["preg"]})
        res = self.app.add_session(cid, {"vitals": {"sbp": 120}, "checks": ["preg"], "doctor_ok": True})
        self.assertEqual(res["n"], 1)

    def test_session_records_removed(self):
        cid = self.app.add_course(self.pid, {"program": "cold", "tier": "basic"})["id"]
        res = self.app.add_session(cid, {"vitals": {"sbp": 95}})
        self.assertIn("마시주", res["emr"])
        s = self.app.course(cid)["sessions"][0]
        self.assertTrue(s["recipe"]["removed"])

    def test_delete_session_renumbers(self):
        cid = self.app.add_course(self.pid, {"program": "immune", "tier": "premium", "start_date": "2026-11-16"})["id"]
        ids = [self.app.add_session(cid, {"vitals": {"sbp": 120}, "d": d})["id"]
               for d in ["2026-11-16", "2026-11-19", "2026-11-23"]]
        self.app.delete_session(ids[0])
        self.assertEqual([s["n"] for s in self.app.course(cid)["sessions"]], [1, 2])

    def test_gut_course_scores_and_refill_board(self):
        cid = self.app.add_course(self.pid, {"program": "gut", "tier": "basic", "subtype": "C",
                                             "focus": ["pain"], "start_date": "2026-11-16",
                                             "meds": "리나클로타이드"})["id"]
        co = self.app.course(cid)
        sups = [r["sup"] for r in co["oral_plan"]["with"]]
        self.assertIn("psyllium", sups)
        s = self.app.add_score(cid, {"d": "2026-11-16", "detail": {"pain": 60, "pain_days": 6, "bloat": 50,
                                                                   "bowel_unsat": 70, "life": 60}})
        self.assertEqual(s["value"], 300)
        self.assertEqual(s["grade"], "심함")
        self.app.add_oral(cid, {"sup": "glutamine", "packs": 1, "d": "2026-11-16"})
        b = self.app.board(days=7, on="2026-12-12")
        self.assertTrue(any(r["sup"] == "glutamine" for r in b["refill"]))
        self.assertTrue(any(r["course_id"] == cid for r in b["due"]))  # 4회 중 0회 → 지남
        self.assertTrue(any(r["week"] == 4 for r in b["followup"]))

    def test_change_subtype_rebuilds_plan(self):
        cid = self.app.add_course(self.pid, {"program": "gut", "tier": "basic", "subtype": "C"})["id"]
        self.app.update_course(cid, {"subtype": "D"})
        sups = [r["sup"] for r in self.app.course(cid)["oral_plan"]["with"]]
        self.assertIn("probiotic_d", sups)
        self.assertNotIn("psyllium", sups)

    def test_settings_override_price(self):
        self.app.set_catalog({"programs": {"dizzy": {"tiers": {"basic": {"price": 47000}}}}})
        cid = self.app.add_course(self.pid, {"program": "dizzy", "tier": "basic", "option": 0})["id"]
        self.assertEqual(self.app.course(cid)["price"], 47000)
        cat = self.app.set_catalog({"reset": True})
        self.assertEqual(cat["programs"]["dizzy"]["tiers"]["basic"]["price"], 50000)

    def test_tier_must_exist_for_program(self):
        with self.assertRaises(ValueError):
            self.app.add_course(self.pid, {"program": "fatigue", "tier": "plus"})
        self.assertTrue(self.app.add_course(self.pid, {"program": "gi", "tier": "plus"})["id"])

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            self.app.add_patient({"name": "x"})
        with self.assertRaises(ValueError):
            self.app.add_course(self.pid, {"program": "nope"})
        with self.assertRaises(KeyError):
            self.app.add_course(9999, {"program": "gi"})


class HttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        app = SV.App(SV.DB(os.path.join(cls.tmp.name, "h.sqlite3")))
        cls.srv = SV.ThreadingHTTPServer(("127.0.0.1", 0), SV.make_handler(app))
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def req(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data, method=method,
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r) as f:
                return f.status, f.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_index_and_api(self):
        code, body = self.req("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("웰빙내과 수액실".encode(), body)
        code, body = self.req("GET", "/api/catalog")
        self.assertEqual(json.loads(body)["programs"]["gi"]["name"], "장염")
        code, body = self.req("POST", "/api/preview", {"program": "gi", "tier": "plus", "vitals": {"sbp": 99}})
        j = json.loads(body)
        self.assertEqual(code, 200)
        self.assertGreater(j["drip"]["gtt_per_min"], 0)
        code, body = self.req("POST", "/api/patients", {"name": "x"})
        self.assertEqual(code, 400)
        code, _ = self.req("GET", "/api/nothing")
        self.assertEqual(code, 404)


if __name__ == "__main__":
    unittest.main()
