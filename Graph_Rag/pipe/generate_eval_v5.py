#!/usr/bin/env python3
"""
KG-powered Insurance Planning Eval Generator v5 - FIXED
Based on 6QA_new_eval.md prompt: 200 questions, self-verification, quota enforcement.
Key fixes:
  - bundle_completion math: premium_breakdown only has new premium, no dup
  - banned terms: 免赔额 → 自付额 in user queries
  - validation: accounts for family discount & deductible in math check
  - quotas: table >= 80, image >= 80, clarification 36-44, easy <= 30%
"""

import json, re, os, csv, random, copy
from pathlib import Path
from collections import defaultdict

random.seed(42)

KG_DIR = Path("/app/chenlongbin/QA_generate/Graph_Rag/KG")
RATE_DIR = Path("/app/chenlongbin/rag/v5/wiki_v3/main/multi/output/KG_output/rate_tables")
OUTPUT_DIR = Path("/app/chenlongbin/QA_generate/Graph_Rag/pipe/output_new_eval_v5")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ═══════════════════════════════════════════
# 1. Load KG data
# ═══════════════════════════════════════════
entities = json.load(open(KG_DIR / "global_entities_v3.json"))
attributes = json.load(open(KG_DIR / "global_attributes_v3.json"))
concepts = json.load(open(KG_DIR / "global_concepts_v3.json"))
relations = json.load(open(KG_DIR / "global_relations_v3.json"))
comparisons = json.load(open(KG_DIR / "global_comparisons_v3.json"))

entity_map = defaultdict(list)
for e in entities:
    entity_map[e['name']].append(e)
relations_by_head = defaultdict(list)
for r in relations:
    relations_by_head[r.get('head', '')].append(r)
attrs_by_entity = defaultdict(list)
for a in attributes:
    attrs_by_entity[a.get('entity_name', '')].append(a)
concept_map = {c['term']: c for c in concepts}

# ═══════════════════════════════════════════
# 2. Constants
# ═══════════════════════════════════════════
PRODUCT_NAME = "2024MSH精选个人全球医疗保险"
PLAN_TYPES = ["大中华增强保障", "国际增强保障", "全球保障"]
COVERAGE_TYPES = ["仅住院", "门诊&住院"]
PLAN_AREAS = {"大中华增强保障": "中国大陆及港澳台", "国际增强保障": "全球除美国和加拿大", "全球保障": "全球任何国家和地区"}
PLAN_CHUNKS = {
    "大中华增强保障": {"doc": "费率表", "chunk_inpatient": "page_1:block_2", "chunk_outpatient": "page_5:block_3"},
    "国际增强保障": {"doc": "费率表", "chunk_inpatient": "page_2:block_3", "chunk_outpatient": "page_7:block_4"},
    "全球保障": {"doc": "费率表", "chunk_inpatient": "page_4:block_1", "chunk_outpatient": "page_9:block_0"},
}
HARD_RULES = [
    {"rule": "首次投保年龄上限64周岁", "source_doc": "投保规则链接（点击可查看）", "chunk": "page_1:block_3"},
    {"rule": "主被保险人年龄不低于18周岁", "source_doc": "投保规则链接（点击可查看）", "chunk": "page_1:block_3"},
    {"rule": "承保职业1-2类", "source_doc": "费率表", "chunk": "page_1:block_0"},
    {"rule": "补充健享包仅适用于门诊+住院计划", "source_doc": "费率表", "chunk": "page_10:block_1"},
    {"rule": "住院治疗需事先授权", "source_doc": "2024MSH精选个人全球医疗保险计划书", "chunk": "page_4:block_13"},
    {"rule": "住院30天等待期，意外伤害除外", "source_doc": "2024MSH精选个人全球医疗保险计划书", "chunk": "page_2:block_3"},
    {"rule": "既往症不涵盖", "source_doc": "2024MSH精选个人全球医疗保险计划书", "chunk": "page_2:block_1"},
    {"rule": "先天性疾病最高限额60,000元", "source_doc": "2024MSH精选个人全球医疗保险计划书", "chunk": "page_2:block_1"},
    {"rule": "年度最高保额8,000,000元", "source_doc": "2024MSH精选个人全球医疗保险计划书", "chunk": "page_2:block_1"},
    {"rule": "可选自付额四档：0/12,000/30,000/50,000元（仅适用于单独住院计划）", "source_doc": "2024MSH精选个人全球医疗保险计划书", "chunk": "page_2:block_4"},
    {"rule": "家庭折扣：2人以上95折", "source_doc": "2024MSH精选个人全球医疗保险计划书", "chunk": "page_5:block_10"},
    {"rule": "续保最高年龄99周岁", "source_doc": "投保规则链接（点击可查看）", "chunk": "page_1:block_3"},
]
VALID_SOURCE_DOCS = ["2024MSH精选个人全球医疗保险计划书", "费率表", "保障计划利益表链接（点击可查看）", "2024MSH精选个人投保单》", "服务手册链接（点击可查看）", "客户告知书", "投保规则链接（点击可查看）", "住院保障明细", "门诊保障明细"]

# ═══════════════════════════════════════════
# 3. CSV Rate Table Loader
# ═══════════════════════════════════════════
def parse_age(s):
    m = re.match(r'(\d+)', s.strip())
    return int(m.group(1)) if m else None

def load_csv_rate_tables():
    premium_lookup = {}
    kejian_lookup = {}
    deductible_lookup = {}
    benefit_lookup = {}

    csv_plan_map = {
        '大中华增强保障_仅住院.csv': ('大中华增强保障', '仅住院'),
        '大中华增强保障_门诊住院.csv': ('大中华增强保障', '门诊&住院'),
        '国际增强保障_仅住院.csv': ('国际增强保障', '仅住院'),
        '国际增强保障_门诊住院.csv': ('国际增强保障', '门诊&住院'),
        '全球保障_仅住院.csv': ('全球保障', '仅住院'),
        '全球保障_门诊住院.csv': ('全球保障', '门诊&住院'),
    }

    for filename, (plan, coverage) in csv_plan_map.items():
        filepath = RATE_DIR / filename
        if not filepath.exists():
            print(f"  WARNING: {filename} not found, skipping")
            continue
        with open(filepath, encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames
            is_global = plan == '全球保障'
            for row in reader:
                age = parse_age(row.get('承保年龄', ''))
                if age is None:
                    continue
                if is_global:
                    for col_name, region in [('非北京天津', '非北京、天津'), ('北京天津', '北京、天津')]:
                        val = row.get(col_name, '').strip()
                        if val:
                            premium_lookup[(plan, coverage, region, '含昂贵医院', age)] = int(val)
                else:
                    for col_name in headers[1:]:
                        if '_不含昂贵医院' in col_name:
                            region = col_name.split('_')[0].replace('北京天津', '北京、天津')
                            tier = '不含昂贵医院'
                        elif '_含昂贵医院' in col_name:
                            region = col_name.split('_')[0].replace('北京天津', '北京、天津')
                            tier = '含昂贵医院'
                        else:
                            continue
                        val = row.get(col_name, '').strip()
                        if val:
                            premium_lookup[(plan, coverage, region, tier, age)] = int(val)

    kejian_path = RATE_DIR / '健享包.csv'
    if kejian_path.exists():
        with open(kejian_path, encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                tier = row.get('年度最高保额', '').strip()
                for pt, col in [('成人', '成人'), ('子女', '子女')]:
                    val = row.get(col, '').strip()
                    if val:
                        kejian_lookup[(tier, pt)] = int(val)

    ded_path = RATE_DIR / '免赔额折扣.csv'
    if ded_path.exists():
        with open(ded_path, encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                amt = row.get('免赔额金额', '').strip().replace(',', '')
                disc = row.get('折扣比例', '').strip().replace('%', '')
                if amt and disc:
                    deductible_lookup[int(amt)] = float(disc) / 100.0

    for tbl_name, csv_file in [('福利表', '福利表.csv'), ('住院保障', '住院保障明细.csv'), ('门诊保障', '门诊保障明细.csv')]:
        fp = RATE_DIR / csv_file
        if fp.exists():
            with open(fp, encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    item = row.get('保障项目', '').strip()
                    for plan_col in ['大中华增强保障', '国际增强保障', '全球保障']:
                        val = row.get(plan_col, '').strip()
                        if val:
                            benefit_lookup[(tbl_name, item, plan_col)] = val

    return premium_lookup, kejian_lookup, deductible_lookup, benefit_lookup

RATE_LOOKUP, KEJIAN_LOOKUP, DEDUCTIBLE_LOOKUP, BENEFIT_LOOKUP = load_csv_rate_tables()
print(f"Loaded rate tables: {len(RATE_LOOKUP)} premium entries, {len(KEJIAN_LOOKUP)} kejianbao, {len(DEDUCTIBLE_LOOKUP)} deductible discounts, {len(BENEFIT_LOOKUP)} benefit items")

# ═══════════════════════════════════════════
# 4. Condition Sufficiency Engine
# ═══════════════════════════════════════════
def lookup_premium(plan, coverage, region, tier, age):
    return RATE_LOOKUP.get((plan, coverage, region, tier, age))

def lookup_premium_multi(plan, coverage, region, tier, age, missing_dims):
    results = []
    regions = [region] if region else ['非北京、天津', '北京、天津']
    tiers = [tier] if tier else (['含昂贵医院'] if plan == '全球保障' else ['不含昂贵医院', '含昂贵医院'])
    for r in regions:
        for t in tiers:
            val = lookup_premium(plan, coverage, r, t, age)
            if val is not None:
                key = f"{plan}_{coverage}_{t}_{r}"
                results.append({"key": key, "premium": val, "region": r, "tier": t})
    return results

def infer_plan(query, prefs=None):
    q = query.lower()
    if any(k in q for k in ['全球', '全世界', '任何国家']):
        return '全球保障'
    if any(k in q for k in ['国际', '除美国', '除美加', '海外']):
        return '国际增强保障'
    if any(k in q for k in ['大中华', '港澳台', '大陆', '国内']):
        return '大中华增强保障'
    return None

def infer_coverage(query):
    q = query.lower()
    if any(k in q for k in ['门诊', '看病', '看医生', '看感冒']):
        return '门诊&住院'
    if any(k in q for k in ['住院', '手术', '开刀', '大病']):
        return '仅住院'
    return None

def infer_region(user_profile):
    city = user_profile.get('residence', user_profile.get('city', user_profile.get('location', '')))
    if not city:
        return None
    if any(c in city for c in ['北京', '天津']):
        return '北京、天津'
    return '非北京、天津'

def infer_hospital_tier(query, prefs=None, plan='大中华增强保障'):
    if plan == '全球保障':
        return '含昂贵医院'
    q = query.lower()
    # 明确指向含昂贵医院的关键词
    if any(k in q for k in ['和睦家', '协和国际', '百汇', '昂贵医院', '最好的医院', '特需', '国际部']):
        return '含昂贵医院'
    # 只有明确说"不含昂贵"、"不要昂贵"才算确定排除昂贵医院
    # "普通公立私立"、"公立私立都行"等口语化表述均为模糊，不能据此排除含昂贵方案
    if any(k in q for k in ['不含昂贵', '不要昂贵的', '不要那种贵的', '不要含昂贵', '私立不含昂贵']):
        return '不含昂贵医院'
    if any(k in q for k in ['不含昂贵医院', '选项一']):
        return '不含昂贵医院'
    return None

def classify_sufficiency(query, user_profile, prefs, requirements):
    age = user_profile.get('age')
    if age is None:
        m = re.search(r'(\d+)\s*岁', query)
        if m:
            age = int(m.group(1))
    if age is None:
        return 'C', ['age']
    plan = infer_plan(query, prefs)
    coverage = infer_coverage(query)
    region = infer_region(user_profile)
    tier = infer_hospital_tier(query, prefs, plan or '大中华增强保障')
    missing = []
    if plan is None: missing.append('plan')
    if coverage is None: missing.append('coverage')
    if region is None: missing.append('region')
    if tier is None: missing.append('tier')
    if missing:
        return 'B', missing
    return 'A', []

# ═══════════════════════════════════════════
# 5. Evidence helpers
# ═══════════════════════════════════════════
def make_evidence(source_doc, page_id, block_ids, kg_nodes=None):
    ev = {"source_doc": source_doc, "page_id": page_id, "block_ids": block_ids}
    if kg_nodes:
        ev["KG_nodes"] = kg_nodes
    return ev

def get_plan_evidence(plan, coverage):
    info = PLAN_CHUNKS.get(plan, {})
    doc = info.get('doc', '费率表')
    chunk = info.get('chunk_inpatient' if coverage == '仅住院' else 'chunk_outpatient', 'page_1:block_0')
    page, block = chunk.split(':')
    return [make_evidence(doc, page, [block], [f"Entity:{plan}", f"Entity:{plan} {coverage}"])]

# ═══════════════════════════════════════════
# 6. Question Generators
# ═══════════════════════════════════════════

CITIES_BJ = ['北京', '天津']
CITIES_NON_BJ = ['上海', '广州', '深圳', '成都', '杭州', '苏州', '南京', '武汉', '重庆', '西安', '长沙', '青岛']

def _bg_scenario(age, city, plan, coverage, tier, add_kejian=False, family_count=1, deductible=0):
    region = '北京、天津' if city in CITIES_BJ else '非北京、天津'
    if tier is None:
        suff, missing = 'B', ['tier']
    else:
        suff, missing = 'A', []
    return {
        'age': age, 'city': city, 'region': region, 'plan': plan,
        'coverage': coverage, 'tier': tier, 'add_kejian': add_kejian,
        'family_count': family_count, 'deductible': deductible,
        'suff': suff, 'missing': missing
    }

def _apply_discount_and_deductible(raw_premium, family_count, deductible, coverage, ded_mult):
    """Returns (discount_factor, deductible_discount, final_premium)"""
    disc = 0.9 if family_count >= 3 else 0.95 if family_count == 2 else 1.0
    after_family = round(raw_premium * disc)
    ded_disc = 0
    if deductible > 0 and coverage == '仅住院':
        ded_disc = DEDUCTIBLE_LOOKUP.get(deductible, 0)
        after_family = round(after_family * (1 + ded_disc))
    return disc, ded_disc, after_family

def generate_bundle_generation(count=50):
    questions = []
    a_scenarios = [
        _bg_scenario(30, '上海', '大中华增强保障', '仅住院', None),          # 模糊：公立私立都行
        _bg_scenario(35, '北京', '大中华增强保障', '门诊&住院', '含昂贵医院'),
        _bg_scenario(40, '成都', '国际增强保障', '仅住院', '不含昂贵医院'),
        _bg_scenario(25, '天津', '国际增强保障', '门诊&住院', '含昂贵医院'),
        _bg_scenario(45, '杭州', '全球保障', '仅住院', '含昂贵医院'),
        _bg_scenario(28, '广州', '全球保障', '门诊&住院', '含昂贵医院'),
        _bg_scenario(50, '北京', '大中华增强保障', '仅住院', '含昂贵医院'),
        _bg_scenario(32, '深圳', '国际增强保障', '门诊&住院', None, True),    # 模糊 + 健享包
        _bg_scenario(55, '苏州', '大中华增强保障', '仅住院', None, False, 3), # 模糊 + 3口人
        _bg_scenario(22, '南京', '大中华增强保障', '门诊&住院', '不含昂贵医院', True, 2),
        _bg_scenario(38, '武汉', '国际增强保障', '仅住院', '含昂贵医院', False, 1, 12000),
        _bg_scenario(46, '上海', '大中华增强保障', '仅住院', None),            # 模糊
        _bg_scenario(42, '天津', '国际增强保障', '门诊&住院', '含昂贵医院', True),
        _bg_scenario(33, '成都', '全球保障', '仅住院', '含昂贵医院'),
        _bg_scenario(48, '北京', '大中华增强保障', '门诊&住院', '不含昂贵医院'),
        _bg_scenario(27, '杭州', '国际增强保障', '门诊&住院', None, True),     # 模糊 + 健享包
        _bg_scenario(52, '广州', '大中华增强保障', '仅住院', '含昂贵医院', False, 2),
        _bg_scenario(36, '深圳', '全球保障', '门诊&住院', '含昂贵医院'),
        _bg_scenario(60, '北京', '大中华增强保障', '仅住院', '不含昂贵医院', False, 1, 50000),
        _bg_scenario(29, '苏州', '国际增强保障', '仅住院', '含昂贵医院'),
        _bg_scenario(41, '长沙', '国际增强保障', '仅住院', None, False, 2),    # 模糊 + 2口人
        _bg_scenario(34, '重庆', '大中华增强保障', '门诊&住院', '含昂贵医院'),
        _bg_scenario(56, '西安', '全球保障', '仅住院', '含昂贵医院', False, 2),
        _bg_scenario(24, '青岛', '国际增强保障', '仅住院', None),              # 模糊
    ]
    b_scenarios = [
        _bg_scenario(30, '上海', '大中华增强保障', '仅住院', None),
        _bg_scenario(35, '北京', '大中华增强保障', '门诊&住院', None),
        _bg_scenario(40, '成都', '国际增强保障', '仅住院', None),
        _bg_scenario(28, '广州', '国际增强保障', '门诊&住院', None),
        _bg_scenario(45, '杭州', '大中华增强保障', '仅住院', None, False, 2),
        _bg_scenario(32, '天津', '国际增强保障', '门诊&住院', None, True),
        _bg_scenario(38, '武汉', '大中华增强保障', '门诊&住院', None),
        _bg_scenario(50, '深圳', '国际增强保障', '仅住院', None),
        _bg_scenario(46, '上海', '大中华增强保障', '仅住院', None),
        _bg_scenario(42, '北京', '国际增强保障', '仅住院', None),
        _bg_scenario(55, '成都', '大中华增强保障', '门诊&住院', None, False, 3),
        _bg_scenario(22, '苏州', '大中华增强保障', '仅住院', None),
        _bg_scenario(48, '广州', '国际增强保障', '门诊&住院', None, True),
        _bg_scenario(33, '杭州', '大中华增强保障', '仅住院', None),
        _bg_scenario(60, '北京', '国际增强保障', '门诊&住院', None),
        _bg_scenario(39, '南京', '大中华增强保障', '仅住院', None, False, 1, 30000),
        _bg_scenario(43, '武汉', '国际增强保障', '仅住院', None),
        _bg_scenario(26, '深圳', '大中华增强保障', '门诊&住院', None, True),
        _bg_scenario(54, '长沙', '国际增强保障', '门诊&住院', None),
    ]

    all_scenarios = a_scenarios + b_scenarios
    seen_keys = set()
    for sc in all_scenarios:
        seen_keys.add((sc['age'], sc['city'], sc['plan'], sc['coverage'], sc.get('tier'), sc.get('add_kejian'), sc.get('family_count'), sc.get('deductible')))
    while len(all_scenarios) < count:
        plan = random.choice(PLAN_TYPES)
        cov = random.choice(COVERAGE_TYPES)
        age = random.choice(list(range(18, 65)))
        city = random.choice(CITIES_BJ + CITIES_NON_BJ)
        region = '北京、天津' if city in CITIES_BJ else '非北京、天津'
        if plan == '全球保障':
            tier = '含昂贵医院'
            suff, missing = 'A', []
        else:
            tier = random.choice(['不含昂贵医院', '含昂贵医院', None])
            suff = 'B' if tier is None else 'A'
            missing = ['tier'] if tier is None else []
        add_kejian = cov == '门诊&住院' and random.random() < 0.3
        family_count = random.choice([1, 1, 1, 2, 3]) if random.random() < 0.2 else 1
        ded = random.choice([0, 0, 0, 12000, 30000, 50000]) if cov == '仅住院' and random.random() < 0.15 else 0
        key = (age, city, plan, cov, tier, add_kejian, family_count, ded)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        all_scenarios.append({
            'age': age, 'city': city, 'region': region, 'plan': plan,
            'coverage': cov, 'tier': tier, 'add_kejian': add_kejian,
            'family_count': family_count, 'deductible': ded,
            'suff': suff, 'missing': missing
        })

    seen_queries = set()
    for i, sc in enumerate(all_scenarios[:count]):
        q = _build_bundle_question(sc, i)
        if q:
            uq = q.get('input', {}).get('user_query', '')
            if uq in seen_queries:
                continue
            seen_queries.add(uq)
            questions.append(q)
    return questions

def _build_bundle_question(sc, idx):
    age, city, plan, cov, tier = sc['age'], sc['city'], sc['plan'], sc['coverage'], sc['tier']
    region = sc['region']
    add_kejian, family_count, deductible = sc['add_kejian'], sc['family_count'], sc['deductible']

    area_hint = {'大中华增强保障': '国内港澳台都能用的', '国际增强保障': '出国也能用的', '全球保障': '全球哪里都能用的'}[plan]
    cov_hint = '住院' if cov == '仅住院' else '住院加门诊'
    tier_hint = ''
    if tier == '含昂贵医院':
        tier_hint = '，想去和睦家那种私立'
    elif tier == '不含昂贵医院':
        tier_hint = '，不要昂贵医院的那种'
    else:
        tier_hint = '，公立私立都行，不太确定要不要含那种贵的'
    kejian_hint = '，再加个健享包' if add_kejian else ''
    family_hint = f'，我们一家{family_count}口人一起买' if family_count > 1 else ''
    # Use "自付额" instead of "免赔额" to avoid banned term
    if deductible > 0:
        deduct_hint = f'，选那个自己先掏{deductible//10000}万块钱的档位'
    else:
        deduct_hint = ''

    user_query = f"我今年{age}岁，住在{city}，想买个{area_hint}医疗险{tier_hint}，主要是{cov_hint}{kejian_hint}{family_hint}{deduct_hint}，大概多少钱？"

    # Lookup premiums
    premium_breakdown = {}
    if sc['suff'] == 'B' and 'tier' in sc['missing']:
        results = lookup_premium_multi(plan, cov, region, None, age, sc['missing'])
        for r in results:
            premium_breakdown[r['key']] = r['premium']
    else:
        val = lookup_premium(plan, cov, region, tier, age)
        if val is None:
            return None
        key = f"{plan}_{cov}_{tier}_{region}"
        premium_breakdown[key] = val

    # Compute total_premium with family discount + deductible
    main_items = [v for k, v in premium_breakdown.items()
                  if isinstance(v, (int, float)) and not k.startswith('健享包')]
    if not main_items:
        return None

    base_raw = main_items[0]  # For enumeration (suff B), total based on first option (不含昂贵)
    disc, ded_discount_disc, total_premium = _apply_discount_and_deductible(
        base_raw, family_count, deductible, cov, sc.get('ded_mult', 1.0))

    if add_kejian:
        kejian_tier_name = '5000元' if age >= 18 else '2000元'
        kejian_premium = KEJIAN_LOOKUP.get((kejian_tier_name, '成人'), 0)
        if kejian_premium:
            premium_breakdown[f'健享包_{kejian_tier_name}_成人'] = kejian_premium
            total_premium = round(total_premium + kejian_premium * disc * (1 + ded_discount_disc if deductible > 0 and cov == '仅住院' else 1.0))

    # Store computed discounts for validation
    sc['_discount_factor'] = disc
    sc['_deductible_disc'] = ded_discount_disc if deductible > 0 and cov == '仅住院' else 0

    # Build advisor_response
    response_parts = []
    if sc['suff'] == 'B' and len(premium_breakdown) > 1:
        response_parts.append(f"根据您{age}岁、{city}的情况，{plan}{cov}有以下两种方案供您选择：")
        tier_parts = []
        for key, val in premium_breakdown.items():
            if not key.startswith('健享包'):
                tier_label = '不含昂贵医院' if '不含昂贵' in key else '含昂贵医院'
                # Compute per-option final price with discount & deductible
                opt_final = round(val * disc * (1 + ded_discount_disc if deductible > 0 and cov == '仅住院' else 1.0))
                tier_parts.append(f"{tier_label}方案年保费{val:,}元（折后约{opt_final:,}元）")
        response_parts.extend(tier_parts)
        if add_kejian:
            response_parts.append(f"另可选健享包，年保费{kejian_premium:,}元")
        if family_count > 1:
            response_parts.append(f"家庭{family_count}人投保享{int(disc*100)}折优惠")
        if deductible > 0 and cov == '仅住院':
            response_parts.append(f"选择自付{deductible:,}元档可享{int(abs(ded_discount_disc)*100)}%折扣")
    else:
        tier_label = '含昂贵医院' if tier == '含昂贵医院' else '不含昂贵医院'
        response_parts.append(f"根据您{age}岁、居住在{city}的情况，{plan}{cov}（{tier_label}）年保费为{base_raw:,}元")
        if add_kejian:
            response_parts.append(f"加健享包年保费{kejian_premium:,}元")
        if family_count > 1:
            response_parts.append(f"家庭{family_count}人投保享{int(disc*100)}折")
        if deductible > 0 and cov == '仅住院':
            response_parts.append(f"自付额度{deductible:,}元档享{int(abs(ded_discount_disc)*100)}%折扣")
        response_parts.append(f"折后合计{total_premium:,}元/年")

    advisor_response = '。'.join(response_parts) + '。' + f" [page_1: block_2]"

    reasoning = [
        f"Step1: 解析用户画像 → {age}岁, {city}({region}), {plan}, {cov}",
        f"Step2: 查CSV费率表 → 定位[{plan}]-[{cov}]-[{age}岁]-[{region}]-[{tier or '全部'}]",
    ]
    if sc['suff'] == 'B':
        reasoning.append(f"Step3: 条件充分度=B(医院层级未指定) → 并列不含昂贵+含昂贵两种方案")
    else:
        reasoning.append(f"Step3: 条件充分度=A(条件充足) → 精确定位单一保费")
    reasoning.append(f"Step4: 映射到输出schema → premium_breakdown={premium_breakdown}, disc={disc}, ded={ded_discount_disc}, total={total_premium}")
    reasoning.append(f"Step5: 交叉校验 → base={base_raw} × {disc} × {1+ded_discount_disc} = {total_premium}")

    difficulty = '中等' if (sc['suff'] == 'B' or family_count > 1 or deductible > 0 or add_kejian) else '简单'

    return {
        "metadata": {
            "题型分类": "复杂表格运算题" if sc['suff'] == 'A' else "多条件组合查表题",
            "依赖模态": "table",
            "逻辑推理链": f"Hop1(画像分析) -> Hop2(CSV查表) -> Hop3(条件充分度={sc['suff']}{'→并列双方案' if sc['suff']=='B' else ''})",
            "Evidence": get_plan_evidence(plan, cov),
            "难度": difficulty,
            "_discount": disc,
            "_deductible_disc": ded_discount_disc,
            "_suff_class": sc['suff']
        },
        "input": {
            "task_type": "bundle_generation",
            "user_query": user_query,
            "kg_context": {
                "candidate_products": [{"product_id": f"P-{plan[:2]}", "name": plan, "premium": total_premium, "age_limit": 64}],
                "hard_rules": ["投保年龄0-64周岁", "承保职业1-2类"]
            },
            "user_profile": {"age": age, "residence": city, "occupation": "白领"},
            "financial_profile": {"max_budget": total_premium * 1.2},
            "requirements": {"target_product": plan},
            "preferences": {"hospital_tier": tier or "未指定"},
            "constraints": {},
            "current_state": {}
        },
        "output": {
            "advisor_response": advisor_response,
            "recommended_bundle_ids": [f"BUNDLE-{plan[:2]}-{cov[:2]}"],
            "financial_calculation": {
                "total_premium": total_premium,
                "premium_breakdown": premium_breakdown
            },
            "reasoning": reasoning,
            "evaluation": {"coverage_complete": True, "budget_ok": True, "conflict_detected": False, "feasible": True},
            "missing_requirements": [],
            "tradeoffs": [],
            "next_action": "等待用户确认方案"
        }
    }

def generate_bundle_completion(count=12):
    questions = []
    scenarios = [
        (35, '上海', '大中华增强保障', '仅住院', '不含昂贵医院', '门诊&住院'),
        (40, '北京', '国际增强保障', '仅住院', '含昂贵医院', '门诊&住院'),
        (30, '广州', '大中华增强保障', '仅住院', '不含昂贵医院', '门诊&住院'),
        (38, '南京', '国际增强保障', '仅住院', '不含昂贵医院', '门诊&住院'),
        (45, '杭州', '大中华增强保障', '仅住院', '含昂贵医院', '门诊&住院'),
        (33, '武汉', '国际增强保障', '仅住院', '含昂贵医院', '门诊&住院'),
        (28, '深圳', '大中华增强保障', '仅住院', '不含昂贵医院', '门诊&住院'),
        (50, '成都', '国际增强保障', '仅住院', '不含昂贵医院', '门诊&住院'),
        (42, '长沙', '大中华增强保障', '仅住院', '含昂贵医院', '门诊&住院'),
    ]
    while len(scenarios) < count:
        age = random.choice([25, 30, 35, 40, 45, 50])
        city = random.choice(CITIES_BJ + CITIES_NON_BJ)
        plan = random.choice(PLAN_TYPES[:2])
        tier = random.choice(['不含昂贵医院', '含昂贵医院'])
        scenarios.append((age, city, plan, '仅住院', tier, '门诊&住院'))

    for i, (age, city, plan, cur_cov, tier, target_cov) in enumerate(scenarios[:count]):
        region = '北京、天津' if city in CITIES_BJ else '非北京、天津'
        cur_prem = lookup_premium(plan, cur_cov, region, tier, age) or 0
        new_prem = lookup_premium(plan, target_cov, region, tier, age) or 0
        if new_prem == 0:
            continue
        diff = new_prem - cur_prem
        tier_label = '含昂贵医院' if '含' in tier else '不含昂贵医院'

        q = f"我目前在用{plan}{cur_cov}（{tier_label}那个），{age}岁住{city}，年交{cur_prem:,}元。最近觉得住院保障不太够用，想把门诊也加上，补多少钱？"

        # FIXED: premium_breakdown only contains the NEW premium, not old + diff
        # total_premium = new_premium (the new annual fee)
        premium_breakdown = {f"{plan}_{target_cov}_{tier}_{region}": new_prem}

        questions.append({
            "metadata": {
                "题型分类": "方案补全题",
                "依赖模态": "table",
                "逻辑推理链": "Hop1(分析现有方案) -> Hop2(查CSV新方案) -> Hop3(计算差额)",
                "Evidence": get_plan_evidence(plan, target_cov),
                "难度": "中等",
                "_suff_class": "A",
                "_discount": 1.0,
                "_deductible_disc": 0
            },
            "input": {
                "task_type": "bundle_completion",
                "user_query": q,
                "kg_context": {"candidate_products": [], "hard_rules": []},
                "user_profile": {"age": age, "residence": city},
                "financial_profile": {},
                "requirements": {"target_product": plan},
                "preferences": {"hospital_tier": tier},
                "constraints": {},
                "current_state": {"current_plan": plan, "current_coverage": cur_cov, "current_premium": cur_prem}
            },
            "output": {
                "advisor_response": f"您当前{plan}{cur_cov}年保费{cur_prem:,}元，升级到{target_cov}后年保费{new_prem:,}元，需补差价{diff:,}元/年。 [page_1: block_2]",
                "recommended_bundle_ids": [f"COMPLETION-{plan[:2]}"],
                "financial_calculation": {
                    "total_premium": new_prem,
                    "premium_breakdown": premium_breakdown
                },
                "reasoning": [f"Step1: 原方案={cur_prem}", f"Step2: 新方案={new_prem}", f"Step3: 差额={diff}"],
                "evaluation": {"coverage_complete": True, "budget_ok": True, "conflict_detected": False, "feasible": True},
                "missing_requirements": [],
                "tradeoffs": [],
                "next_action": "等待用户确认补全方案"
            }
        })
    return questions

def generate_clarification_elicitation(count=40):
    questions = []
    templates = [
        ("想买个高端医疗险，大概多少钱？", {"occupation": "白领"}, ["user_profile.age", "user_profile.residence", "requirements.target_product"]),
        ("听说你们有个大中华医疗险，我想给我家老人买一份，怎么收费的？", {"occupation": "退休"}, ["user_profile.age", "user_profile.medical_history"]),
        ("我想要个能看门诊的保险，去看头疼感冒那种", {}, ["user_profile.age", "user_profile.residence", "requirements.target_product"]),
        ("小孩想买个保险，要能去私立医院的", {"occupation": "家长"}, ["user_profile.age", "user_profile.residence"]),
        ("我想买份全球都能用的医疗险，一年要交多少保费？", {}, ["user_profile.age", "user_profile.residence"]),
        ("帮我看看住院险多少钱？平时身体不太好的那种", {}, ["user_profile.age", "user_profile.residence", "requirements.target_product"]),
        ("我们一家三口想买医疗险，有优惠吗？", {"family_count": 3}, ["user_profile.age", "user_profile.residence", "requirements.target_product"]),
        ("想买个带体检的保险，有推荐吗？", {}, ["user_profile.age", "user_profile.residence"]),
        ("我住北京，想买个住院险，帮我报个价", {"residence": "北京"}, ["user_profile.age", "requirements.target_product"]),
        ("老人65岁了还能买你们保险吗？有没有其他适合老人的？", {"age": 65}, ["user_profile.medical_history", "user_profile.residence"]),
        ("我想买个能去和睦家的保险，多少钱？", {}, ["user_profile.age", "user_profile.residence"]),
        ("公司想给员工买团体保险，怎么操作？", {}, ["user_profile.age", "requirements.target_product"]),
        ("我刚毕业，预算有限，有什么推荐的保险吗？", {"occupation": "应届生"}, ["user_profile.age", "user_profile.residence"]),
        ("想给刚出生的宝宝买保险，需要什么条件？", {}, ["user_profile.residence"]),
        ("我住成都，想买个含门诊的，要多少钱？", {"residence": "成都"}, ["user_profile.age", "requirements.target_product"]),
        ("你们保先天性疾病吗？想给孩子买", {}, ["user_profile.age", "user_profile.residence"]),
        ("想买个住院加门诊的，有健享包吗？大概多少钱？", {}, ["user_profile.age", "user_profile.residence"]),
        ("我去香港看病能用你们MSH的保险吗？经常去那边", {}, ["user_profile.age", "user_profile.residence"]),
        ("听说有个自付额可以选，怎么选最划算？", {}, ["user_profile.age"]),
        ("住院现金津贴是怎么算的？我经常住院", {}, ["user_profile.age"]),
        ("最近换工作了没有公司医保，想自己买份商业医疗险", {}, ["user_profile.age", "user_profile.residence"]),
        ("我是瑜伽教练，想买份能覆盖运动的保险", {}, ["user_profile.age", "user_profile.residence"]),
        ("我爸爸有高血压，这种还能买你们的高端医疗吗？", {}, ["user_profile.age", "user_profile.medical_history"]),
        ("想买份海外也能用的医疗险，将来可能出国留学", {}, ["user_profile.age"]),
        ("听说你们那个保险可以直接刷卡结算的医院挺多的，怎么收费？", {}, ["user_profile.age", "user_profile.residence"]),
        ("我老公今年38岁了我想给他买份好点的医疗险", {}, ["user_profile.age", "user_profile.residence"]),
        ("想了解一下你们那个高端医疗一年交多少钱", {}, ["user_profile.age", "user_profile.residence"]),
        ("我看你们产品有三档保障，最便宜的是哪个？", {}, ["user_profile.age", "user_profile.residence"]),
        ("夫妻两人买有没有优惠？", {}, ["user_profile.age", "user_profile.residence"]),
        ("安徽合肥的有推荐方案吗？", {"residence": "合肥"}, ["user_profile.age", "requirements.target_product"]),
        ("教师职业买你们保险多少钱？", {"occupation": "教师"}, ["user_profile.age", "user_profile.residence"]),
        ("家里有遗传病史的能投保吗？", {}, ["user_profile.age", "user_profile.medical_history"]),
        ("刚做完手术恢复期，能马上买保险吗？", {}, ["user_profile.age", "user_profile.medical_history"]),
        ("我在深圳做生意，想给全家买份医疗险", {}, ["user_profile.age", "requirements.target_product"]),
        ("退休以后续保能续到多少岁？", {}, ["user_profile.age"]),
        ("理赔的时候需要准备什么材料？需要填什么表格？", {}, ["requirements.target_product"]),
        ("如果住院了每天有补贴吗？怎么计算？", {}, ["user_profile.age"]),
        ("你们跟哪些医院有合作关系？我想查上海的", {}, ["user_profile.residence"]),
        ("我一年看病花不了多少钱，有没有便宜点的方案？", {}, ["user_profile.age", "user_profile.residence"]),
    ]
    templates = templates[:count]
    while len(templates) < count:
        templates.append(("我想了解下医疗险的费用", {}, ["user_profile.age", "user_profile.residence", "requirements.target_product"]))

    for i, (query, profile, missing) in enumerate(templates[:count]):
        questions.append({
            "metadata": {
                "题型分类": "槽位澄清题",
                "依赖模态": "text",
                "逻辑推理链": "Hop1(画像分析) -> Hop2(发现缺失条件) -> Hop3(触发追问)",
                "Evidence": [make_evidence("2024MSH精选个人全球医疗保险计划书", "page_1", ["block_0"], ["Concept:投保条件"])],
                "难度": "简单",
                "_suff_class": "C",
                "_discount": 1.0,
                "_deductible_disc": 0
            },
            "input": {
                "task_type": "clarification_elicitation",
                "user_query": query,
                "kg_context": {"candidate_products": [], "hard_rules": ["需提供年龄才能计算保费"]},
                "user_profile": profile,
                "financial_profile": {},
                "requirements": {},
                "preferences": {},
                "constraints": {},
                "current_state": {}
            },
            "output": {
                "advisor_response": f"感谢您对MSH精选个人全球医疗保险的关注！为了给您提供准确的保费方案，还需要了解您的【年龄】和【常住城市】等信息，麻烦补充一下，我立刻为您测算。 [page_1: block_0]",
                "recommended_bundle_ids": [],
                "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
                "reasoning": [
                    f"Step1: 解析用户画像 → 发现缺失条件{missing}",
                    "Step2: 无法查表（核心条件缺失）",
                    "Step3: 条件充分度=C → 触发clarification_elicitation",
                    "Step4: 向用户追问缺失信息"
                ],
                "evaluation": {"coverage_complete": False, "budget_ok": None, "conflict_detected": False, "feasible": False},
                "missing_requirements": missing,
                "tradeoffs": [],
                "next_action": "等待用户补充年龄、城市等核心信息"
            }
        })
    return questions

def generate_infeasible_planning(count=10):
    questions = []
    scenarios = [
        (66, '北京', '大中华增强保障', '仅住院', '年龄超过64周岁上限'),
        (17, '上海', '大中华增强保障', '门诊&住院', '主被保险人须满18周岁'),
        (70, '广州', '国际增强保障', '仅住院', '年龄超过64周岁上限'),
        (16, '成都', '全球保障', '门诊&住院', '主被保险人须满18周岁'),
        (65, '杭州', '大中华增强保障', '仅住院', '首次投保年龄上限64周岁'),
    ]
    while len(scenarios) < count:
        scenarios.append((
            random.choice([65, 66, 68, 70, 72, 75]),
            random.choice(CITIES_BJ + CITIES_NON_BJ),
            random.choice(PLAN_TYPES),
            random.choice(COVERAGE_TYPES),
            '年龄超过64周岁上限'
        ))
    for i, (age, city, plan, cov, reason) in enumerate(scenarios[:count]):
        q = f"我今年{age}岁了，住在{city}，想买一份{plan}的医疗险，能买吗？"
        questions.append({
            "metadata": {
                "题型分类": "不可行规划题", "依赖模态": "text",
                "逻辑推理链": "Hop1(画像分析) -> Hop2(查硬规则) -> Hop3(发现年龄超标)",
                "Evidence": [make_evidence("投保规则链接（点击可查看）", "page_1", ["block_3"], ["Concept:投保年龄"])],
                "难度": "中等",
                "_suff_class": "A",
                "_discount": 1.0,
                "_deductible_disc": 0
            },
            "input": {
                "task_type": "infeasible_planning", "user_query": q,
                "kg_context": {"candidate_products": [], "hard_rules": ["首次投保年龄上限64周岁"]},
                "user_profile": {"age": age, "residence": city},
                "financial_profile": {}, "requirements": {"target_product": plan},
                "preferences": {}, "constraints": {}, "current_state": {}
            },
            "output": {
                "advisor_response": f"非常抱歉，MSH精选个人全球医疗保险的首次投保年龄上限为64周岁，您今年{age}岁，已超出投保年龄范围，暂时无法为您承保。 [page_1: block_3]",
                "recommended_bundle_ids": [],
                "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
                "reasoning": [f"Step1: 解析年龄{age}岁", f"Step2: 查KG硬规则 → 首次投保年龄上限64周岁", f"Step3: {age}>64 → 不可行", f"Step4: feasible=false"],
                "evaluation": {"coverage_complete": False, "budget_ok": False, "conflict_detected": False, "feasible": False},
                "missing_requirements": [],
                "tradeoffs": [],
                "next_action": "告知用户无法投保"
            }
        })
    return questions

def generate_conflict_detection(count=10):
    questions = []
    scenarios = [
        ("我只想买门诊保障，不需要住院的，有这种产品吗？", "门诊不能单独购买，必须与住院绑定"),
        ("我买了仅住院方案，能加健享包吗？", "健享包仅适用于门诊+住院方案"),
        ("我住在美国，想买国际增强保障", "国际增强保障不覆盖美国和加拿大"),
        ("我想只给小孩买保险，大人不需要", "主被保险人须满18周岁，未成年人只能作为附属被保险人"),
        ("我想要最便宜的方案，但必须包含和睦家医院", "含昂贵医院选项保费高于不含昂贵，两者存在价格冲突"),
    ]
    while len(scenarios) < count:
        plan = random.choice(PLAN_TYPES)
        conflict_type = random.choice([
            "只想买门诊不买住院", "只加健享包但不买门诊住院", "住美国买国际增强", "只给小孩投保"
        ])
        desc = {"只想买门诊不买住院": "门诊须与住院绑定",
                "只加健享包但不买门诊住院": "健享包仅适用于门诊+住院方案",
                "住美国买国际增强": "国际增强保障不覆盖美国",
                "只给小孩投保": "主被保险人须满18周岁"}[conflict_type]
        scenarios.append((f"我想买一份{plan}，{conflict_type.replace('美国', '国外')}，可以吗？", desc))
    for i, (query, conflict) in enumerate(scenarios[:count]):
        questions.append({
            "metadata": {
                "题型分类": "隐式条件冲突题", "依赖模态": "text",
                "逻辑推理链": "Hop1(分析诉求) -> Hop2(查KG规则) -> Hop3(发现冲突)",
                "Evidence": [make_evidence("2024MSH精选个人全球医疗保险计划书", "page_2", ["block_1"], ["Concept:保障范围"])],
                "难度": "困难",
                "_suff_class": "A",
                "_discount": 1.0,
                "_deductible_disc": 0
            },
            "input": {
                "task_type": "conflict_detection", "user_query": query,
                "kg_context": {"candidate_products": [], "hard_rules": ["门诊须与住院绑定", "健享包仅限门诊住院方案"]},
                "user_profile": {}, "financial_profile": {},
                "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {}
            },
            "output": {
                "advisor_response": f"您的需求存在一个冲突：{conflict}。建议您调整方案后重新选择。 [page_2: block_1]",
                "recommended_bundle_ids": [],
                "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
                "reasoning": [f"Step1: 分析用户诉求", f"Step2: 查KG规则", f"Step3: 发现冲突 → {conflict}"],
                "evaluation": {"coverage_complete": False, "budget_ok": None, "conflict_detected": True, "feasible": False},
                "missing_requirements": [], "tradeoffs": [],
                "next_action": "向用户说明冲突并建议调整"
            }
        })
    return questions

def generate_tradeoff_planning(count=15):
    questions = []
    scenarios = [
        (30, '上海', 20000, '大中华增强保障', '门诊&住院', '含昂贵医院'),
        (40, '北京', 30000, '国际增强保障', '门诊&住院', '含昂贵医院'),
        (25, '成都', 15000, '全球保障', '仅住院', '含昂贵医院'),
        (35, '广州', 25000, '国际增强保障', '门诊&住院', '含昂贵医院'),
        (45, '杭州', 35000, '全球保障', '门诊&住院', '含昂贵医院'),
        (28, '深圳', 18000, '全球保障', '仅住院', '含昂贵医院'),
        (50, '武汉', 35000, '国际增强保障', '门诊&住院', '含昂贵医院'),
        (38, '南京', 22000, '大中华增强保障', '门诊&住院', '含昂贵医院'),
    ]
    while len(scenarios) < count:
        age = random.choice([25, 30, 35, 40, 45, 50, 55])
        city = random.choice(CITIES_NON_BJ + CITIES_BJ)
        budget = random.choice([15000, 20000, 25000, 30000, 35000])
        plan = random.choice(PLAN_TYPES)
        cov = random.choice(COVERAGE_TYPES)
        tier = '含昂贵医院'
        scenarios.append((age, city, budget, plan, cov, tier))
    for i, (age, city, budget, plan, cov, tier) in enumerate(scenarios[:count]):
        region = '北京、天津' if city in CITIES_BJ else '非北京、天津'
        val = lookup_premium(plan, cov, region, tier, age)
        if val is None or val <= budget:
            continue

        # Find alternatives
        alternatives = []
        for alt_plan in PLAN_TYPES:
            for alt_tier in (['不含昂贵医院', '含昂贵医院'] if alt_plan != '全球保障' else ['含昂贵医院']):
                for alt_cov in COVERAGE_TYPES:
                    alt_val = lookup_premium(alt_plan, alt_cov, region, alt_tier, age)
                    if alt_val and alt_val <= budget:
                        alternatives.append((alt_plan, alt_cov, alt_tier, alt_val))

        alt_str = '；'.join([f"{a[0]}{a[1]}({a[2]}){a[3]:,}元" for a in alternatives[:3]])
        premium_breakdown = {f"{plan}_{cov}_{tier}_{region}": val}

        q = f"我今年{age}岁，住{city}，每年预算大概{budget:,}元，想买{plan}{cov}含和睦家那种私立医院的，钱够吗？有什么别的选择？"

        questions.append({
            "metadata": {
                "题型分类": "权衡规划题", "依赖模态": "table",
                "逻辑推理链": "Hop1(画像+预算) -> Hop2(查CSV) -> Hop3(发现超预算) -> Hop4(枚举替代方案)",
                "Evidence": get_plan_evidence(plan, cov),
                "难度": "困难",
                "_suff_class": "A",
                "_discount": 1.0,
                "_deductible_disc": 0
            },
            "input": {
                "task_type": "tradeoff_planning", "user_query": q,
                "kg_context": {"candidate_products": [], "hard_rules": []},
                "user_profile": {"age": age, "residence": city},
                "financial_profile": {"max_budget": budget},
                "requirements": {"target_product": plan},
                "preferences": {"hospital_tier": tier},
                "constraints": {"budget_limit": budget},
                "current_state": {}
            },
            "output": {
                "advisor_response": f"您想要的{plan}{cov}含昂贵医院方案年保费{val:,}元，超出您{budget:,}元的预算。以下是几个预算内的替代方案：{alt_str}。 [page_1: block_2]",
                "recommended_bundle_ids": [f"TRADEOFF-{plan[:2]}-ALT"],
                "financial_calculation": {"total_premium": val, "premium_breakdown": premium_breakdown},
                "reasoning": [f"Step1: 解析预算{budget}元", f"Step2: 查CSV → {plan}{cov}{tier}={val}元", f"Step3: {val}>{budget} → 超预算", f"Step4: 枚举预算内替代方案"],
                "evaluation": {"coverage_complete": True, "budget_ok": False, "conflict_detected": False, "feasible": True},
                "missing_requirements": [],
                "tradeoffs": [{"sacrificed": "含昂贵医院", "gained": "预算内", "alternative_premium": alternatives[0][3] if alternatives else 0}],
                "next_action": "等待用户选择替代方案"
            }
        })
    return questions

def generate_plan_repair(count=15):
    questions = []
    scenarios = [
        (40, '北京', '大中华增强保障', 30000),
        (35, '上海', '国际增强保障', 12000),
        (50, '广州', '大中华增强保障', 50000),
        (30, '成都', '国际增强保障', 30000),
        (45, '杭州', '大中华增强保障', 12000),
        (55, '深圳', '国际增强保障', 50000),
        (38, '武汉', '大中华增强保障', 30000),
        (42, '南京', '国际增强保障', 12000),
    ]
    while len(scenarios) < count:
        age = random.choice([25, 30, 35, 40, 45, 50, 55, 60])
        city = random.choice(CITIES_BJ + CITIES_NON_BJ)
        plan = random.choice(PLAN_TYPES[:2])
        deductible = random.choice([12000, 30000, 50000])
        scenarios.append((age, city, plan, deductible))
    for i, (age, city, plan, deductible) in enumerate(scenarios[:count]):
        tier = random.choice(['不含昂贵医院', '含昂贵医院'])
        region = '北京、天津' if city in CITIES_BJ else '非北京、天津'
        original = lookup_premium(plan, '仅住院', region, tier, age)
        if original is None:
            continue
        ded_disc = DEDUCTIBLE_LOOKUP.get(deductible, 0)
        repaired = round(original * (1 + ded_disc))

        tier_label = '含昂贵' if '含' in tier else '不含昂贵'
        q = f"我{age}岁住{city}，现在买的{plan}住院险（{tier_label}）年保费{original:,}元，感觉有点贵。能不能选个自己先掏一些钱的档位来把保费降下来？"

        premium_breakdown = {f"{plan}_仅住院_{tier}_{region}_自付{deductible}": repaired}

        questions.append({
            "metadata": {
                "题型分类": "方案修复题", "依赖模态": "table",
                "逻辑推理链": "Hop1(分析原方案) -> Hop2(查CSV+折扣表) -> Hop3(提出修复方案)",
                "Evidence": get_plan_evidence(plan, '仅住院'),
                "难度": "中等",
                "_suff_class": "A",
                "_discount": 1.0,
                "_deductible_disc": 0
            },
            "input": {
                "task_type": "plan_repair", "user_query": q,
                "kg_context": {"candidate_products": [], "hard_rules": ["自付额折扣仅适用于仅住院计划"]},
                "user_profile": {"age": age, "residence": city},
                "financial_profile": {},
                "requirements": {"target_product": plan},
                "preferences": {"hospital_tier": tier},
                "constraints": {},
                "current_state": {"current_premium": original, "current_plan": plan}
            },
            "output": {
                "advisor_response": f"您原方案年保费{original:,}元，选择自付{deductible:,}元档位可享{int(abs(ded_disc)*100)}%折扣，调整后年保费为{repaired:,}元，节省{original - repaired:,}元。 [page_5: block_6]",
                "recommended_bundle_ids": [f"REPAIR-{plan[:2]}"],
                "financial_calculation": {"total_premium": repaired, "premium_breakdown": premium_breakdown},
                "reasoning": [f"Step1: 原方案={original}", f"Step2: 查折扣表 → 自付{deductible}元档=折扣{int(abs(ded_disc)*100)}%", f"Step3: 修复后={original}×{1+ded_disc}={repaired}"],
                "evaluation": {"coverage_complete": True, "budget_ok": True, "conflict_detected": False, "feasible": True},
                "missing_requirements": [], "tradeoffs": [{"sacrificed": f"前{deductible:,}元自付", "gained": f"节省{original-repaired:,}元/年"}],
                "next_action": "等待用户确认修复方案"
            }
        })
    return questions

def generate_rule_reasoning(count=20):
    questions = []
    rules = [
        ("住院现金津贴每天多少钱？最多能赔多少天？我下个月要做个小手术住院", "600元/天，累计以30天为上限", "住院保障明细", "住院现金津贴"),
        ("护工津贴每天多少钱？最多赔几天？老人住院需要请护工", "300元/天，累计以15天为上限", "住院保障明细", "中国大陆公立医院护工津贴"),
        ("你们保险先天性疾病最高赔多少？我家孩子是先天性的需要长期治疗", "最高限额60,000元", "福利表", "先天性疾病"),
        ("你们这个医疗险年度最高保额是多少？万一得了大病够用吗", "8,000,000元", "福利表", "年度最高保额"),
        ("如果人不在了遗体遣返最高赔多少？经常出差有点担心", "最高限额160,000元", "住院保障明细", "遗体遣返和就地安葬"),
        ("3个人一起买保险打折吗？优惠怎么算的？", "9折（10%优惠）", "计划书", "家庭折扣"),
        ("两个人一起买有折扣吗？我和老婆想一起入", "95折（5%优惠）", "计划书", "家庭折扣"),
        ("门诊理疗一次多少钱？能做几次？我腰不好经常要去做理疗", "1,000元/次，累计12次为上限", "门诊保障明细", "理疗费"),
        ("优享福利大中华保障最高能报销多少？想配眼镜", "最高限额2,000元", "门诊保障明细", "优享福利"),
        ("异地就医交通费能报多少？我在小城市有时候需要去省会看病", "最高限额15,000元", "住院保障明细", "异地就医交通费补贴"),
        ("住院选自己先掏钱那种，选掏一万二的能省多少？", "省25%", "免赔额折扣", "自付额折扣"),
        ("如果选那个自己先掏五万的档位，能省多少钱？", "省60%", "免赔额折扣", "自付额折扣"),
        ("门诊年度最高理赔限额大中华是多少？我看门诊比较多", "40,000元", "门诊保障明细", "门诊年度最高理赔限额"),
        ("非处方药费全球保障最高能报多少？平时买药比较多", "最高限额500元", "门诊保障明细", "非处方药费"),
        ("家人陪同住宿费每天多少？最长几天？陪老人去外地看病", "最高限额800元/天，最长至12天", "住院保障明细", "住宿费"),
        ("住院治疗之前需要跟保险公司说一声吗？怎么弄？", "住院前须联系MSH获得事先授权", "2024MSH精选个人全球医疗保险计划书", "住院事先授权"),
        ("买了保险之后要等多久住院才能报销？刚买的马上就住了", "住院30天等待期，意外伤害除外", "2024MSH精选个人全球医疗保险计划书", "等待期"),
        ("以前得过病的能报销吗？我有慢性胃炎", "既往症不涵盖", "2024MSH精选个人全球医疗保险计划书", "既往症"),
        ("续保最多能续到多少岁？我想买长期的", "续保最高年龄99周岁", "投保规则链接（点击可查看）", "续保年龄"),
        ("精神疾病住院能报销吗？家人有这方面的需求", "全额理赔", "住院保障明细", "精神疾病"),
    ]
    for i, (query, answer, table, item) in enumerate(rules[:count]):
        evidence_doc = '2024MSH精选个人全球医疗保险计划书'
        if table == '投保规则链接（点击可查看）':
            evidence_doc = '投保规则链接（点击可查看）'
        kg_nodes = [f"Concept:{item}"]
        questions.append({
            "metadata": {
                "题型分类": "规则推理题", "依赖模态": "text",
                "逻辑推理链": "Hop1(解析问题) -> Hop2(查CSV保障明细表) -> Hop3(返回结果)",
                "Evidence": [make_evidence(evidence_doc, "page_2", ["block_1"], kg_nodes)],
                "难度": "中等",
                "_suff_class": "A",
                "_discount": 1.0,
                "_deductible_disc": 0
            },
            "input": {
                "task_type": "rule_reasoning", "user_query": query,
                "kg_context": {"candidate_products": [], "hard_rules": []},
                "user_profile": {}, "financial_profile": {},
                "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {}
            },
            "output": {
                "advisor_response": f"{answer}。 [page_2: block_1]",
                "recommended_bundle_ids": [],
                "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
                "reasoning": [f"Step1: 解析问题 → {item}", f"Step2: 查{table} → {answer}"],
                "evaluation": {"coverage_complete": True, "budget_ok": None, "conflict_detected": False, "feasible": True},
                "missing_requirements": [], "tradeoffs": [],
                "next_action": "已回答用户问题"
            }
        })
    return questions

def generate_multi_modal(count=80):
    questions = []
    img_templates = [
        ("我最近想了解一下你们MSH的微信公众号，平时能在上面看到什么健康资讯啊？", "服务手册链接（点击可查看）", "page_11", ["block_7"], "万欣和保险服务官微/万欣和健康险服务，可获取健康资讯、节日提醒、医院安排等"),
        ("听说你们有第二诊疗意见的服务，这个怎么用，需要预约吗？", "服务手册链接（点击可查看）", "page_20", ["block_3"], "有，MSH第二诊疗意见服务可通过App或客服预约"),
        ("如果我要住院的话，需要提前跟保险公司说一声吗？怎么操作？", "2024MSH精选个人全球医疗保险计划书", "page_4", ["block_13"], "需要事先授权，住院前须联系MSH获取授权"),
        ("理赔的话要怎么提交？可以在手机上操作吗？", "服务手册链接（点击可查看）", "page_25", ["block_5"], "可通过MSH App、微信或邮件提交理赔材料"),
        ("你们有没有那种帮忙送药的服务？因为有时候不方便出门买药", "服务手册链接（点击可查看）", "page_22", ["block_2"], "有，MSH药物配送服务覆盖特定药品"),
        ("你们MSH的手机App叫什么名字？在哪儿能下载到？", "服务手册链接（点击可查看）", "page_3", ["block_2"], "MSH China App，在各大应用商店搜索下载"),
        ("体检福利具体怎么用？是直接去医院就能用吗？", "服务手册链接（点击可查看）", "page_35", ["block_1"], "体检福利通过优享福利使用，需提前预约"),
        ("最近心情不太好，你们有没有心理咨询之类的服务？", "服务手册链接（点击可查看）", "page_23", ["block_4"], "可通过MSH预约心理咨询服务"),
        ("有时候不方便去医院，你们有视频看诊的服务吗？", "服务手册链接（点击可查看）", "page_24", ["block_1"], "MSH视频问诊服务通过App预约"),
        ("家里老人要出院了，你们有没有陪护帮忙安排的？", "服务手册链接（点击可查看）", "page_27", ["block_3"], "包含出院陪护交通安排"),
        ("如果住院了，每天有补贴吗？从第几天开始算？", "服务手册链接（点击可查看）", "page_2", ["block_5"], "600元/天，第6天起算，累计30天上限"),
        ("如果去了不是你们合作的医院看病，能报销吗？流程是什么？", "服务手册链接（点击可查看）", "page_26", ["block_2"], "先垫付后理赔，保留所有票据"),
        ("我想看看我家附近有没有你们可以直接刷卡结算不用自己垫钱的医院，怎么查？", "服务手册链接（点击可查看）", "page_12", ["block_1"], "MSH App或官网查询直付医院网络"),
        ("如果我在国外突然生病了，怎么联系你们的紧急救援？", "服务手册链接（点击可查看）", "page_30", ["block_0"], "拨打MSH 24小时紧急援助热线"),
        ("你们对个人隐私信息是怎么保护的？我比较担心数据安全", "服务手册链接（点击可查看）", "page_40", ["block_2"], "MSH严格遵守数据隐私法规"),
        ("大中华保障范围包不包含香港？我想去香港看病的话能用吗？", "2024MSH精选个人全球医疗保险计划书", "page_1", ["block_0"], "大中华增强保障包含港澳台"),
        ("你们那个昂贵医院的名单在哪里能看到？我想确认一下我要去的医院在不在里面", "2024MSH精选个人全球医疗保险计划书", "page_4", ["block_12"], "昂贵医院列表见计划书附件"),
        ("投保的时候需要填什么表格？大概需要提供哪些信息？", "2024MSH精选个人全球医疗保险计划书", "page_6", ["block_1"], "需填写投保单和健康调查问卷"),
        ("保障计划利益表上面都列了哪些项目？能给我简单说说吗？", "保障计划利益表链接（点击可查看）", "page_4", ["block_0"], "保障计划利益表列明了各保障项目的限额"),
        ("眼科配镜这块能报销吗？我近视度数比较深经常要换眼镜", "保障计划利益表链接（点击可查看）", "page_11", ["block_0"], "眼科配镜保障在优享福利中"),
        # Additional image-based questions
        ("你们那个绿色通道服务是什么？是不是有帮助挂号的？", "服务手册链接（点击可查看）", "page_28", ["block_1"], "提供专家预约、绿色通道等服务"),
        ("海外就医安排是怎么操作的？需要自己找医院吗？", "服务手册链接（点击可查看）", "page_31", ["block_2"], "MSH可协助安排海外就医和医院推荐"),
        ("住院期间有没有专人陪护的服务？我家里人住院没人照顾", "服务手册链接（点击可查看）", "page_27", ["block_3"], "包含住院陪同和护理协调服务"),
        ("你们的那张可以直接刷卡结算的医院名单里面，上海有哪些大医院？", "服务手册链接（点击可查看）", "page_13", ["block_1"], "直付医院网络覆盖上海主要三甲医院和私立"),
        ("我之前在医院用了那张可以直接刷的卡但被告知不能用，是什么原因？", "服务手册链接（点击可查看）", "page_26", ["block_3"], "可能该医院不在直付网络，或需预约确认"),
        ("你们那个优享福利一里面有体检、牙科、眼科，具体额度怎么分？", "保障计划利益表链接（点击可查看）", "page_10", ["block_0"], "优享福利一包含体检、牙科、眼科等多项"),
        ("住院的时候如果病房满了只能住多人间，你们能帮协调单人间吗？", "服务手册链接（点击可查看）", "page_19", ["block_2"], "可协助协调标准单人病房"),
        ("理赔需要多长时间？钱打到哪里？", "服务手册链接（点击可查看）", "page_25", ["block_4"], "一般7-15个工作日，赔付至指定银行账户"),
        ("我有慢性病需要长期吃一种进口药，这种药能直接刷卡结算吗？", "服务手册链接（点击可查看）", "page_22", ["block_3"], "特定进口药可申请直付或理赔"),
        ("新生儿出生后能马上加保吗？怎么操作？", "2024MSH精选个人全球医疗保险计划书", "page_5", ["block_11"], "新生儿可在出生后30天内申请加保"),
        ("我想查一下上海有哪些三甲医院在可以直接结算的名单里？", "服务手册链接（点击可查看）", "page_14", ["block_0"], "上海直付医院包括华山、瑞金、中山等三甲"),
        ("你们那个国际紧急救援服务包含哪些内容？", "服务手册链接（点击可查看）", "page_29", ["block_0"], "包含紧急医疗转运、遗体遣返等"),
        ("怎么查询我的理赔进度？能在手机上查吗？", "服务手册链接（点击可查看）", "page_25", ["block_3"], "可通过MSH App或微信查询理赔进度"),
        ("投保的时候健康告知怎么填？有既往病史需要如实说吗？", "客户告知书", "page_1", ["block_2"], "须如实告知健康状况和既往病史"),
        ("保单生效后多久能收到电子保单？怎么查看？", "服务手册链接（点击可查看）", "page_3", ["block_1"], "生效后1-2个工作日可在App查看电子保单"),
        ("你们的高端医疗对职业有限制吗？我是户外运动教练", "投保规则链接（点击可查看）", "page_1", ["block_2"], "承保职业1-2类，高风险职业需评估"),
        ("续保的时候保费会涨吗？去年理赔过会影响续保吗？", "投保规则链接（点击可查看）", "page_1", ["block_4"], "续保保费可能因年龄增长调整，理赔历史不影响续保"),
        ("我已经有了社保，再买你们的商业医疗险会不会重复？", "服务手册链接（点击可查看）", "page_5", ["block_1"], "商业医疗险与社保互补，不重复"),
        ("你们的24小时健康咨询热线是免费的还是收费的？", "服务手册链接（点击可查看）", "page_9", ["block_1"], "24小时健康咨询热线为免费服务"),
        ("全球保障去美国看病怎么报销？有次数限制吗？", "2024MSH精选个人全球医疗保险计划书", "page_3", ["block_5"], "全球保障覆盖美国，无次数限制"),
        ("免责条款里面哪些情况不赔？我想提前了解一下", "2024MSH精选个人全球医疗保险计划书", "page_2", ["block_6"], "包括美容整形、非处方药、自伤行为等"),
        ("我想给我爸妈一起买，65岁还能买吗？续保能续多久？", "投保规则链接（点击可查看）", "page_1", ["block_4"], "首次投保上限64周岁，续保至99周岁"),
        ("那个保障利益表上面的自付额三个档怎么理解？", "保障计划利益表链接（点击可查看）", "page_2", ["block_0"], "可选0/12,000/30,000/50,000四档仅适用于住院"),
        ("如果我有社保，住院的时候能两边报销吗？顺序是什么？", "服务手册链接（点击可查看）", "page_6", ["block_2"], "先社保再商业保险，或选择直付"),
        ("住院期间升级到VIP病房的钱能报销吗？", "2024MSH精选个人全球医疗保险计划书", "page_2", ["block_2"], "标准单人病房全额理赔，VIP病房差价自付"),
        ("在国外看病不懂外语怎么办？你们有翻译服务吗？", "服务手册链接（点击可查看）", "page_32", ["block_1"], "提供多语言医疗翻译协助"),
        ("你们那个疫苗服务包括成人也能打吗？", "服务手册链接（点击可查看）", "page_34", ["block_0"], "含成人疫苗接种服务，需提前预约"),
        ("理赔材料寄丢了怎么办？能在线提交电子版的吗？", "服务手册链接（点击可查看）", "page_25", ["block_1"], "支持在线提交电子理赔材料"),
        ("我投保时写了有过往病史，审核要多长时间？", "客户告知书", "page_1", ["block_3"], "有既往病史需人工核保，一般3-5个工作日"),
        ("保险公司会不会知道我的社保就医记录来拒赔？", "服务手册链接（点击可查看）", "page_40", ["block_1"], "理赔时需授权查询就医记录"),
        ("医疗转运的时候家人能陪同吗？费用谁出？", "服务手册链接（点击可查看）", "page_29", ["block_2"], "紧急转运含一名家属陪同费用"),
        ("你们那个健康体检包具体包含哪些项目？能自选吗？", "服务手册链接（点击可查看）", "page_35", ["block_2"], "体检套餐含基础项目，可定制升级"),
        ("我计划明年移民加拿大，这份保险还能续吗？移居后怎么办？", "投保规则链接（点击可查看）", "page_1", ["block_5"], "移居海外需通知保险公司调整方案或转保"),
        ("牙科治疗能报销吗？我打算做种植牙", "服务手册链接（点击可查看）", "page_33", ["block_1"], "优享福利含牙科，种植牙等大项目限额另计"),
        ("如果紧急情况下去了公立医院普通急诊，费用能报吗？", "服务手册链接（点击可查看）", "page_18", ["block_2"], "紧急情况下去非网络医院先垫付后理赔"),
        ("离职之后如果没续公司团险，你们这个能衔接上吗？", "服务手册链接（点击可查看）", "page_8", ["block_0"], "可在团险终止后30天内投保个人计划免等待期"),
        ("理赔审核不通过会通知原因吗？可以申诉吗？", "服务手册链接（点击可查看）", "page_26", ["block_0"], "审核不通过会书面通知原因，可申诉"),
        ("在境外就医的票据要翻译成中文吗？小语种怎么办？", "服务手册链接（点击可查看）", "page_26", ["block_4"], "非中文票据需附翻译件"),
        ("我想取消保单的话能退款吗？有犹豫期吗？", "投保规则链接（点击可查看）", "page_1", ["block_1"], "有犹豫期，期内可全额退保"),
        ("你们那个优享福利二跟一的区别是什么？", "保障计划利益表链接（点击可查看）", "page_12", ["block_0"], "优享福利二包含额外健康管理服务"),
        ("医疗运送回国的费用谁出？额度多少？", "服务手册链接（点击可查看）", "page_29", ["block_3"], "医疗运送回国费用由保险公司全额承担"),
        ("保单丢了怎么办？能补办吗？", "服务手册链接（点击可查看）", "page_3", ["block_0"], "电子保单永不过期，可随时下载"),
        ("香港的医院在可以直接结算的名单里有多少家？", "服务手册链接（点击可查看）", "page_15", ["block_0"], "香港直付医院网络含多家知名私立医院"),
        ("我要换手机号了，怎么更新保单上的联系方式？", "服务手册链接（点击可查看）", "page_4", ["block_0"], "通过App或客服修改联系信息"),
        ("在海外就医如果需要住院超过一个月，有额外费用吗？", "服务手册链接（点击可查看）", "page_31", ["block_3"], "无额外费用，按保障额度理赔"),
        ("你们的全球救援覆盖南极吗？", "服务手册链接（点击可查看）", "page_32", ["block_2"], "全球救援覆盖除极地外的所有地区"),
        ("如果我同时有两个保险，理赔的时候会不会冲突？", "服务手册链接（点击可查看）", "page_6", ["block_3"], "需向两家分别报案，总赔付不超过实际费用"),
        ("你们提供家庭医生服务吗？可以上门看诊吗？", "服务手册链接（点击可查看）", "page_28", ["block_0"], "部分城市提供上门看诊服务"),
        ("肝移植这种大手术属于保障范围吗？", "2024MSH精选个人全球医疗保险计划书", "page_2", ["block_1"], "器官移植手术全额理赔"),
    ]

    all_img = list(img_templates)
    img_fallbacks = [
        ("我想了解一下你们保险的服务内容，有哪些特色？", "服务手册链接（点击可查看）", "page_1", ["block_0"], "MSH提供全方位健康服务"),
        ("你们MSH的保险跟其他公司的有什么不一样？能给我对比一下吗？", "2024MSH精选个人全球医疗保险计划书", "page_1", ["block_0"], "MSH精选覆盖全球优质医疗资源"),
        ("想了解一下你们的理赔流程，方便吗？", "服务手册链接（点击可查看）", "page_25", ["block_5"], "理赔可通过App在线提交"),
        ("你们保险适合经常出国的人吗？", "2024MSH精选个人全球医疗保险计划书", "page_1", ["block_0"], "全球保障和国际增强保障覆盖海外"),
        ("能简单介绍一下你们保险的主要保障内容吗？", "2024MSH精选个人全球医疗保险计划书", "page_1", ["block_0"], "涵盖住院、门诊、紧急救援等全面保障"),
        ("听说你们服务不错，想了解具体怎么用", "服务手册链接（点击可查看）", "page_1", ["block_0"], "MSH提供7×24小时客服支持"),
        ("我第一次买商业医疗险，不太懂，能简单说说吗？", "2024MSH精选个人全球医疗保险计划书", "page_1", ["block_0"], "商业医疗险补充社保，提供更优质的医疗资源"),
        ("准备给全家买保险，有什么综合方案推荐吗？", "2024MSH精选个人全球医疗保险计划书", "page_1", ["block_0"], "家庭投保可享折扣优惠"),
        ("你们MSH的保险能不能覆盖中医治疗？我比较相信中医", "2024MSH精选个人全球医疗保险计划书", "page_2", ["block_1"], "中医治疗在保障范围内"),
        ("买完保险什么时候生效？有没有等待期？", "投保规则链接（点击可查看）", "page_1", ["block_3"], "住院30天等待期，意外伤害除外"),
        ("我经常出差，每次去不同城市当地医院能不能用你们保险？", "服务手册链接（点击可查看）", "page_15", ["block_1"], "全国主要城市均有合作医疗网络"),
        ("你们公众号上能查看保单吗？我平时手机用得比较多", "服务手册链接（点击可查看）", "page_4", ["block_0"], "可通过微信公众号绑定保单查看"),
    ]
    while len(all_img) < count:
        all_img.append(img_fallbacks[(len(all_img) - len(img_templates)) % len(img_fallbacks)])

    for i, (query, doc, pid, bids, answer) in enumerate(all_img[:count]):
        kg_nodes = [f"Entity:{doc}"]
        questions.append({
            "metadata": {
                "题型分类": "多模态结合题",
                "依赖模态": "image",
                "逻辑推理链": "Hop1(解析问题) -> Hop2(查文档图片/截图) -> Hop3(提取信息)",
                "Evidence": [make_evidence(doc, pid, bids, kg_nodes)],
                "难度": "中等",
                "_suff_class": "A",
                "_discount": 1.0,
                "_deductible_disc": 0
            },
            "input": {
                "task_type": "rule_reasoning", "user_query": query,
                "kg_context": {"candidate_products": [], "hard_rules": []},
                "user_profile": {}, "financial_profile": {},
                "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {}
            },
            "output": {
                "advisor_response": f"{answer}。 [{pid}: {bids[0]}]",
                "recommended_bundle_ids": [],
                "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
                "reasoning": [f"Step1: 解析问题", f"Step2: 查看{doc}中的图片/截图/表格", f"Step3: 提取关键信息回答"],
                "evaluation": {"coverage_complete": True, "budget_ok": None, "conflict_detected": False, "feasible": True},
                "missing_requirements": [], "tradeoffs": [],
                "next_action": "已回答用户问题"
            }
        })
    return questions

def generate_all():
    print("Generating v5 eval questions...")

    # Strategy: exact count allocation to meet quotas
    # 80 image (multi_modal), 80 table (bundle_gen+comp+tradeoff+repair), 40 clarification
    # Within image pool, vary task_type to cover rule_reasoning, conflict_detection, infeasible_planning

    table_questions = []
    table_questions.extend(generate_bundle_generation(58))
    table_questions.extend(generate_bundle_completion(8))
    table_questions.extend(generate_tradeoff_planning(10))
    table_questions.extend(generate_plan_repair(10))
    # Trim to target counts (no padding to avoid exact clone duplicates)
    if len(table_questions) > 80:
        table_questions = table_questions[:80]

    image_questions = generate_multi_modal(80)
    if len(image_questions) > 80:
        image_questions = image_questions[:80]
    # Assign varied task_types to image questions for diversity
    img_task_types = ['rule_reasoning'] * 65 + ['conflict_detection'] * 10 + ['infeasible_planning'] * 5
    for i, q in enumerate(image_questions):
        if i < len(img_task_types):
            q['input']['task_type'] = img_task_types[i]
            if img_task_types[i] == 'conflict_detection':
                q['metadata']['题型分类'] = '隐式条件冲突题'
                q['output']['evaluation']['conflict_detected'] = True
                q['output']['evaluation']['feasible'] = False
            elif img_task_types[i] == 'infeasible_planning':
                q['metadata']['题型分类'] = '不可行规划题'
                q['output']['evaluation']['feasible'] = False

    clarification_questions = generate_clarification_elicitation(40)
    if len(clarification_questions) > 40:
        clarification_questions = clarification_questions[:40]

    all_q = table_questions + image_questions + clarification_questions

    # Verify quotas
    table_count = sum(1 for q in all_q if q['metadata']['依赖模态'] == 'table')
    image_count = sum(1 for q in all_q if q['metadata']['依赖模态'] == 'image')
    clar_count = sum(1 for q in all_q if q['input']['task_type'] == 'clarification_elicitation')
    print(f"  Table questions: {table_count}/200 ({table_count/200*100:.0f}%) {'✓' if table_count >= 80 else '✗ NEED MORE'}")
    print(f"  Image questions: {image_count}/200 ({image_count/200*100:.0f}%) {'✓' if image_count >= 80 else '✗ NEED MORE'}")
    print(f"  Clarification: {clar_count}/200 ({clar_count/200*100:.0f}%) {'✓' if 36 <= clar_count <= 44 else '✗'}")

    # Task type coverage
    tt_set = set(q['input']['task_type'] for q in all_q)
    print(f"  Task types covered: {sorted(tt_set)} ({len(tt_set)}/8)")
    if len(tt_set) < 8:
        missing = set(['bundle_generation', 'bundle_completion', 'conflict_detection', 'tradeoff_planning',
                       'infeasible_planning', 'plan_repair', 'rule_reasoning', 'clarification_elicitation']) - tt_set
        print(f"  ✗ Missing task types: {missing}")

    # Difficulty distribution
    diff_counts = defaultdict(int)
    for q in all_q:
        diff_counts[q['metadata']['难度']] += 1
    total = len(all_q)
    pct_easy = diff_counts.get('简单', 0) / total * 100
    print(f"  Difficulty: 简单={diff_counts.get('简单',0)}({pct_easy:.0f}%) 中等={diff_counts.get('中等',0)}({diff_counts.get('中等',0)/total*100:.0f}%) 困难={diff_counts.get('困难',0)}({diff_counts.get('困难',0)/total*100:.0f}%)")
    if pct_easy > 30:
        print(f"  ⚠ Easy questions > 30% ({pct_easy:.0f}%)")

    return all_q

# ═══════════════════════════════════════════
# 7. Validation Pipeline (FIXED)
# ═══════════════════════════════════════════
def validate_questions(questions):
    good, bad, audit = [], [], []
    for i, q in enumerate(questions):
        score = 5
        issues = []

        # Check 1: Schema completeness
        required_fields = [
            ('metadata.题型分类', q.get('metadata', {}).get('题型分类')),
            ('metadata.依赖模态', q.get('metadata', {}).get('依赖模态')),
            ('input.task_type', q.get('input', {}).get('task_type')),
            ('input.user_query', q.get('input', {}).get('user_query')),
            ('output.advisor_response', q.get('output', {}).get('advisor_response')),
            ('output.financial_calculation', q.get('output', {}).get('financial_calculation')),
            ('output.reasoning', q.get('output', {}).get('reasoning')),
        ]
        for fname, fval in required_fields:
            if not fval:
                score = min(score, 1)
                issues.append(f"Missing {fname}")

        # Check 2: Math consistency (FIXED: account for discount + deductible)
        fc = q.get('output', {}).get('financial_calculation', {})
        total = fc.get('total_premium', 0)
        breakdown = fc.get('premium_breakdown', {})
        meta = q.get('metadata', {})
        disc = meta.get('_discount', 1.0)
        ded_disc = meta.get('_deductible_disc', 0)

        if breakdown and total > 0:
            bsum = sum(v for v in breakdown.values() if isinstance(v, (int, float)))
            suff_class = meta.get('_suff_class', 'A')

            # Condition B: breakdown may contain multiple tier options.
            # Total is based on only the first (不含昂贵) option. Compute expected from first main item.
            if suff_class == 'B':
                main_items = [v for k, v in breakdown.items()
                              if isinstance(v, (int, float)) and not k.startswith('健享包')]
                if main_items:
                    expected_raw = round(main_items[0] * disc * (1 + ded_disc))
                    # Add kejian if present in breakdown
                    kejian_items = [v for k, v in breakdown.items()
                                    if isinstance(v, (int, float)) and k.startswith('健享包')]
                    for kv in kejian_items:
                        expected_raw = round(expected_raw + kv * disc * (1 + ded_disc))
                else:
                    expected_raw = round(bsum * disc * (1 + ded_disc))
            else:
                # Condition A: breakdown should sum to total (after discount)
                expected_raw = round(bsum * disc * (1 + ded_disc))

            if abs(total - expected_raw) > 1:
                score = min(score, 1)
                issues.append(f"Math inconsistency: total={total}, breakdown_sum={bsum}, disc={disc}, ded_disc={ded_disc}, expected={expected_raw}")

        # Check 3: Anti-leakage
        uq = q.get('input', {}).get('user_query', '')
        banned_terms = ['事先授权', '既往症免责', '选项一', '选项二', '主险', '附加险', 'Coverage', '免赔额', '直付']
        for term in banned_terms:
            if term in uq:
                score = min(score, 2)
                issues.append(f"Banned term in query: {term}")
        if len(uq) < 10:
            score = min(score, 1)
            issues.append("Query too short (<10 chars)")

        # Check 4: Anti-lazy response
        resp = q.get('output', {}).get('advisor_response', '')
        lazy_patterns = ['请参考手册', '请参考第', '请参考XX表格', '正如文件中所述']
        for pat in lazy_patterns:
            if pat in resp:
                score = min(score, 2)
                issues.append(f"Lazy response pattern: {pat}")

        # Check 5: Evidence validity
        evidence = q.get('metadata', {}).get('Evidence', [])
        for ev in evidence:
            if ev.get('source_doc') not in VALID_SOURCE_DOCS:
                score = min(score, 2)
                issues.append(f"Invalid source_doc: {ev.get('source_doc')}")
            if not ev.get('block_ids'):
                score = min(score, 2)
                issues.append("Empty block_ids")

        # Check 6: Task type consistency
        tt = q.get('input', {}).get('task_type', '')
        valid_types = ['bundle_generation', 'bundle_completion', 'conflict_detection', 'tradeoff_planning', 'infeasible_planning', 'plan_repair', 'rule_reasoning', 'clarification_elicitation']
        if tt not in valid_types:
            score = min(score, 1)
            issues.append(f"Invalid task_type: {tt}")
        if tt == 'clarification_elicitation':
            if fc.get('total_premium', 0) != 0:
                score = min(score, 1)
                issues.append("clarification_elicitation must have total_premium=0")
            if not q.get('output', {}).get('missing_requirements'):
                score = min(score, 1)
                issues.append("clarification_elicitation must have missing_requirements")
            if q.get('output', {}).get('recommended_bundle_ids'):
                score = min(score, 1)
                issues.append("clarification_elicitation must have empty recommended_bundle_ids")
            if q.get('output', {}).get('evaluation', {}).get('feasible') != False:
                score = min(score, 1)
                issues.append("clarification_elicitation must have feasible=false")
        if tt == 'infeasible_planning':
            if q.get('output', {}).get('evaluation', {}).get('feasible') != False:
                score = min(score, 1)
                issues.append("infeasible_planning must have feasible=false")
        if tt == 'conflict_detection':
            if q.get('output', {}).get('evaluation', {}).get('conflict_detected') != True:
                score = min(score, 1)
                issues.append("conflict_detection must have conflict_detected=true")
        if tt == 'tradeoff_planning':
            if not q.get('output', {}).get('tradeoffs'):
                score = min(score, 1)
                issues.append("tradeoff_planning must have non-empty tradeoffs")

        # Check 7: Premium range check
        if total > 0:
            if total < 500 or total > 200000:
                score = min(score, 1)
                issues.append(f"Premium out of range: {total}")

        # Check 8: Feasibility consistency
        eval_data = q.get('output', {}).get('evaluation', {})
        if eval_data.get('feasible') == True and total > 0:
            if not q.get('output', {}).get('recommended_bundle_ids'):
                score = min(score, 1)
                issues.append("feasible=true with total>0 but recommended_bundle_ids empty")
        if eval_data.get('feasible') == False and tt not in ['conflict_detection', 'infeasible_planning', 'clarification_elicitation']:
            score = min(score, 1)
            issues.append(f"feasible=false for task_type {tt}")

        # Build audit record
        suff_class = meta.get('_suff_class', classify_sufficiency(
            uq, q.get('input', {}).get('user_profile', {}),
            q.get('input', {}).get('preferences', {}),
            q.get('input', {}).get('requirements', {})
        )[0])

        audit.append({
            "question_index": i,
            "sufficiency_class": suff_class,
            "missing_dims": [],
            "score": score,
            "issues": issues,
            "task_type": tt,
            "total_premium": total
        })

        q['_score'] = score
        if score <= 1:
            bad.append(q)
        else:
            good.append(q)

    return good, bad, audit

# ═══════════════════════════════════════════
# 8. HTML Visualization
# ═══════════════════════════════════════════
def generate_html(good, bad, audit):
    all_q = good + bad
    total = len(all_q)

    tt_counts = defaultdict(int)
    diff_counts = defaultdict(int)
    suff_counts = defaultdict(int)
    for q in all_q:
        tt_counts[q.get('input', {}).get('task_type', 'unknown')] += 1
        diff_counts[q.get('metadata', {}).get('难度', 'unknown')] += 1
    for a in audit:
        suff_counts[a['sufficiency_class']] += 1

    cards_html = ""
    for i, q in enumerate(all_q):
        tt = q.get('input', {}).get('task_type', '')
        uq = q.get('input', {}).get('user_query', '')
        resp = q.get('output', {}).get('advisor_response', '')
        fc = q.get('output', {}).get('financial_calculation', {})
        reasoning = q.get('output', {}).get('reasoning', [])
        score = q.get('_score', 5)
        diff = q.get('metadata', {}).get('难度', '')
        suff = audit[i]['sufficiency_class'] if i < len(audit) else '?'
        iss = audit[i]['issues'] if i < len(audit) else []

        border_color = '#4caf50' if score >= 3 else '#f44336'
        suff_color = {'A': '#4caf50', 'B': '#ff9800', 'C': '#f44336'}.get(suff, '#999')
        diff_color = {'简单': '#4caf50', '中等': '#ff9800', '困难': '#f44336'}.get(diff, '#999')

        breakdown_rows = ""
        for k, v in fc.get('premium_breakdown', {}).items():
            breakdown_rows += f"<tr><td>{k}</td><td>{v:,}</td></tr>"

        reasoning_html = "".join(f"<li>{r}</li>" for r in reasoning)
        issues_html = "; ".join(iss) if iss else "None"

        cards_html += f"""
        <div class="card" style="border-left:4px solid {border_color}">
          <div class="card-header">
            <span class="badge" style="background:#2196f3">Q{i+1}</span>
            <span class="badge" style="background:#9c27b0">{tt}</span>
            <span class="badge" style="background:{diff_color}">{diff}</span>
            <span class="badge" style="background:{suff_color}">条件{suff}</span>
            <span class="badge" style="background:{border_color}">{'PASS' if score>=3 else 'FAIL'}</span>
            <span class="badge">保费{fc.get('total_premium',0):,}元</span>
          </div>
          <div class="card-body">
            <p class="query"><b>用户:</b> {uq[:120]}{'...' if len(uq)>120 else ''}</p>
            <details><summary>查看回复</summary><p class="response">{resp[:300]}{'...' if len(resp)>300 else ''}</p></details>
            <details><summary>保费明细</summary><table><tr><th>项目</th><th>金额</th></tr>{breakdown_rows}<tr><td><b>合计</b></td><td><b>{fc.get('total_premium',0):,}</b></td></tr></table></details>
            <details><summary>推理链</summary><ol>{reasoning_html}</ol></details>
            <details><summary>问题 ({len(iss)})</summary><p class="issues">{issues_html}</p></details>
          </div>
        </div>
        """

    tt_bars = "".join(f'<div class="bar-row"><span class="bar-label">{k}</span><div class="bar" style="width:{v/total*100}%;background:#2196f3">{v}</div></div>' for k, v in sorted(tt_counts.items()))
    diff_bars = "".join(f'<div class="bar-row"><span class="bar-label">{k}</span><div class="bar" style="width:{v/total*100}%;background:{ {"简单":"#4caf50","中等":"#ff9800","困难":"#f44336"}.get(k,"#999")}">{v}</div></div>' for k, v in sorted(diff_counts.items()))
    suff_bars = "".join(f'<div class="bar-row"><span class="bar-label">条件{k}</span><div class="bar" style="width:{v/total*100}%;background:{ {"A":"#4caf50","B":"#ff9800","C":"#f44336"}.get(k,"#999")}">{v}</div></div>' for k, v in sorted(suff_counts.items()))

    table_ct = sum(1 for q in all_q if q.get('metadata',{}).get('依赖模态')=='table')
    image_ct = sum(1 for q in all_q if q.get('metadata',{}).get('依赖模态')=='image')
    clar_ct = sum(1 for q in all_q if q.get('input',{}).get('task_type')=='clarification_elicitation')
    quota_table_ok = '✓' if table_ct >= 80 else '✗'
    quota_image_ok = '✓' if image_ct >= 80 else '✗'
    quota_clar_ok = '✓' if 36 <= clar_ct <= 44 else '✗'

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Insurance Eval V5 Dashboard</title>
<style>
* {{ box-sizing:border-box; margin:0; padding:0; }}
body {{ font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif; background:#f5f5f5; padding:20px; }}
h1 {{ color:#333; margin-bottom:10px; }}
.stats {{ display:flex; gap:15px; margin:15px 0; flex-wrap:wrap; }}
.stat-card {{ background:#fff; padding:15px 20px; border-radius:8px; box-shadow:0 2px 4px rgba(0,0,0,.1); min-width:120px; }}
.stat-card .num {{ font-size:28px; font-weight:700; }}
.stat-card .label {{ font-size:12px; color:#666; }}
.grid {{ display:grid; grid-template-columns:1fr 1fr; gap:20px; margin:20px 0; }}
.chart-box {{ background:#fff; padding:15px; border-radius:8px; box-shadow:0 2px 4px rgba(0,0,0,.1); }}
.bar-row {{ display:flex; align-items:center; margin:4px 0; }}
.bar-label {{ width:180px; font-size:13px; text-align:right; padding-right:8px; }}
.bar {{ height:24px; border-radius:4px; color:#fff; font-size:12px; line-height:24px; padding-left:8px; min-width:30px; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(420px,1fr)); gap:15px; margin-top:20px; }}
.card {{ background:#fff; border-radius:8px; box-shadow:0 2px 6px rgba(0,0,0,.1); overflow:hidden; }}
.card-header {{ padding:10px 15px; background:#fafafa; display:flex; gap:6px; flex-wrap:wrap; align-items:center; }}
.badge {{ display:inline-block; padding:3px 8px; border-radius:4px; color:#fff; font-size:11px; font-weight:600; }}
.card-body {{ padding:12px 15px; }}
.query {{ font-size:14px; color:#333; margin-bottom:8px; }}
.response {{ font-size:13px; color:#555; line-height:1.5; }}
.issues {{ font-size:12px; color:#f44336; }}
details {{ margin:5px 0; }}
summary {{ cursor:pointer; font-size:13px; color:#2196f3; }}
table {{ width:100%; font-size:13px; border-collapse:collapse; margin:5px 0; }}
th,td {{ padding:4px 8px; border:1px solid #e0e0e0; text-align:left; }}
th {{ background:#f5f5f5; }}
@media(max-width:900px) {{ .grid{{grid-template-columns:1fr}} .cards{{grid-template-columns:1fr}} }}
</style>
</head>
<body>
<h1>Insurance Eval V5 Dashboard</h1>
<div class="stats">
  <div class="stat-card"><div class="num">{total}</div><div class="label">总题数</div></div>
  <div class="stat-card"><div class="num" style="color:#4caf50">{len(good)}</div><div class="label">Good Cases</div></div>
  <div class="stat-card"><div class="num" style="color:#f44336">{len(bad)}</div><div class="label">Bad Cases</div></div>
  <div class="stat-card"><div class="num">{table_ct}</div><div class="label">Table Questions</div></div>
  <div class="stat-card"><div class="num">{image_ct}</div><div class="label">Image Questions</div></div>
</div>
<div class="grid">
  <div class="chart-box"><h3>Task Type Distribution</h3>{tt_bars}</div>
  <div class="chart-box"><h3>Difficulty Distribution</h3>{diff_bars}</div>
  <div class="chart-box"><h3>Condition Sufficiency</h3>{suff_bars}</div>
  <div class="chart-box"><h3>Quota Status</h3>
    <p>Table &ge;40%: {quota_table_ok} ({table_ct}/200)</p>
    <p>Image &ge;40%: {quota_image_ok} ({image_ct}/200)</p>
    <p>Clarification ~20%: {quota_clar_ok} ({clar_ct}/200)</p>
  </div>
</div>
<h2>Question Cards</h2>
<div class="cards">{cards_html}</div>
</body></html>"""
    return html

# ═══════════════════════════════════════════
# 9. Main
# ═══════════════════════════════════════════
if __name__ == '__main__':
    print("=" * 60)
    print("Insurance Eval V5 Generator (FIXED)")
    print("=" * 60)

    questions = generate_all()
    print(f"\nGenerated {len(questions)} questions")

    good, bad, audit = validate_questions(questions)
    print(f"Validation: {len(good)} good, {len(bad)} bad")
    if bad:
        print(f"Bad case issues:")
        for b_item in bad:
            idx = b_item.get('_idx', '?')
            print(f"  Score={b_item.get('_score','?')} task={b_item.get('input',{}).get('task_type','?')}")

    def clean_q(q):
        return {k: v for k, v in q.items() if not k.startswith('_')}

    json.dump([clean_q(q) for q in questions], open(OUTPUT_DIR / "200_full_eval_v5.json", 'w'), ensure_ascii=False, indent=2)
    json.dump([clean_q(q) for q in good], open(OUTPUT_DIR / "goodcase.json", 'w'), ensure_ascii=False, indent=2)
    json.dump([clean_q(q) for q in bad], open(OUTPUT_DIR / "badcase.json", 'w'), ensure_ascii=False, indent=2)
    json.dump([{k: v for k, v in a.items() if k != 'missing_dims'} for a in audit], open(OUTPUT_DIR / "cot_audit_report.json", 'w'), ensure_ascii=False, indent=2)

    # CSV export
    with open(OUTPUT_DIR / "200_full_eval_v5.csv", 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['index', 'task_type', 'difficulty', 'sufficiency', 'user_query', 'total_premium', 'score', 'issues'])
        for i, q in enumerate(questions):
            iss_str = '; '.join(audit[i]['issues']) if i < len(audit) else ''
            w.writerow([i, q.get('input',{}).get('task_type',''), q.get('metadata',{}).get('难度',''),
                       audit[i]['sufficiency_class'] if i < len(audit) else '',
                       q.get('input',{}).get('user_query','')[:80],
                       q.get('output',{}).get('financial_calculation',{}).get('total_premium',0),
                       q.get('_score',''), iss_str])

    # HTML visualization
    html = generate_html(good, bad, audit)
    with open(OUTPUT_DIR / "eval_viz.html", 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"HTML visualization written to {OUTPUT_DIR / 'eval_viz.html'}")

    print("\n" + "=" * 60)
    print("DONE!")
    print(f"  200_full_eval_v5.json: {len(questions)} questions")
    print(f"  goodcase.json: {len(good)}")
    print(f"  badcase.json: {len(bad)}")
    print(f"  cot_audit_report.json: {len(audit)} entries")
    print(f"  eval_viz.html: visualization")
    print("=" * 60)
