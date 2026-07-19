# 健康调查问卷

## 1. 业务摘要
本章节提供了健康调查问卷的详细内容，要求主被保险人及其附属被保险人回答一系列关于其健康状况的问题。每个问题都需要以“是”或“否”作答，并在回答“是”时提供详细的解释和医疗报告。

## 2. 核心规则详解（含数据重建）

### 基本规则
请就主被保险人及其每一附属被保险人的健康状况回答下列问题。投保单上所有勾选事项请以“√”表示。若答案为“是”请详细说明 **[page_4: block_1]**。

### 问题列表
1. 曾住过院或做过手术？  
   Been admitted to a hospital/other medical facility or had surgery?  
   - 是 **[page_4: block_6]**
   - 否 **[page_4: block_8]**

2. 曾伤残过或治疗费超过人民币40,000元？  
   Been disabled and/or incurred medical costs exceeding RMB 40,000?  
   - 是 **[page_4: block_12]**
   - 否 **[page_4: block_14]**

3. 体检时被告知有任何异常？  
   Been told that there was any abnormity during checkup?  
   - 是 **[page_4: block_18]**
   - 否 **[page_4: block_20]**

4. 曾因病或遭受意外伤害而休病假30日或以上？  
   Suffered from a disease or an accident entailing 30 days or more sick leave and/or medical treatment?  
   - 是 **[page_4: block_24]**
   - 否 **[page_4: block_26]**

5. 在一年内有入院或手术安排？  
   Scheduled surgery/inpatient treatment in one year?  
   - 是 **[page_4: block_30]**
   - 否 **[page_4: block_32]**

6. 有不适症状、曾经被诊断有或治疗过以下情况：
   - A. 慢性咳嗽，咯痰，咯血，哮喘，呼吸困难，支气管扩张，气胸，肺气肿，结核，胸膜炎，慢性支气管炎或其他呼吸系统疾病？  
     Chronic cough, expectoration, hemoptysis, asthma, difficulty breathing, bronchiectasis, pneumothorax, emphysema, tuberculosis, pleurisy, chronic bronchitis, or other diseases of the respiratory system?  
     - 是 **[page_4: block_38]**
     - 否 **[page_4: block_40]**
   - B. 腰痛，尿频，尿急，尿痛，排尿困难，血尿，蛋白尿，尿量异常，夜尿增多，肾或尿路结石，肾炎，肾病，肾囊肿，肾积水或其他泌尿系统疾病？  
     Back pain, frequent urination, urgency of urination, pain in urination, difficulty urinating, blood or protein in the urine, abnormal amount of urine, nocturia, kidney and urinary tract stone, nephritis, nephropathy, renal cyst, hydronephrosis, or other urinary system problems?  
     - 是 **[page_4: block_44]**
     - 否 **[page_4: block_46]**
   - C. 返酸，嗳气，恶心，腹胀，腹痛，便秘，腹泻，呕血，黑便，便血，黄疸，吞咽困难，溃疡，肠炎，胃病，疝气，直肠疾病，乙肝病毒携带，肝脏疾病，胆囊疾病，胰腺疾病或其他消化系统疾病？  
     Belch, nausea, abdominal distention, abdominal pain, constipation, diarrhea, hematemesis, melena, hematochezia, jaundice, difficulty swallowing, ulcer, colitis, stomach problems, hernia, rectal problems, HBV Carrier, liver disorders, gall bladder disorder, pancreas problems or other digestive system problems?  
     - 是 **[page_4: block_50]**
     - 否 **[page_4: block_52]**
   - D. 心悸，活动后气促，咯血，静脉曲张，胸部不适或胸闷，晕厥，风湿热或心脏杂音，心律不齐，心肌炎，心血管疾病，心肌梗死，中风，动脉瘤，冠心病，高血压，高血脂，或其他循环系统疾病？  
     Palpitation, tachypnea after exercise, hemoptysis, varicose veins extremity, chest discomfort or pressure, syncope, rheumatic fever or Heart murmur, arrhythmia, myocarditis, cardiovascular disease, myocardial infarction, stroke, aneurysm, coronary heart disease, hypertension, hyperlipaemia, or other circulatory system disorder?  
     - 是 **[page_4: block_56]**
     - 否 **[page_4: block_58]**
   - E. 头昏，牙龈出血，鼻出血，皮下出血，紫癜，骨痛，贫血或其他血液系统疾病？  
     Dizziness, nosebleed, subcutaneous, hemorrhage, purpura, pain in bone, anemia, or other blood system disorders?  
     - 是 **[page_4: block_62]**
     - 否 **[page_4: block_64]**
   - F. 关节炎，痛风，腰背痛，颈椎病，腰椎病，肌肉萎缩，神经损害或其他肌肉骨骼 / 关节疾病？  
     Arthritis, gout, neck pain, back and lumbar pain, cervical vertebral disease, lumbar vertebral disease, myophagism, nervous lesion or musculoskeletal/joint problems?  
     - 是 **[page_4: block_67]**
     - 否 **[page_4: block_69]**
   - G. 多汗，多尿，双手震颤，肥胖，色素沉着，闭经，糖尿病，甲状腺疾病，或其他代谢和内分泌系统疾病？  
     Hyperhidrosis, polyuria, tremor on hands, obesity, pigmentation, amenorrhea, diabetes, thyroid diseases, or other metabolism and endocrine system problems?  
     - 是 **[page_5: block_6]**
     - 否 **[page_5: block_7]**
   - H. 头昏，眩晕，晕厥，记忆力减退，视力障碍，意识障碍，震颤，抽搐，惊厥，瘫痪，感觉异常，癫痫，失去知觉或其他神经系统疾病？  
     Dizziness, vertigo, syncope, hypomnesis, disturbance of vision, disturbance of consciousness, tremor, convulsions, seizure, paralysis, sensory abnormality, epilepsy, loss of consciousness or other nerve system disorder?  
     - 是 **[page_5: block_12]**
     - 否 **[page_5: block_13]**
   - I. 前列腺疾病，乳腺癌，乳腺炎，月经不调，月经过多，子宫内膜异位症，子宫异常增大，卵巢囊肿，不孕不育，或其他男 / 女性生殖系统疾病？  
     Prostate disorder, mastalgia, mastitis, Irregular menstruation, menorrhagia, endometriosis, abnormal growth in the uterus, ovarian cyst, Infertility, or other diseases of the male/female reproductive organs, including venereal diseases?  
     - 是 **[page_5: block_18]**
     - 否 **[page_5: block_19]**
   - J. 癌症，瘤或肿块，结节，息肉，囊肿，腺体、淋巴结或器官增生肿大，皮肤疾病或色素沉着，乳房异常增生或其他相关的疾病？  
     Cancer, tumor or mass, nodules, polyps, cysts, enlarged glands, lymph nodes or organ, disorders of the skin or pigmentation, abnormal growth in the breasts or any related conditions?  
     - 是 **[page_5: block_24]**
     - 否 **[page_5: block_25]**
   - K. HIV病毒感染，艾滋病，艾滋病相关综合征或其他免疫系统疾病，传染病或性病？  
     HIV infection, AIDS, AIDS-related complex or other immune deficiency disorders, infection problems or venereal diseases?  
     - 是 **[page_5: block_30]**
     - 否 **[page_5: block_31]**
   - L. 酗酒，吸毒，药物滥用，精神/神经、行为、情感或饮食障碍？  
     Alcohol or substance abuse, mental/nervous, behavioral, emotional, or eating disorders?  
     - 是 **[page_5: block_36]**
     - 否 **[page_5: block_37]**
   - M. 白内障、青光眼或其他眼疾患；听力损失；任何耳鼻喉疾患？  
     Cataracts; glaucoma; or any eye disorder; hearing loss; or any ear nose, or throat disorder?  
     - 是 **[page_5: block_42]**
     - 否 **[page_5: block_43]**
   - N. 伤残性疾病，身体缺陷，生长发育异常，智力低下，遭受意外伤害影响、先天性疾病，遗传性疾病，基因缺陷，家族病史？  
     Disabling illness, physical defect, heteroplasia, amentia, suffers from the consequences of accident, Congenital disease, hereditary disease, genetic defect, any family medical history?  
     - 是 **[page_5: block_48]**
     - 否 **[page_5: block_49]**
   - O. 女性主/附属被保险人适用：  
     Female primary/dependent insured are applied:
     - a. 现在怀孕了吗？  
       Now pregnant?  
       - 是 **[page_5: block_50]**
       - 否 **[page_5: block_51]**
     - b. 是否有怀孕并发症？如有，请提供详细病历资料。  
       Have any complications of pregnancy? If yes, please present medical record.  
       - 是 **[page_5: block_52]**
       - 否 **[page_5: block_53]**
     - c. 预产期：  
       Expected date of delivery:  
       - 是 **[page_5: block_54]**
       - 否 **[page_5: block_55]**
   - P. 除了以上情况主被保险人或其附属被保险人：
     Other than previously stated:
     - a. 每天抽烟超过15支或以任何方式食用烟草？  
       Smoke more than 15 cigarettes per day or use tobacco in any form?  
       - 是 **[page_5: block_58]**
       - 否 **[page_5: block_59]**
     - b. 在过去5年中，一年内体重增加或减少超过12公斤或25磅？  
       Within the past 5 years, gained or lost more than 12kg or 25lbs during 12 months?  
       - 是 **[page_5: block_60]**
       - 否 **[page_5: block_61]**
     - c. 其他的A-O中未列出的症状/疾病（无论是否已向医生或其它医疗保健人士咨询、就诊）？如果有，在下面的表格中请详细描述。  
       Any other medical condition that has not been disclosed above A-O, regardless of whether a doctor or other health care professional has been consulted? If so, describe in detail below.  
       - 是 **[page_5: block_62]**
       - 否 **[page_5: block_63]**

### 详细说明表
对于回答“是”的项目，请在下面详细说明（可附页）。必要时，请提供医疗报告 **[page_6: block_0]**。
```markdown
| 问题号Q. No. | 姓名Name of the insured | 诊断、症状或病情Diagnosis, symptoms or medical conditions | 初次发生时间Time of first occurrence | 治疗详情，包括治疗日期、用药等What treatment did you receive and when? (Please include dates and any medication prescribed) | 现在情况（如：痊愈，观察，仍在治疗，还在反复发作中等。如果已经痊愈，请告知痊愈时间。）Current Status (e.g. complete recovery, still under review, ongoing, recurrent or likely to recur? If it is complete recovery, please inform the time.) |
|---|---|---|---|---|---|
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
|  |  |  |  |  |  |
```

## 3. 例外与限制条件
- 如果对某个问题的回答为“是”，则需要提供详细的解释和医疗报告 **[page_6: block_0]**。

## 4. 核心实体解释
- **预授权**：在进行某些特定医疗服务前，需要事先获得保险公司的批准。例如，住院或手术前可能需要预授权 **[page_4: block_1]**。
- **免赔额**：在保险理赔时，保险公司不会赔付的部分金额。例如，如果免赔额为1000元，则只有超出1000元的部分才会得到赔付 **[page_4: block_1]**。

## 5. 常见问题预测 (FAQ)
1. 如果我在过去五年内体重增加了12公斤，我需要提供哪些信息？
2. 如果我有慢性咳嗽，但没有去医院看过，我应该如何填写问卷？
3. 如果我有怀孕并发症，我需要提供哪些具体的医疗记录？