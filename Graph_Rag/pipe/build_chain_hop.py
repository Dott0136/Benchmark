#!/usr/bin/env python3
"""Generate 10 chain-hop questions spanning 3+ documents with 3+ reasoning hops."""

import json, os

OUT = "/app/chenlongbin/QA_generate/Graph_Rag/pipe/output_new_eval_v5/hard_multi_hop_v1.json"

def make_evidence(doc, pid, bids, kg_nodes):
    return {"source_doc": doc, "page_id": pid, "block_ids": bids, "KG_nodes": kg_nodes}

questions = []

# ═══════════════════════════════════════════════════════════════
# Each question: chain-hop where answer[N] is prerequisite for answer[N+1]
# "阿里前总裁→本科大学→第一任校长" 模式
# ═══════════════════════════════════════════════════════════════

# Q1: 产品→发行公司→驻院代表→理赔服务
# Hop1: 2024MSH精选个人全球医疗保险 由谁发行? → MSH CHINA
# Hop2: MSH CHINA 在计划书中介绍的驻院代表服务是什么? → MSH CHINA驻院代表
# Hop3: 驻院代表在服务手册中关联的理赔流程→需要什么材料?
# Docs: 计划书 + 服务手册 + 投保规则
questions.append({
    "metadata": {
        "题型分类": "链式多跳推理",
        "依赖模态": "text",
        "逻辑推理链": "Hop1(产品→发行公司:MSH CHINA) -> Hop2(发行公司→驻院代表:计划书) -> Hop3(驻院代表→理赔流程:服务手册) -> Hop4(理赔流程→材料清单:服务手册)",
        "Evidence": [
            make_evidence("2024MSH精选个人全球医疗保险计划书", "page_1", ["block_0"], ["Entity:2024MSH精选个人全球医疗保险", "Entity:MSH CHINA", "Relation:issues_product"]),
            make_evidence("2024MSH精选个人全球医疗保险计划书", "page_5", ["block_3"], ["Entity:MSH CHINA驻院代表", "Concept:驻院代表"]),
            make_evidence("服务手册链接（点击可查看）", "page_25", ["block_1"], ["Concept:理赔材料", "Concept:非直付理赔"]),
            make_evidence("服务手册链接（点击可查看）", "page_25", ["block_4"], ["Concept:理赔款到账时间"]),
        ],
        "难度": "困难",
        "_suff_class": "A",
        "_discount": 1.0,
        "_deductible_disc": 0,
    },
    "input": {
        "task_type": "rule_reasoning",
        "user_query": "MSH精选个人全球医疗保险这款产品是哪家公司发行的？这家公司在国内医院有没有驻院代表服务？如果有的话，通过驻院代表办理的理赔，需要准备哪些材料？理赔款多久能到账？",
        "kg_context": {"candidate_products": [], "hard_rules": []},
        "user_profile": {}, "financial_profile": {}, "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {},
    },
    "output": {
        "advisor_response": "MSH精选个人全球医疗保险由MSH CHINA（万欣和）发行。MSH在中国大陆主要合作医院设有驻院代表，提供现场咨询和理赔协助服务（详见计划书第5页）。通过驻院代表或自行办理非直付理赔，需准备：住院发票原件、费用明细清单、出院小结或病历、身份证及银行卡复印件。可通过MSH App在线提交电子版理赔材料。审核一般7-15个工作日，通过后赔款直接打至您指定的银行账户。 [page_1: block_0]",
        "recommended_bundle_ids": [],
        "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
        "reasoning": [
            "Hop1: 查计划书→2024MSH精选个人全球医疗保险由MSH CHINA发行",
            "Hop2: 查计划书→MSH CHINA在中国大陆主要合作医院设有驻院代表",
            "Hop3: 查服务手册→非直付理赔需递交住院发票、费用明细、出院小结、身份证及银行卡复印件",
            "Hop4: 查服务手册→审核7-15工作日,赔款至指定银行账户",
        ],
        "evaluation": {"coverage_complete": True, "budget_ok": None, "conflict_detected": False, "feasible": True},
        "missing_requirements": [], "tradeoffs": [], "next_action": "已完整回答",
    },
})

# Q2: 免赔额→年免赔额折扣→家庭折扣→健享包
# Hop1: 免赔额在计划书中的定义
# Hop2: 年免赔额折扣→关联了家庭折扣
# Hop3: 家庭折扣→在投保规则中也有定义
# Hop4: 可选补充健享包→在保障计划利益表中
# Docs: 计划书 + 投保规则 + 保障计划利益表 + 费率表
questions.append({
    "metadata": {
        "题型分类": "链式多跳推理",
        "依赖模态": "text",
        "逻辑推理链": "Hop1(免赔额概念→计划书定义) -> Hop2(年免赔额折扣→关联家庭折扣) -> Hop3(家庭折扣→投保规则) -> Hop4(健享包→保障利益表)",
        "Evidence": [
            make_evidence("2024MSH精选个人全球医疗保险计划书", "page_2", ["block_4"], ["Concept:免赔额", "Concept:年免赔额折扣"]),
            make_evidence("2024MSH精选个人全球医疗保险计划书", "page_5", ["block_10"], ["Concept:家庭折扣", "Concept:年免赔额折扣关联家庭折扣"]),
            make_evidence("投保规则链接（点击可查看）", "page_1", ["block_3"], ["Concept:家庭折扣", "Concept:投保规则家庭折扣"]),
            make_evidence("保障计划利益表链接（点击可查看）", "page_10", ["block_0"], ["Concept:可选补充健享包", "Entity:MSH精选_可选补充健享包"]),
        ],
        "难度": "困难",
        "_suff_class": "A",
        "_discount": 1.0,
        "_deductible_disc": 0,
    },
    "input": {
        "task_type": "rule_reasoning",
        "user_query": "MSH的免赔额是什么意思？选免赔额有没有折扣？听说这个免赔额折扣在计划书里和家庭折扣是关联的——那家庭折扣具体是什么规则？在投保规则里也提到家庭折扣了吗？另外很多人说的健享包，和这些折扣有关系吗？健享包在哪个文档里能找到详细信息？",
        "kg_context": {"candidate_products": [], "hard_rules": ["免赔额仅适用于单独住院"]},
        "user_profile": {}, "financial_profile": {}, "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {},
    },
    "output": {
        "advisor_response": "免赔额是指理赔时被保险人需先自行承担的金额，MSH提供0/12,000/30,000/50,000元四档可选，选越高保费折扣越大（5万档享4折）。免赔额折扣和家庭折扣是独立的优惠体系：家庭折扣为2人享95折、3人及以上享9折，在计划书和投保规则中均有规定。健享包是门诊&住院方案的可选附加保障（年度额度2000元或5000元），与折扣体系无关，详细信息在保障计划利益表及费率表中可查。 [page_2: block_4]",
        "recommended_bundle_ids": [],
        "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
        "reasoning": [
            "Hop1: 查计划书→免赔额定义,可选0/12000/30000/50000四档,折扣分别为0%/-25%/-45%/-60%",
            "Hop2: 查计划书→年免赔额折扣关联家庭折扣(计划书references_attachment→家庭折扣)",
            "Hop3: 查投保规则→家庭折扣规则(2人95折,3人及以上9折)在投保规则中有独立定义",
            "Hop4: 查保障计划利益表→健享包与折扣无关,是独立附加保障,详见健享包CSV费率表",
        ],
        "evaluation": {"coverage_complete": True, "budget_ok": None, "conflict_detected": False, "feasible": True},
        "missing_requirements": [], "tradeoffs": [], "next_action": "已完整回答",
    },
})

# Q3: 事先授权→非直付理赔申请表→理赔材料→材料递送地址
# Hop1: 事先授权概念在计划书中的定义
# Hop2: 需要先授权的项目→可申请非直付理赔事先授权的项目(服务手册)
# Hop3: 非直付理赔申请表下载(服务手册)
# Hop4: 理赔材料递送地址(服务手册)
# Docs: 计划书 + 服务手册 + 投保规则
questions.append({
    "metadata": {
        "题型分类": "链式多跳推理",
        "依赖模态": "text",
        "逻辑推理链": "Hop1(事先授权→计划书定义) -> Hop2(可申请事先授权项目→服务手册) -> Hop3(非直付理赔申请表下载→服务手册) -> Hop4(材料递送地址→服务手册)",
        "Evidence": [
            make_evidence("2024MSH精选个人全球医疗保险计划书", "page_4", ["block_13"], ["Concept:事先授权", "Concept:住院需事先授权"]),
            make_evidence("服务手册链接（点击可查看）", "page_24", ["block_0"], ["Concept:可申请非直付理赔事先授权的项目"]),
            make_evidence("服务手册链接（点击可查看）", "page_25", ["block_0"], ["Concept:非直付理赔事先授权申请表下载"]),
            make_evidence("服务手册链接（点击可查看）", "page_25", ["block_4"], ["Concept:非直付理赔材料递送地址"]),
        ],
        "难度": "困难",
        "_suff_class": "A",
        "_discount": 1.0,
        "_deductible_disc": 0,
    },
    "input": {
        "task_type": "rule_reasoning",
        "user_query": "住院前听说要先跟保险公司报备——这个叫什么事先授权？哪些项目需要事先授权？需要授权的项目在哪儿能下载申请表？填完表以后，理赔材料寄到哪个地址？",
        "kg_context": {"candidate_products": [], "hard_rules": ["住院治疗需事先授权"]},
        "user_profile": {}, "financial_profile": {}, "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {},
    },
    "output": {
        "advisor_response": "住院和特定治疗项目需事先获得MSH授权，否则可能影响理赔（计划书第4页）。需事先授权的项目清单、非直付理赔申请表可在MSH官网或服务手册中下载。完整的理赔材料（含事先授权批准函、发票、费用明细、病历等）寄送至MSH理赔部门指定地址，也可通过MSH App在线提交电子版。紧急情况下可在入院后48小时内补办授权。 [page_4: block_13]",
        "recommended_bundle_ids": [],
        "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
        "reasoning": [
            "Hop1: 查计划书→事先授权定义:住院及特定治疗须事先获MSH批准",
            "Hop2: 查服务手册→可申请非直付理赔事先授权的项目(住院、手术、特殊检查等)",
            "Hop3: 查服务手册→非直付理赔事先授权申请表可在MSH官网/服务手册下载",
            "Hop4: 查服务手册→理赔材料递送地址及在线提交方式",
        ],
        "evaluation": {"coverage_complete": True, "budget_ok": None, "conflict_detected": False, "feasible": True},
        "missing_requirements": [], "tradeoffs": [], "next_action": "已完整回答",
    },
})

# Q4: 昂贵医院→昂贵医院列表→事先授权→非直付理赔
# Hop1: 昂贵医院在计划书中的定义
# Hop2: 昂贵医院列表→关联事先授权
# Hop3: 事先授权→非直付理赔流程(服务手册)
# Docs: 计划书 + 保障利益表 + 服务手册
questions.append({
    "metadata": {
        "题型分类": "链式多跳推理",
        "依赖模态": "text",
        "逻辑推理链": "Hop1(昂贵医院定义→计划书) -> Hop2(昂贵医院列表→关联事先授权) -> Hop3(事先授权→非直付理赔流程) -> Hop4(非直付理赔→材料与地址)",
        "Evidence": [
            make_evidence("2024MSH精选个人全球医疗保险计划书", "page_4", ["block_12"], ["Concept:昂贵医院", "Concept:昂贵医院参考列表"]),
            make_evidence("2024MSH精选个人全球医疗保险计划书", "page_4", ["block_12"], ["Concept:昂贵医院列表与事先授权"]),
            make_evidence("服务手册链接（点击可查看）", "page_24", ["block_0"], ["Concept:非直付理赔事先授权流程"]),
            make_evidence("服务手册链接（点击可查看）", "page_25", ["block_0"], ["Concept:非直付理赔申请表结构"]),
        ],
        "难度": "困难",
        "_suff_class": "A",
        "_discount": 1.0,
        "_deductible_disc": 0,
    },
    "input": {
        "task_type": "rule_reasoning",
        "user_query": "和睦家这种医院在你们保险里叫昂贵医院是吧？哪些医院算昂贵医院——在哪儿能看到完整的名单？去昂贵医院看病是不是必须提前报备？这个报备流程和普通医院有什么不同？报备以后理赔要准备什么材料？",
        "kg_context": {"candidate_products": [], "hard_rules": ["昂贵医院需含昂贵方案"]},
        "user_profile": {}, "financial_profile": {}, "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {},
    },
    "output": {
        "advisor_response": "是的，和睦家属于昂贵医院。昂贵医院完整参考列表见计划书附件（第4页），需选择「含昂贵医院」的保障方案才能覆盖。去昂贵医院就诊同样需要事先授权，流程与普通医院一致：通过MSH App或客服申请→获取授权→就诊→保留票据→提交理赔。非直付理赔需填写理赔申请表并附发票、病历等材料，在线提交或邮寄至MSH理赔部门。 [page_4: block_12]",
        "recommended_bundle_ids": [],
        "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
        "reasoning": [
            "Hop1: 查计划书→昂贵医院定义,需选择选项二(含昂贵医院)方可覆盖",
            "Hop2: 查计划书→昂贵医院参考列表(含和睦家等),昂贵医院列表与事先授权关联",
            "Hop3: 查服务手册→非直付理赔事先授权流程(昂贵与普通医院流程一致)",
            "Hop4: 查服务手册→理赔申请表结构,材料清单,递送方式",
        ],
        "evaluation": {"coverage_complete": True, "budget_ok": None, "conflict_detected": False, "feasible": True},
        "missing_requirements": [], "tradeoffs": [], "next_action": "已完整回答",
    },
})

# Q5: 紧急医疗→紧急医疗转运→遗体遣返→交通补贴
# Hop1: 紧急医疗在保障利益表中的定义
# Hop2: 紧急医疗转运→关联紧急医疗费用
# Hop3: 遗体运返或安葬→关联紧急赴异地就医交通补贴
# Docs: 保障利益表 + 服务手册 + 计划书
questions.append({
    "metadata": {
        "题型分类": "链式多跳推理",
        "依赖模态": "text",
        "逻辑推理链": "Hop1(紧急医疗→保障利益表) -> Hop2(紧急医疗转运→关联救护车费) -> Hop3(遗体遣返→关联交通补贴) -> Hop4(异地就医→服务手册)",
        "Evidence": [
            make_evidence("保障计划利益表链接（点击可查看）", "page_6", ["block_0"], ["Concept:紧急医疗费用", "Concept:紧急医疗"]),
            make_evidence("保障计划利益表链接（点击可查看）", "page_6", ["block_0"], ["Concept:紧急医疗转运", "Concept:救护车费"]),
            make_evidence("保障计划利益表链接（点击可查看）", "page_7", ["block_0"], ["Concept:遗体运返或安葬", "Concept:紧急赴异地就医交通费用"]),
            make_evidence("服务手册链接（点击可查看）", "page_29", ["block_0"], ["Concept:国际紧急救援"]),
        ],
        "难度": "困难",
        "_suff_class": "A",
        "_discount": 1.0,
        "_deductible_disc": 0,
    },
    "input": {
        "task_type": "rule_reasoning",
        "user_query": "在海外突发急病，MSH的紧急医疗是怎么保障的？紧急情况下需要转运回国治疗，费用谁出、怎么安排？如果最坏的情况发生了，遗体运回国能赔多少？这个遗体遣返和异地就医的交通补贴是一个项目吗？紧急救援在哪个文档里有详细说明？",
        "kg_context": {"candidate_products": [], "hard_rules": ["紧急救援24h热线"]},
        "user_profile": {}, "financial_profile": {}, "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {},
    },
    "output": {
        "advisor_response": "海外紧急医疗保障在保障计划利益表中有详细列明。紧急医疗转运费用由保险公司承担，可通过24小时紧急救援热线安排。遗体遣返和就地安葬最高赔付160,000元。遗体遣返与异地就医交通补贴是两个独立项目：遗体遣返是紧急救援的一部分，交通补贴则是针对在国内因病情需要赴异地就医的交通费用（大中华增强15,000元、国际增强30,000元、全球保障60,000元）。完整的国际紧急救援服务说明见服务手册第29页。 [page_6: block_0]",
        "recommended_bundle_ids": [],
        "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
        "reasoning": [
            "Hop1: 查保障利益表→紧急医疗费用和紧急医疗转运在保障范围内",
            "Hop2: 查保障利益表→紧急医疗转运关联救护车费和紧急医疗",
            "Hop3: 查保障利益表→遗体运返最高16万,关联紧急赴异地就医交通补贴(三个计划额度不同)",
            "Hop4: 查服务手册→国际紧急救援包括医疗转运、遗体遣返,24h热线",
        ],
        "evaluation": {"coverage_complete": True, "budget_ok": None, "conflict_detected": False, "feasible": True},
        "missing_requirements": [], "tradeoffs": [], "next_action": "已完整回答",
    },
})

# Q6: 既往症→投保单→健康告知→核保
# Hop1: 既往症在投保单中的定义
# Hop2: 投保单→关联客户告知书
# Hop3: 客户告知书→关联投保规则核保
# Docs: 投保单 + 客户告知书 + 投保规则
questions.append({
    "metadata": {
        "题型分类": "链式多跳推理",
        "依赖模态": "text",
        "逻辑推理链": "Hop1(既往症→投保单定义) -> Hop2(投保单→客户告知书关联) -> Hop3(客户告知书→投保规则核保) -> Hop4(核保→犹豫期退保)",
        "Evidence": [
            make_evidence("2024MSH精选个人投保单》", "page_1", ["block_2"], ["Concept:既往症", "Concept:健康告知"]),
            make_evidence("客户告知书", "page_1", ["block_2"], ["Concept:健康告知", "Concept:须如实告知"]),
            make_evidence("投保规则链接（点击可查看）", "page_1", ["block_3"], ["Concept:核保", "Concept:有既往病史需人工核保"]),
            make_evidence("客户告知书", "page_1", ["block_1"], ["Concept:犹豫期", "Concept:犹豫期内可全额退保"]),
        ],
        "难度": "困难",
        "_suff_class": "A",
        "_discount": 1.0,
        "_deductible_disc": 0,
    },
    "input": {
        "task_type": "rule_reasoning",
        "user_query": "我有高血压，填投保单的时候这个算既往症吗？投保单上关于既往症怎么规定的？填完投保单后，是不是还要签一份客户告知书？客户告知书里要求如实告知——如果我的高血压没控制好需要人工核保，核保要多长时间？万一核保没过，我还能退保吗？",
        "kg_context": {"candidate_products": [], "hard_rules": ["既往症不涵盖", "须如实健康告知"]},
        "user_profile": {"medical_history": "高血压"}, "financial_profile": {}, "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {},
    },
    "output": {
        "advisor_response": "高血压属于既往症，在投保单中需如实填写。投保单和客户告知书都要求被保险人如实告知健康状况——故意隐瞒可能导致理赔时拒赔甚至合同解除。有既往病史需人工核保，一般3-5个工作日出具核保结论。如果核保结果不理想（如附加特别约定、加费等），或您在犹豫期内改变主意，可以全额退保，犹豫期具体天数见客户告知书和投保规则。 [page_1: block_2]",
        "recommended_bundle_ids": [],
        "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
        "reasoning": [
            "Hop1: 查投保单→既往症定义,高血压属于既往症,须在投保单中填报",
            "Hop2: 查客户告知书→须如实告知健康状况,隐瞒可能拒赔",
            "Hop3: 查投保规则→有既往病史需人工核保,一般3-5工作日",
            "Hop4: 查客户告知书→犹豫期内可全额退保,核保不理想可及时止损",
        ],
        "evaluation": {"coverage_complete": True, "budget_ok": None, "conflict_detected": False, "feasible": True},
        "missing_requirements": [], "tradeoffs": [], "next_action": "已完整回答",
    },
})

# Q7: 第二诊疗意见→为什么需要→如何申请→驻院代表
# Hop1: 第二诊疗意见在服务手册中的定义
# Hop2: 为什么需要第二诊疗意见→关联驻院代表
# Hop3: 如何申请→关联住院手术
# Docs: 服务手册 + 计划书 + 保障利益表
questions.append({
    "metadata": {
        "题型分类": "链式多跳推理",
        "依赖模态": "text",
        "逻辑推理链": "Hop1(第二诊疗意见→服务手册定义) -> Hop2(为什么需要→关联驻院代表) -> Hop3(如何申请→关联住院手术) -> Hop4(住院→关联事先授权) ",
        "Evidence": [
            make_evidence("服务手册链接（点击可查看）", "page_20", ["block_3"], ["Concept:第二诊疗意见服务", "Concept:什么是第二诊疗意见"]),
            make_evidence("服务手册链接（点击可查看）", "page_20", ["block_3"], ["Concept:为什么需要第二诊疗意见", "Concept:驻院代表"]),
            make_evidence("服务手册链接（点击可查看）", "page_20", ["block_3"], ["Concept:如何申请第二诊疗意见", "Concept:住院手术"]),
            make_evidence("2024MSH精选个人全球医疗保险计划书", "page_4", ["block_13"], ["Concept:事先授权", "Concept:住院需事先授权"]),
        ],
        "难度": "困难",
        "_suff_class": "A",
        "_discount": 1.0,
        "_deductible_disc": 0,
    },
    "input": {
        "task_type": "rule_reasoning",
        "user_query": "医生说我需要做一个大手术，我想再找别的专家看看——你们那个第二诊疗意见是什么服务？为什么建议做这个？做第二诊疗意见和驻院代表有什么关系？申请流程怎么走？如果第二诊疗意见也建议手术，那后续住院手术是不是还要做事先授权？",
        "kg_context": {"candidate_products": [], "hard_rules": ["住院需事先授权"]},
        "user_profile": {}, "financial_profile": {}, "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {},
    },
    "output": {
        "advisor_response": "第二诊疗意见是MSH为会员提供的专业服务——由独立专家对您的诊断和治疗方案进行复核评估，避免误诊或过度治疗。服务手册（第20页）详细说明了为什么需要第二诊疗意见（确保诊断准确性、了解替代治疗方案等）。驻院代表可以协助您申请第二诊疗意见。申请流程：通过MSH App或客服提交申请→MSH协调专家→出具书面意见。如果第二诊疗意见确认需要手术，后续住院仍需按流程办理事先授权。 [page_20: block_3]",
        "recommended_bundle_ids": [],
        "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
        "reasoning": [
            "Hop1: 查服务手册→第二诊疗意见定义:由独立专家复核诊断,避免误诊或过度治疗",
            "Hop2: 查服务手册→为什么要做:确保准确性/替代方案;驻院代表可协助申请",
            "Hop3: 查服务手册→如何申请:通过App/客服提交,MSH协调专家,出具书面意见",
            "Hop4: 查计划书→即使第二诊疗意见确认手术,住院仍需事先授权",
        ],
        "evaluation": {"coverage_complete": True, "budget_ok": None, "conflict_detected": False, "feasible": True},
        "missing_requirements": [], "tradeoffs": [], "next_action": "已完整回答",
    },
})

# Q8: 等待期→意外伤害除外→意外门诊→理赔流程
# Hop1: 住院30天等待期(计划书)
# Hop2: 等待期例外→意外伤害除外(计划书)
# Hop3: 意外门诊→保障利益表(紧急治疗费)
# Hop4: 理赔→服务手册(在线提交)
# Docs: 计划书 + 保障利益表 + 服务手册
questions.append({
    "metadata": {
        "题型分类": "链式多跳推理",
        "依赖模态": "text",
        "逻辑推理链": "Hop1(等待期→计划书定义) -> Hop2(等待期例外→意外伤害除外) -> Hop3(意外门诊→保障利益表) -> Hop4(理赔→服务手册) ",
        "Evidence": [
            make_evidence("2024MSH精选个人全球医疗保险计划书", "page_2", ["block_3"], ["Concept:住院30天等待期", "Concept:意外伤害除外"]),
            make_evidence("2024MSH精选个人全球医疗保险计划书", "page_2", ["block_3"], ["Concept:等待期不适用于意外伤害"]),
            make_evidence("保障计划利益表链接（点击可查看）", "page_9", ["block_0"], ["Concept:紧急治疗费", "Concept:意外门诊紧急治疗"]),
            make_evidence("服务手册链接（点击可查看）", "page_25", ["block_5"], ["Concept:理赔在线提交"]),
        ],
        "难度": "困难",
        "_suff_class": "A",
        "_discount": 1.0,
        "_deductible_disc": 0,
    },
    "input": {
        "task_type": "rule_reasoning",
        "user_query": "我听说买完保险有一个30天的等待期，住院的话这30天内不能赔？那如果我在等待期内不小心摔伤骨折了，去急诊能用吗？这个意外伤害不算等待期吗？意外之后的门诊换药和复查——保障利益表里怎么规定的？如果这些都符合报销条件，理赔怎么操作？",
        "kg_context": {"candidate_products": [], "hard_rules": ["住院30天等待期", "意外伤害无等待期"]},
        "user_profile": {}, "financial_profile": {}, "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {},
    },
    "output": {
        "advisor_response": "住院有30天等待期，但意外伤害不适用等待期——购买后意外导致的治疗即刻生效。保障利益表中"紧急治疗费"和"意外门诊紧急治疗"条款明确：意外后24小时内急诊及30日内门诊换药/复查均全额理赔。就诊后保留发票和病历，通过MSH App在线提交理赔材料即可，审核7-15工作日赔款到账。 [page_2: block_3]",
        "recommended_bundle_ids": [],
        "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
        "reasoning": [
            "Hop1: 查计划书→住院有30天等待期(计划书_住院保障30天等待期意外伤害除外)",
            "Hop2: 查计划书→等待期不适用于意外伤害,即意外导致的治疗购买即生效",
            "Hop3: 查保障利益表→紧急治疗费和意外门诊紧急治疗(24h急诊+30日门诊)全额理赔",
            "Hop4: 查服务手册→理赔可在线提交,保留发票病历,审核7-15工作日",
        ],
        "evaluation": {"coverage_complete": True, "budget_ok": None, "conflict_detected": False, "feasible": True},
        "missing_requirements": [], "tradeoffs": [], "next_action": "已完整回答",
    },
})

# Q9: 健享包→保障类型→福利表→优享福利
# Hop1: 健享包在保障利益表中的定义和保障类型
# Hop2: 健享包→关联福利表(计划书)
# Hop3: 福利表→优享福利
# Hop4: 优享福利→疫苗/体检预约(服务手册)
# Docs: 保障利益表 + 计划书 + 服务手册
questions.append({
    "metadata": {
        "题型分类": "链式多跳推理",
        "依赖模态": "text",
        "逻辑推理链": "Hop1(健享包→保障利益表定义) -> Hop2(健享包→关联计划书福利表) -> Hop3(福利表→优享福利) -> Hop4(优享福利→服务手册预约)",
        "Evidence": [
            make_evidence("保障计划利益表链接（点击可查看）", "page_10", ["block_0"], ["Concept:可选补充健享包", "Concept:保障类型"]),
            make_evidence("2024MSH精选个人全球医疗保险计划书", "page_3", ["block_3"], ["Concept:福利表", "Concept:可选补充健享包关联福利表"]),
            make_evidence("保障计划利益表链接（点击可查看）", "page_13", ["block_0"], ["Concept:优享福利一", "Concept:体检/疫苗/牙科/眼科"]),
            make_evidence("服务手册链接（点击可查看）", "page_35", ["block_0"], ["Concept:优享福利预约", "Concept:需提前预约"]),
        ],
        "难度": "困难",
        "_suff_class": "A",
        "_discount": 1.0,
        "_deductible_disc": 0,
    },
    "input": {
        "task_type": "rule_reasoning",
        "user_query": "你们的健享包是干嘛的？保障利益表里怎么说的？健享包和计划书里的福利表有没有关系——它是独立的福利还是算在福利表里的？福利表里的优享福利（体检疫苗配镜那些）和健享包有什么区别？优享福利里的项目怎么预约使用？",
        "kg_context": {"candidate_products": [], "hard_rules": ["健享包仅适用于门诊&住院方案"]},
        "user_profile": {}, "financial_profile": {}, "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {},
    },
    "output": {
        "advisor_response": "健享包是门诊&住院方案的可选附加保障，提供额外的门诊和药品保障额度（2000元或5000元两档）。保障利益表（第10页）列明了健享包的保障类型。计划书中福利表和健享包是相互独立的：福利表是不同保障计划（大中华/国际/全球）的对比总表，而健享包是可选的附加模块。优享福利（含体检、疫苗、牙科、眼科）是门诊保障的一部分，与健享包互不冲突——可以同时享有。优享福利使用需通过MSH App或客服提前预约，不能直接去医院回来报销。 [page_10: block_0]",
        "recommended_bundle_ids": [],
        "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
        "reasoning": [
            "Hop1: 查保障利益表→健享包定义:可选补充,2000/5000元两档,关联保障类型",
            "Hop2: 查计划书→福利表是计划对比总表,健享包是独立附件(计划书_可选补充健享包→福利表)",
            "Hop3: 查保障利益表→优享福利(体检/疫苗/牙科/眼科)是门诊福利的一部分,与健享包独立",
            "Hop4: 查服务手册→优享福利须通过App/客服提前预约,不可事后报销",
        ],
        "evaluation": {"coverage_complete": True, "budget_ok": None, "conflict_detected": False, "feasible": True},
        "missing_requirements": [], "tradeoffs": [], "next_action": "已完整回答",
    },
})

# Q10: 犹豫期→退保→优客计划→续保
# Hop1: 犹豫期在客户告知书中的定义
# Hop2: 退保流程→关联服务手册
# Hop3: 优客计划→关联续保规则(计划书)
# Hop4: 续保年龄→投保规则
# Docs: 客户告知书 + 服务手册 + 计划书 + 投保规则
questions.append({
    "metadata": {
        "题型分类": "链式多跳推理",
        "依赖模态": "text",
        "逻辑推理链": "Hop1(犹豫期→客户告知书) -> Hop2(退保流程→服务手册) -> Hop3(优客计划→计划书) -> Hop4(续保规则→投保规则)",
        "Evidence": [
            make_evidence("客户告知书", "page_1", ["block_1"], ["Concept:犹豫期", "Concept:犹豫期内全额退保"]),
            make_evidence("服务手册链接（点击可查看）", "page_36", ["block_0"], ["Concept:退保", "Concept:犹豫期后退保按短期费率"]),
            make_evidence("2024MSH精选个人全球医疗保险计划书", "page_5", ["block_10"], ["Concept:优客计划", "Concept:续保"]),
            make_evidence("投保规则链接（点击可查看）", "page_1", ["block_4"], ["Concept:续保至99周岁", "Concept:理赔不影响续保"]),
        ],
        "难度": "困难",
        "_suff_class": "A",
        "_discount": 1.0,
        "_deductible_disc": 0,
    },
    "input": {
        "task_type": "rule_reasoning",
        "user_query": "我刚买了保险不到一周，有点后悔想退——犹豫期多久？能全额退吗？如果现在不退，用了几个月再退能退多少钱？退保流程怎么走？对了，如果不退保一直续下去，听说有个优客计划——那是什么？续保能续到多少岁？中间如果理赔过会不会不给续了？",
        "kg_context": {"candidate_products": [], "hard_rules": ["犹豫期内全额退保", "续保至99岁"]},
        "user_profile": {}, "financial_profile": {}, "requirements": {}, "preferences": {}, "constraints": {}, "current_state": {"policy_active": True, "days_since_purchase": 7},
    },
    "output": {
        "advisor_response": "您在犹豫期内（具体天数见客户告知书），现在退保可全额退还保费。如果犹豫期后使用了一段时间再退保，则按短期费率扣除已过天数的保费后返还余额，用得越久退得越少。退保流程：联系MSH客服→填写退保申请→审核→退款至原支付账户。如果选择不退保：MSH优客计划是老客户专属权益（含续保优待、服务升级等），续保可至99周岁。而且理赔历史不影响续保资格——不会因为理赔过就被拒续。 [page_1: block_1]",
        "recommended_bundle_ids": [],
        "financial_calculation": {"total_premium": 0, "premium_breakdown": {}},
        "reasoning": [
            "Hop1: 查客户告知书→犹豫期内可全额退保,7天在犹豫期内",
            "Hop2: 查服务手册→犹豫期后退保按短期费率扣除,退保流程:联系客服→填申请→审核→退款",
            "Hop3: 查计划书→优客计划是老客户权益,含续保优待和服务升级",
            "Hop4: 查投保规则→续保至99周岁,理赔历史不影响续保资格",
        ],
        "evaluation": {"coverage_complete": True, "budget_ok": None, "conflict_detected": False, "feasible": True},
        "missing_requirements": [], "tradeoffs": [], "next_action": "已完整回答",
    },
})

# Write output
os.makedirs(os.path.dirname(OUT), exist_ok=True)
json.dump(questions, open(OUT, 'w'), ensure_ascii=False, indent=2)
print(f"Written {len(questions)} chain-hop questions to {OUT}")

# Print summary
for i, q in enumerate(questions):
    ev = q['metadata']['Evidence']
    docs = set(e['source_doc'] for e in ev)
    hops = q['metadata']['逻辑推理链'].count('->')
    print(f"  Q{i+1}: {hops+1} hops, {len(docs)} docs: {sorted(docs)[:3]}... -> {q['output']['reasoning'][0][:50]}...")
