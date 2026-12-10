"""Dated source inventory. Prototype fit is our design, never a BSP connection claim."""
SOURCE = {'title': 'FSS Creative Studio: Project Portfolio', 'asOf': '2026-11-30',
          'url': 'https://drive.google.com/file/d/1buJEaHjgg8lIkM5PkPOIQBPFnOSPFlxE/view',
          'sha256': '4dbc54a3fa6650ea18d9a06c186243cd1cbdaab935adc7103f3c1c81b71cbc94',
          'verification': 'All three pages of the supplied local PDF were read; no service/API inspected.'}


def inventory():
    rows = [
        ('virtual-assistant', 'FSS Virtual Assistant', 1, 'Deployed · pre-production', 'Supervisory policy/regulation knowledge and speech writing', 'BSP supervisory knowledge; source authority/date must be checked', 'GPT 5', 'Policy help using permitted evidence', 'evidence'),
        ('flora', 'FLORA', 1, 'Deployed · sandbox', 'FOSD Learning and Operations Resource Assistant', 'Internal operations and administrative knowledge; not bank-risk authority', 'Copilot Studio', 'Internal operations adapter specification', None),
        ('erra', 'ERRA', 1, 'In development · sandbox', 'Evaluation of Reply to Report of Examination Agent; directives/enforcement assistance', 'Reply/directive workflow; exact integration contract unknown', 'Copilot Studio', 'Deterministic request coverage and human response review', 'w6'),
        ('fss-draft', 'FSS-DRAFT', 1, 'To be deployed · sandbox', 'Dynamic Report and Assessment Formulation Tool; ROE writeups', 'Evidence-linked supervisory drafting', 'GPT 5 / Azure coding environment', 'Existing editable assessment assistance; analogous prototype behavior', 'w2'),
        ('brains', 'BRAINS', 1, 'Planning / data gathering', 'Bank Risk AI for Intelligent Supervision', 'Data gathering, workflow, risk identification and examination scoping', 'Not identified', 'Case preparation and scoping through existing work queues', 'home'),
        ('idea', 'IDeA', 1, 'Deployed', 'Intelligent Detection of Atypicality; historical reportorial anomaly detection', 'Currently DSIBs only', 'Fabric / Power BI', 'Synthetic DSIB adjacent-quarter illustrative screen', 'capabilities'),
        ('pulse', 'BSFI-PULSE', '1–2', 'Deployed', 'News/social-media listening and sentiment analysis', 'Market scanning; source does not state a DSIB-only restriction', 'NLP / ML / Fabric / Power BI', 'Synthetic market excerpt and illustrative term-count screen', 'capabilities'),
        ('alert', 'ALERT 1.0', 2, 'To be deployed · sandbox', 'Analytics for Likely Events of Risk and Trouble', 'Rural and thrift banks; four quarters ahead', 'Azure / Fabric predictive modeling', 'Separate rural/thrift four-quarter illustrative trend', 'capabilities'),
        ('safr', 'SAFr Prediction Tool', 2, 'Planning / data gathering', 'Predict SAFr rating from unstructured data', 'Advisory prediction; never an official RAM rating', 'MS Fabric* (source asterisk retained)', 'Future advisory adapter; no prediction fabricated', None),
        ('crews', 'CREWS Project', 2, 'Planning / data gathering', 'Conglomerate Risk Early-Warning System', 'Banks within conglomerates; entity relationships and risk', 'Network / predictive modeling / Fabric*', 'Inspect known group relationships; future risk adapter', 'w1'),
    ]
    capabilities = [{'id': i, 'name': n, 'sourcePage': p, 'bspStatus': s, 'function': f, 'institutionScope': scope,
                     'reportedTechnology': tech, 'prototypeFit': fit, 'route': route, 'owner': 'Individual operating owner not supplied',
                     'bspModelVersion': None, 'externalConnection': 'unavailable',
                     'inference': 'illustrative_algorithm' if i in {'idea', 'pulse', 'alert'} else 'deterministic_calculation' if i == 'erra' else 'unavailable',
                     'prototypeBehavior': 'Runnable synthetic example' if i in {'idea', 'pulse', 'alert'} else 'Existing analogous workflow' if route else 'Proposed integration contract',
                     'dependency': 'Approved BSP service/API, permissions, model/version and network contract unavailable',
                     'designDecision': 'OVERNIGHT_01: workflow placement is prototype design, separate from dated BSP portfolio status'}
                    for i, n, p, s, f, scope, tech, fit, route in rows]
    # These are prototype input/output designs; actual BSP service schemas are unknown.
    boundaries = {
        'virtual-assistant': ('Permitted dated policy versions and a supervisory question', 'Source-linked advisory answer; no policy authority inferred', 'app/js/workspace/evidence.js', 'Existing evidence viewer; no BSP retrieval or live-answer validation'),
        'flora': ('Proposed internal operations question and permitted FOSD knowledge', 'Proposed administrative answer; no bank-risk judgment', None, 'Adapter design only; BSP contract and runtime unvalidated'),
        'erra': ('Saved action request items, received evidence and human item assessments', 'Deterministic missing/received-unaccepted items and unverified commitments', 'app/backend/communications.py', 'tests/test_capabilities.py: communication snapshot and partial-response coverage'),
        'fss-draft': ('Exact permitted evidence versions, chosen assessment section and officer instructions', 'Editable proposal with exact citations, subject to human adoption/review', 'app/backend/ram_assistant.py', 'tests/test_ram_assistant.py and tests/ui/overnight.spec.js; fixture checks do not validate live inference'),
        'brains': ('Proposed case, evidence and supervisory work context', 'Existing work queue; future scoping proposal requires human choice', 'app/js/workspace/work.js', 'Analogous existing queue only; BSP scoping contract unvalidated'),
        'idea': ('Explicit synthetic DSIB, reporting quarter and two adjacent-quarter NPL percentages', 'Illustrative percentage-point change and immutable derived evidence', 'app/backend/capabilities.py', 'tests/test_capabilities.py: eligibility, Decimal result, corrected-input impacts'),
        'pulse': ('Fictional dated market headline/excerpt in the permitted institution', 'Declared caution/positive term counts and source-linked evidence; not sentiment inference', 'app/backend/capabilities.py', 'tests/test_capabilities.py: declared term counts; no BSP sentiment model validation'),
        'alert': ('Rural/thrift case, reporting quarter and two adjacent-quarter NPL percentages', 'Four-quarter illustrative linear trend; out-of-bounds values unavailable', 'app/backend/capabilities.py', 'tests/test_capabilities.py: scope and four-quarter horizon; no forecast-quality claim'),
        'safr': ('Proposed permitted unstructured supervisory evidence; BSP input schema unknown', 'Future advisory rating proposal; BSP output schema unknown; no prediction implemented', None, 'Adapter design only; no model or accuracy validation'),
        'crews': ('Known synthetic institution/group relationships; BSP risk input schema unknown', 'Existing relationship context; inferred-risk adapter/output schema unknown', 'app/js/workspace/bank-overview.js', 'Analogous relationship view only; no risk-model validation'),
    }
    for item in capabilities:
        proposed_input, proposed_output, code, validation = boundaries[item['id']]
        item.update({'inputUnderstanding': proposed_input, 'outputUnderstanding': proposed_output,
                     'contractStatus': 'Prototype design; actual BSP service input/output contract unknown',
                     'implementationPath': code, 'validationEvidence': validation})
    operational = {
        'virtual-assistant': ('Search permitted evidence and save an advisory note','Exact current institution/period documents and a question','Lexical exact-line retrieval and human-authored saved material','insights','app/backend/supervisory_tasks.py','Prototype retrieval; live policy-answer generation unavailable','Approved dated policy corpus and FSS Virtual Assistant retrieval/service contract'),
        'flora': ('Find an internal training or support procedure','Local repository training/support/handoff procedures; internal staff context','Searchable procedures with source and links; no bank-risk judgment','operations','app/backend/supervisory_tasks.py','Local internal-operations procedure finder; not BSP FLORA','Approved FOSD knowledge corpus, staff ACLs and Copilot Studio service contract'),
        'erra': ('Evaluate a directive reply and prepare response wording','Exact action/finding, recorded reply, current evidence versions','Frozen item/source comparison, editable response and separate exact wording review','reply-review','app/backend/supervisory_tasks.py','Deterministic coverage/preparation; semantic adequacy remains human','BSP ERRA input/output/model contract and authorized generation access for semantic assistance'),
        'fss-draft': ('Prepare an evidence-grounded assessment section','Matching saved assessment/section and explicitly selected exact evidence','Editable cited proposal, exact human submission/review, separate RAM application','insights','app/backend/ram_assistant.py','Application provider adapter; actual saved run establishes inference; BSP FSS-DRAFT not connected','Approved Azure inference-operation access; actual BSP FSS-DRAFT service/model contract'),
        'brains': ('Prepare examination scope and case work','Current-period evidence/assessment availability and open obligations','Deterministic case-readiness summary and saved human scoping note','insights','app/backend/supervisory_tasks.py','Local case preparation; no generated/official examination scope','BSP scoping criteria, authoritative inputs and BRAINS service/validation'),
        'idea': ('Investigate historical atypicality','Explicit synthetic DSIB only; contiguous comparable historical NPL values','Historical median/MAD score, exact capture, explanation/manual note and assessment continuation','insights','app/backend/analytics.py','Executed statistical prototype; not trained BSP IDeA','Actual BSP anomaly-model/version/output contract; Azure access for optional generated explanation'),
        'pulse': ('Inspect market-source evidence','Permitted institution; dated fictional headline/excerpt; legacy example Q2/Q3 2026','Declared word counts and exact derived evidence for assessment','insights','app/backend/capabilities.py','Executed term-count prototype; not learned sentiment or a live feed','Approved news/social feed, rights, trained model and BSP service contract'),
        'alert': ('Investigate early-warning drivers and follow-up','Rural/thrift only; at least8 contiguous comparable NPL quarters','Executed OLS four-quarter baseline with holdout/persistence comparison, capture and follow-up','insights','app/backend/analytics.py','Exploratory statistical baseline; no BSP predictive-performance claim','Actual forecasting model/features/service contract and validation; Azure access for optional explanation'),
        'safr': ('Check inputs before advisory rating prediction','Permitted unstructured documents, their quality and approved assessment availability','Saved input-readiness note; no rating predicted','insights','app/backend/supervisory_tasks.py','Readiness preparation only; prediction blocked','Labelled training/validation data, rating definitions, approved model and service contract'),
        'crews': ('Inspect known conglomerate relationships','Authorized group membership and supervisory evidence','Permitted relationship view and saved investigation checklist; no inferred contagion rating','insights','app/backend/supervisory_tasks.py','Known relationships only; risk prediction blocked','Authoritative ownership/exposures/effective dates and CREWS model/service contract'),
    }
    for item in capabilities:
        task,inputs,outputs,route,code,status,dependency=operational[item['id']]
        item.update(supervisoryTask=task,inputUnderstanding=inputs,outputUnderstanding=outputs,route=route,implementationPath=code,
                    implementationStatus=status,prototypeBehavior=status,dependency=dependency,
                    resultUse='Saved working material or exact evidence; human review and authority controls remain separate',
                    prototypeFit=task,designDecision='INSTITUTIONS_01: contextual prototype tasks, separate from dated BSP status and official services')
    validation={
        'virtual-assistant':'tests/test_institution_workspace.py: exact scoped lexical passages, source freshness and durable notes; no policy-answer inference validation',
        'flora':'tests/ui/institutions.spec.js: internal operations procedure search; local repository guidance only, not BSP FLORA acceptance',
        'erra':'tests/test_institution_workspace.py and tests/ui/institutions.spec.js: exact reply/source comparison, immutable edited wording, independent review and no authority transition; no semantic-adequacy inference validation',
        'fss-draft':'tests/test_ram_assistant.py and tests/ui/institutions.spec.js: exact-source draft/adoption/human review; fixture tests do not prove live generation',
        'brains':'tests/test_institution_workspace.py: scoped current-period readiness and saved human scoping notes; no automatic examination-scope validation',
        'idea':'tests/test_analytics.py and tests/ui/institutions.spec.js: executed contiguous historical MAD baseline, source capture and review journey; no trained BSP model validation',
        'pulse':'tests/test_capabilities.py: exact source and declared term counts; legacy illustrative example, not sentiment-model validation',
        'alert':'tests/test_analytics.py and tests/ui/institutions.spec.js: executed OLS four-quarter baseline, holdout/persistence comparison and follow-up; no BSP forecast-accuracy validation',
        'safr':'tests/test_institution_workspace.py: scoped document/assessment readiness and human working notes; no rating model, training or inference validation',
        'crews':'app/backend/supervisory_tasks.py: authorized known group members and human checklist; no inferred contagion or aggregate-rating validation'}
    for item in capabilities:item['validationEvidence']=validation[item['id']]
    systems = [
        ('SAFr–QiT', 2, 'Deployed', 'Timely financial-condition analytics; Fabric/Power BI'),
        ('TANAW', 2, 'Deployed · sandbox', 'NBFI financial-condition analytics; Fabric/Power BI'),
        ('SENTRIX', 2, 'Deployed · sandbox', 'NBFI location standardization/classification using official Philippine geographic codes'),
        ('SReP', 3, 'Deployed', 'Interim DSP collaboration; M365, SharePoint, OneNote'),
        ('AIM', 3, 'Deployed · sandbox', 'Supervisory process/request monitoring; PowerApps'),
        ('Project CODEX', 3, 'In development · subscription approved', 'MORB/NBFI manual regulatory-content boundary; source description specifies MORB updating; distinct from OpenAI Codex'),
        ('ORAS', 3, 'In discussion with TDIO', 'Future licensing application/confirmation portal'),
    ]
    modes={'virtual-assistant':'deterministic_retrieval','flora':'deterministic_procedure_search','erra':'deterministic_coverage',
           'fss-draft':'provider_or_explicit_demo; actual saved execution is evidence',
           'brains':'deterministic_readiness + human_material','safr':'deterministic_readiness; no rating predicted',
           'crews':'known_relationships + human_material; no risk prediction','idea':'illustrative_MAD_baseline',
           'alert':'illustrative_OLS_baseline','pulse':'illustrative_term_count'}
    for item in capabilities:
        item['inference']=modes[item['id']]
        item['implementationClass']='Illustrative statistical/term-count example' if item['id'] in {'idea','alert','pulse'} else 'Working prototype preparation; no BSP service connection'
    supporting=[{'name': n, 'sourcePage': p, 'bspStatus': s, 'role': r, 'externalConnection': 'unavailable', 'category': 'Supporting system, not AI agent'} for n, p, s, r in systems]
    for system in supporting:
        if system['name'] in {'TANAW','SENTRIX'}:
            system.update(prototypeBehavior='Working local NBFI financial/source review' if system['name']=='TANAW' else 'Working local raw-to-candidate location normalization; official PSGC unverified',
                          prototypeRoute='institution',prototypeInstitution='NBFI-0001',
                          dependency='Official NBFI roster/return definitions and TANAW dataset/API' if system['name']=='TANAW' else 'Approved official PSGC lookup/version, authoritative branch addresses and SENTRIX service')
    return {'source': SOURCE, 'capabilities': capabilities,'supportingSystems':supporting}
