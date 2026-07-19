#!/usr/bin/env python3
"""
KG-Walker QA Verification Script

Comprehensive quality verification for KG-Walker generated QA pairs.
Checks 11 dimensions across structural integrity, answer quality,
data accuracy, and content standards.

Usage:
    python3 verify_qa.py                          # verify default output
    python3 verify_qa.py --input custom_qa.json   # verify specific file
"""

import json, re, csv, os, sys, argparse
from collections import defaultdict
from typing import Optional

# ─── Config ─────────────────────────────────────────────────────

KG_DIR = "/app/chenlongbin/QA_generate/Graph_Rag/KG"
RATE_DIR = "/app/chenlongbin/QA_generate/Graph_Rag/rate_tables"
DEFAULT_INPUT = "/app/chenlongbin/QA_generate/KG_Walker/output/kg_walker_qa.json"

# ─── Data Loaders ──────────────────────────────────────────────

def load_kg():
    """Load KG entities, concepts, relations for evidence verification."""
    entities = {}
    for fname in ["global_entities_v3.json", "global_concepts_v3.json"]:
        fp = os.path.join(KG_DIR, fname)
        if os.path.exists(fp):
            with open(fp, encoding="utf-8") as f:
                for item in json.load(f):
                    name = item.get("name") or item.get("term", "")
                    entities[name] = item
    return entities

def load_premium_db():
    """Load all premium data from CSV rate tables."""
    db = {}
    plan_map = {
        "大中华增强保障_仅住院.csv": ("大中华增强保障", "仅住院"),
        "大中华增强保障_门诊住院.csv": ("大中华增强保障", "门诊&住院"),
        "国际增强保障_仅住院.csv": ("国际增强保障", "仅住院"),
        "国际增强保障_门诊住院.csv": ("国际增强保障", "门诊&住院"),
        "全球保障_仅住院.csv": ("全球保障", "仅住院"),
        "全球保障_门诊住院.csv": ("全球保障", "门诊&住院"),
    }
    for fn, (plan, cov) in plan_map.items():
        fp = os.path.join(RATE_DIR, fn)
        if not os.path.exists(fp):
            continue
        with open(fp, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                a = int(row["承保年龄"])
                if "全球" in plan:
                    for col, rk in [("非北京天津", "非北京、天津"), ("北京天津", "北京、天津")]:
                        v = row.get(col, "").strip()
                        if v.isdigit():
                            db[(plan, cov, rk, "含昂贵医院", a)] = int(v)
                else:
                    for col, rk, tier in [
                        ("非北京天津_不含昂贵医院", "非北京、天津", "不含昂贵医院"),
                        ("非北京天津_含昂贵医院", "非北京、天津", "含昂贵医院"),
                        ("北京天津_不含昂贵医院", "北京、天津", "不含昂贵医院"),
                        ("北京天津_含昂贵医院", "北京、天津", "含昂贵医院"),
                    ]:
                        v = row.get(col, "").strip()
                        if v.isdigit():
                            db[(plan, cov, rk, tier, a)] = int(v)
    return db


# ─── Check Functions ───────────────────────────────────────────

class Verifier:
    def __init__(self, qa_path: str):
        with open(qa_path, encoding="utf-8") as f:
            self.qa = json.load(f)
        self.kg = load_kg()
        self.premium_db = load_premium_db()
        self.results = {}
        self.issues = defaultdict(list)

    def run_all(self):
        """Run all checks and print report."""
        print("=" * 60)
        print("KG-Walker QA Verification")
        print(f"Input: {len(self.qa)} QA pairs")
        print("=" * 60)

        checks = [
            ("hop_distribution", "Hop Distribution (2/3/4 = 40/30/30%)", self.check_hop_distribution),
            ("min_hops", "Minimum Hops (all >= 2)", self.check_min_hops),
            ("evidence_in_kg", "Evidence Entities Exist in KG", self.check_evidence_kg),
            ("premium_accuracy", "Premium Numbers Match CSV", self.check_premium_accuracy),
            ("exhaustive_listing", "Exhaustive Listing (含/不含 options)", self.check_exhaustive_listing),
            ("forbidden_patterns", "Forbidden Patterns (no 请查阅/详见/etc)", self.check_forbidden_patterns),
            ("no_placeholders", "No Placeholder Values (X元)", self.check_no_placeholders),
            ("uses_provided_info", "Uses Provided Info (no re-asking)", self.check_uses_provided_info),
            ("image_markers", "Image Qs Have [page_X] Markers", self.check_image_markers),
            ("near_duplicates", "Near-Duplicate Detection", self.check_near_duplicates),
            ("question_naturalness", "Question Naturalness (basic checks)", self.check_question_naturalness),
        ]

        total_issues = 0
        for check_id, title, fn in checks:
            ok, count, detail = fn()
            self.results[check_id] = ok
            status = "✅" if ok else f"❌ ({count} issues)"
            print(f"\n  {status}  {title}")
            if detail:
                for d in detail[:5]:
                    print(f"         {d}")
                if len(detail) > 5:
                    print(f"         ... and {len(detail) - 5} more")
            if not ok:
                total_issues += count

        print(f"\n{'=' * 60}")
        passed = sum(1 for v in self.results.values() if v)
        total_checks = len(self.results)
        if total_issues == 0:
            print(f"✅ ALL {total_checks} CHECKS PASSED — QA set is ready.")
        else:
            print(f"❌ {total_checks - passed}/{total_checks} checks have {total_issues} total issues.")
        print("=" * 60)
        return total_issues == 0

    # ── Check 1: Hop Distribution ─────────────────────────────

    def check_hop_distribution(self):
        hd = defaultdict(int)
        for q in self.qa:
            hd[q["metadata"]["hops"]] += 1
        total = len(self.qa)
        t2, t3, t4 = hd.get(2, 0), hd.get(3, 0), hd.get(4, 0)
        detail = [f"2-hop={t2}({t2/total*100:.0f}%) 3-hop={t3}({t3/total*100:.0f}%) 4-hop={t4}({t4/total*100:.0f}%)"]
        # Allow ±5% tolerance
        ok = (abs(t2/total - 0.40) <= 0.05 and
              abs(t3/total - 0.30) <= 0.05 and
              abs(t4/total - 0.30) <= 0.05)
        count = 0 if ok else 1
        return ok, count, detail

    # ── Check 2: Minimum Hops ────────────────────────────────

    def check_min_hops(self):
        issues = []
        for q in self.qa:
            h = q["metadata"]["hops"]
            if h < 2:
                issues.append(f"{q['question_id']}: hops={h} < 2")
        return len(issues) == 0, len(issues), issues

    # ── Check 3: Evidence Entities in KG ────────────────────

    def check_evidence_kg(self):
        issues = []
        for q in self.qa:
            for ev in q.get("evidence", []):
                entity = ev.get("entity", "")
                if entity and entity not in self.kg:
                    issues.append(f"{q['question_id']}: entity '{entity[:60]}' not in KG")
        return len(issues) == 0, len(issues), issues

    # ── Check 4: Premium Accuracy ────────────────────────────

    def check_premium_accuracy(self):
        issues = []
        for q in self.qa:
            if q["metadata"]["question_category"] != "保费查询":
                continue
            age_m = re.search(r'(\d+)岁', q["question"])
            if not age_m:
                continue
            age = int(age_m.group(1))
            region = "北京、天津" if any(c in q["question"] for c in ["北京", "天津"]) else "非北京、天津"
            for plan in ["大中华增强保障", "国际增强保障", "全球保障"]:
                if plan in q["question"]:
                    break
            else:
                continue
            cov = "仅住院" if "只选住院" in q["question"] else "门诊&住院"
            nums = re.findall(r'([\d,]+)\s*元', q["answer"])
            if not nums:
                continue
            ans_num = int(nums[0].replace(",", ""))
            found = False
            for tier in ["不含昂贵医院", "含昂贵医院"]:
                key = (plan, cov, region, tier, age)
                if key in self.premium_db and self.premium_db[key] == ans_num:
                    found = True
                    break
            if not found:
                issues.append(f"{q['question_id']}: {age}岁 {plan} {cov} {region} → answer={ans_num}, no CSV match")
        return len(issues) == 0, len(issues), issues

    # ── Check 5: Exhaustive Listing ─────────────────────────

    def check_exhaustive_listing(self):
        issues = []
        for q in self.qa:
            if q["metadata"]["question_category"] != "保费查询":
                continue
            if "全球保障" in q["question"]:
                continue
            ans = q["answer"]
            if "不含昂贵医院" not in ans or "含昂贵医院" not in ans:
                issues.append(f"{q['question_id']}: missing 含/不含 options")
        return len(issues) == 0, len(issues), issues

    # ── Check 6: Forbidden Patterns ─────────────────────────

    def check_forbidden_patterns(self):
        forbidden = [
            ("请查阅", "请查阅"),
            ("详见", "详见"),
            ("记载在", "记载在"),
            ("请参考", "请参考"),
            ("如文件中所述", "如文件中所述"),
            ("该页", "该页"),
            ("该手册", "该手册"),
            ("请查看", "请查看"),
            ("请参阅", "请参阅"),
            (None, r'\[page_\d+'),   # regex: [page_X in text Qs
            (None, r'block_\d+'),     # regex: block_X in text Qs
        ]
        issues = []
        for q in self.qa:
            if q["metadata"]["question_category"] == "image":
                continue  # image Qs are allowed to have page markers
            ans = q["answer"]
            for pat, desc in forbidden:
                if pat is None:
                    if re.search(desc, ans):
                        issues.append(f"{q['question_id']}: regex '{desc}' found")
                        break
                else:
                    if pat in ans:
                        ctx = ans[max(0, ans.find(pat)-10):ans.find(pat)+len(pat)+10]
                        issues.append(f"{q['question_id']}: '{pat}' in \"...{ctx}...\"")
                        break
        return len(issues) == 0, len(issues), issues

    # ── Check 7: No Placeholders ────────────────────────────

    def check_no_placeholders(self):
        patterns = [r'\bX\s*元', r'约\s*X\b', r'X\s*元/年', r'约X']
        issues = []
        for q in self.qa:
            ans = q["answer"]
            for pat in patterns:
                if re.search(pat, ans):
                    issues.append(f"{q['question_id']}: placeholder pattern '{pat}'")
                    break
        return len(issues) == 0, len(issues), issues

    # ── Check 8: Uses Provided Info ─────────────────────────

    def check_uses_provided_info(self):
        issues = []
        for q in self.qa:
            ans = q["answer"]
            q_text = q["question"]
            if "建议您提供" in ans or "请提供您的" in ans:
                # Check if asking for info already in question
                if "年龄" in ans and re.search(r'\d+岁', q_text):
                    issues.append(f"{q['question_id']}: asks for age when given")
                if "地区" in ans and any(c in q_text for c in ["上海", "北京", "杭州", "深圳", "成都", "广州", "南京", "武汉", "重庆", "天津"]):
                    issues.append(f"{q['question_id']}: asks for region when given")
        return len(issues) == 0, len(issues), issues

    # ── Check 9: Image Qs Have Markers ──────────────────────

    def check_image_markers(self):
        img_qs = [q for q in self.qa if q["metadata"]["question_category"] == "image"]
        issues = []
        for q in img_qs:
            if "page_" not in q["answer"] and "[page_" not in q["answer"]:
                issues.append(f"{q['question_id']}: image Q missing page reference")
        return len(issues) == 0, len(issues), issues

    # ── Check 10: Near-Duplicates ────────────────────────────

    def check_near_duplicates(self):
        norms = {}
        issues = []
        for q in self.qa:
            qn = re.sub(r'\d+', 'N', q["question"])[:80]
            if qn in norms:
                issues.append(f"{q['question_id']} ≈ {norms[qn]}: \"{qn[:60]}...\"")
            else:
                norms[qn] = q["question_id"]
        # Near-duplicates are a warning, not a hard failure
        # But if > 20% of Qs are near-duplicates, flag it
        dup_rate = len(issues) / max(len(self.qa), 1)
        ok = dup_rate < 0.20
        if ok:
            return True, 0, []
        return False, len(issues), issues[:10]

    # ── Check 11: Question Naturalness ──────────────────────

    def check_question_naturalness(self):
        """Basic checks: no KG jargon in questions, scenario-based phrasing."""
        bad_starts = ["查询 ", "访问 ", "visit_", "Hop", "请查询", "请访问"]
        kg_jargon = ["MSH精选_", "费率表_", "2024MSH精选个人全球医疗保险计划书_",
                     "关系链", "KG节点", "visit_entity", "Hop1"]
        issues = []
        for q in self.qa:
            q_text = q["question"]
            for bs in bad_starts:
                if q_text.startswith(bs):
                    issues.append(f"{q['question_id']}: starts with '{bs}'")
                    break
            for kw in kg_jargon:
                if kw in q_text:
                    issues.append(f"{q['question_id']}: contains KG jargon '{kw}'")
                    break
        return len(issues) == 0, len(issues), issues


# ─── Main ──────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Verify KG-Walker QA pairs")
    parser.add_argument("--input", "-i", default=DEFAULT_INPUT,
                        help="Path to QA JSON file")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"ERROR: Input file not found: {args.input}")
        sys.exit(1)

    v = Verifier(args.input)
    ok = v.run_all()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
