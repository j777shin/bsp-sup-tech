"""Useful task preparation with exact context, separate from supervisory decisions.

Deterministic retrieval/readiness/coverage is not a BSP model or semantic reply
acceptance. Saved proposals and their reviews never authorize action or RAM.
"""
import re
from .core import require,uid,digest,utc_now,DomainError
from . import evidence

OPERATIONS=[
 {'id':'training','title':'Prepare a supervisory training session','content':'Choose synthetic demonstration identities and a separate local database. Inspect exact sources, save the working draft, submit an exact version, and use a separate reviewer. RAM application is a separate authorized step. Never present training output as an official decision.','source':'CONTRIBUTING.md; docs/demo/runbook.md','category':'Learning and training'},
 {'id':'access','title':'Prepare an access or service support request','content':'Record the application endpoint, deployment/API, intended identity and sanitized request ID. State the exact missing operation. Do not put credentials in a support request. Ask the existing resource owner to verify approved access; do not create broad roles or disable TLS.','source':'docs/delivery-2026-12-15/handoffs/ANALYTICS_01.md','category':'Internal operations'},
 {'id':'handoff','title':'Prepare a review handoff','content':'Save the exact candidate commit, source/context identifiers, checks actually run and open dependencies. Keep product/domain acceptance separate from engineering checks. Use synthetic data and preserve saved work in its own database.','source':'AGENTS.md; CONTRIBUTING.md','category':'Internal operations'}]
TOOLS={'virtual-assistant','brains','safr','crews'}

def action_periods(store,action):
    bound=store.get('AssessmentVersion',action.get('preparation',{}).get('approvedAssessmentVersionId'))
    if bound:return {bound['period']}
    if action.get('period'):return {action['period']}
    # Existing manual actions are continuing obligations with no intrinsic
    # quarter. Require an explicit matching saved assessment context; do not
    # invent a period from list order, the clock or the current URL.
    return {a['period'] for a in store.list('Assessment',action['institutionId']) if a['concernId']==action['concernId']}

def _sources(store,iid,period,ids):
    require(isinstance(ids,list) and len(ids)<=12 and all(isinstance(x,str) for x in ids) and len(set(ids))==len(ids),422,'EVIDENCE_REQUIRED','Choose up to twelve exact evidence versions.')
    result=[]
    for vid in ids:
        v=store.get('EvidenceVersion',vid)
        require(v and v['institutionId']==iid and v.get('period')==period,403,'FORBIDDEN','A selected source is outside this institution and period.')
        evidence.assert_current_inputs(store,v)
        d=store.get('EvidenceDocument',v['documentId'])
        require(d and d['currentVersionId']==v['id'],409,'SOURCE_CORRECTED','Select the current source version before preparing new work.')
        result.append({'versionId':v['id'],'documentId':d['id'],'contentHash':v['contentHash'],'title':v['title'],'qualityStatus':v['qualityStatus']})
    return result

def read(store,actor,iid,period,document,question=''):
    require(isinstance(question,str) and len(question)<=400,422,'INVALID_QUESTION','Keep the source-search question within400 characters.')
    sources=[v for v in store.list('EvidenceVersion',iid) if v.get('period')==period]
    heads={d['currentVersionId'] for d in store.list('EvidenceDocument',iid)}
    current=[];stale=[]
    for source in sources:
        if source['id'] not in heads:continue
        try:evidence.assert_current_inputs(store,source);current.append(source)
        except DomainError:stale.append(source)
    terms=set(re.findall(r'[a-z0-9]{3,}',question.lower()))
    matches=[]
    for v in current:
        for n,line in enumerate(v['content'].splitlines(),1):
            hits=len(terms & set(re.findall(r'[a-z0-9]{3,}',line.lower())))
            if hits:matches.append({'versionId':v['id'],'title':v['title'],'qualityStatus':v['qualityStatus'],'startLine':n,'endLine':n,'quote':line,'matches':hits})
    matches.sort(key=lambda m:(-m['matches'],m['versionId'],m['startLine']))
    notes=[n for n in store.list('SupervisoryTaskNote',iid) if n['period']==period]
    for note in notes:
        try:_sources(store,iid,period,[s['versionId'] for s in note['sources']]);note['sourceStatus']='current'
        except DomainError:note['sourceStatus']='stale'
    reviews=[r for r in store.list('ReplyReview',iid) if r['period']==period]
    for review in reviews:
        try:_current_review(store,iid,review);review['contextStatus']='current'
        except DomainError:review['contextStatus']='stale'
    bank=next(b for b in document['tables']['Institution'] if b['institution_id']==iid)
    group=[b for b in document['tables']['Institution'] if b['institution_id'] in actor['institutions'] and b.get('group_id')==bank.get('group_id')] if bank.get('group_id') else []
    assessments=[a for a in store.list('Assessment',iid) if a.get('period')==period]
    concerns=[c for c in store.list('Concern',iid) if c.get('status') not in {'closed','dismissed'}]
    actions=[a for a in store.list('Action',iid) if a.get('status')!='closed']
    return {'notes':notes,'matches':matches[:16],
            'sourceCount':len(current),'staleSourceCount':len(stale),
            'facts':{'period':period,'openConcerns':len(concerns),'openActions':len(actions),'currentAssessments':len(assessments),
                     'approvedAssessments':sum(bool(a.get('approvedVersionId')) for a in assessments),
                     'unverifiedSources':sum(v.get('qualityStatus')!='verified' for v in current),
                     'permittedGroupMembers':[{'id':b['institution_id'],'name':b['name'],'type':b['institution_type']} for b in group]},
            'operations':OPERATIONS,
            'replyActionIds':[a['id'] for a in store.list('Action',iid) if period in action_periods(store,a)],
            'replyReviews':reviews,
            'replyDrafts':[r for r in store.list('ReplyResponseDraft',iid) if r['period']==period],
            'replyDecisions':[r for r in store.list('ReplyResponseDecision',iid) if r['period']==period]}

def _reply(store,iid,period,action_id,response_id):
    require(isinstance(action_id,str) and isinstance(response_id,str),422,'INVALID_CONTEXT','Use exact directive and reply identifiers.')
    action=store.get('Action',action_id);response=store.get('Response',response_id)
    require(action and response and action['institutionId']==iid and response['institutionId']==iid,403,'FORBIDDEN','Choose a permitted directive and reply.')
    require(period in action_periods(store,action) and response['actionId']==action['id'] and response['id'] in action.get('responseIds',[]),422,'CONTEXT_MISMATCH','Choose a reply linked to this action and an explicit matching assessment period.')
    return action,response

def _current_review(store,iid,review):
    action,response=_reply(store,iid,review['period'],review['actionId'],review['responseId'])
    require(action['termsHash']==review['actionTermsHash'] and digest(response)==review['responseHash'],409,'CONTEXT_CHANGED','Directive or exact reply changed. Prepare a fresh comparison.')
    finding=store.get('FindingVersion',action['findingVersionId'])
    require(finding and action['findingVersionId']==review['findingVersionId'] and finding['contentHash']==review['findingHash'],409,'CONTEXT_CHANGED','The exact finding basis is unavailable. Inspect the saved action.')
    # Later replies can supersede a previously missing item. Retain old work,
    # but require a new preparation before reviewing it as a current response.
    require(action.get('responseIds',[])==review['responseIds'],409,'REPLY_CHANGED','A later reply arrived. Reconcile it before proposing or reviewing a response.')
    _sources(store,iid,review['period'],[s['versionId'] for s in review['sources']])

def handle(store,actor,command,rid,iid,payload):
    if command not in {'task.saveNote','replyReview.prepare','replyReview.save','replyReview.review'}:return None
    reviewer=command=='replyReview.review'
    require(actor['role']==('reviewer' if reviewer else 'officer'),403,'FORBIDDEN','Use the authorized officer or independent reviewer role for this operation.')
    from .service import PERIODS,fixture
    period=payload.get('period');require(isinstance(period,str) and period in PERIODS,422,'INVALID_PERIOD','Choose a supported period.')
    if command=='task.saveNote':
        require(set(payload)=={'period','tool','text','evidenceVersionIds'},400,'UNSUPPORTED_FIELD','Save only task material and its exact sources.')
        tool=payload['tool'];require(isinstance(tool,str) and tool in TOOLS,422,'INVALID_TASK','Choose a supported preparation task.')
        require(isinstance(payload['text'],str) and 0<len(payload['text'].strip())<=12000,422,'INVALID_TEXT','Give bounded working material.')
        refs=_sources(store,iid,period,payload['evidenceVersionIds'])
        require(tool!='virtual-assistant' or refs,422,'EVIDENCE_REQUIRED','Choose supporting sources for an advisory note.')
        data={'period':period,'tool':tool,'text':payload['text'].strip(),'sources':refs,'savedBy':actor['id'],'savedAt':utc_now(),'status':'working_material','inferenceMode':'human_authored','dataMode':'synthetic'}
        result=store.create('SupervisoryTaskNote',rid,iid,{**data,'contentHash':digest(data)},immutable=True)
    elif command=='replyReview.prepare':
        require(set(payload)=={'period','actionId','responseId'},400,'UNSUPPORTED_FIELD','Choose an exact directive and reply.')
        action,response=_reply(store,iid,period,payload['actionId'],payload['responseId'])
        finding=store.get('FindingVersion',action['findingVersionId'])
        require(finding and finding['institutionId']==iid,422,'FINDING_UNAVAILABLE','The saved directive needs its exact finding version.')
        versions=sorted({v for item in response['items'] for v in item.get('evidenceVersionIds',[])})
        require(versions,422,'EVIDENCE_REQUIRED','The received reply needs exact supporting evidence.')
        refs=_sources(store,iid,period,versions)
        received={r['itemId']:r for r in response['items']};rows=[]
        from .workflow import received_accepted
        coverage=received_accepted(store,action)
        for required in action['requiredItems']:
            item=received.get(required['id'])
            rows.append({'itemId':required['id'],'directive':required['label'],'reply':item['content'] if item else None,
                         'evidenceVersionIds':item.get('evidenceVersionIds',[]) if item else [],
                         'state':'received_requires_evaluation' if item else 'not_in_selected_reply',
                         'humanAccepted':required['id'] in coverage['acceptedItemIds']})
        missing=[r['directive'] for r in rows if not r['reply']]
        wording=('Proposed response for human review. Reconcile the institution reply against the exact directive and cited evidence. '
                 +('The selected reply does not include: '+ '; '.join(missing)+'. ' if missing else 'All requested items have a recorded reply; adequacy is not established. ')
                 +'Receipt and supporting-document presence do not establish compliance or verified remediation. Confirm adequacy and independent verification through the existing authorized controls.')
        data={'period':period,'actionId':action['id'],'actionTermsHash':action['termsHash'],'findingVersionId':finding['id'],'findingHash':finding['contentHash'],'responseId':response['id'],'responseHash':digest(response),
              'responseIds':action.get('responseIds',[]),'rows':rows,'sources':refs,'proposedText':wording,'preparedBy':actor['id'],'preparedAt':utc_now(),
              'inferenceMode':'deterministic_coverage','semanticAdequacyVerified':False,'dataMode':'synthetic'}
        result=store.create('ReplyReview',rid,iid,{**data,'contentHash':digest(data)},immutable=True)
    else:
        require(isinstance(payload.get('reviewId'),str),422,'INVALID_CONTEXT','Choose an exact comparison identifier.')
        review=store.get('ReplyReview',payload.get('reviewId'))
        require(review and review['institutionId']==iid and review['period']==period,422,'CONTEXT_MISMATCH','Choose a comparison in this institution and period.')
        _current_review(store,iid,review)
        if command=='replyReview.save':
            require(set(payload)=={'period','reviewId','text'},400,'UNSUPPORTED_FIELD','Save only proposed wording and its comparison context.')
            require(isinstance(payload['text'],str) and 0<len(payload['text'].strip())<=12000,422,'INVALID_TEXT','Give bounded proposed response wording.')
            data={'period':period,'reviewId':review['id'],'reviewHash':review['contentHash'],'actionId':review['actionId'],'responseId':review['responseId'],
                  'text':payload['text'].strip(),'sources':review['sources'],'preparedBy':actor['id'],'preparedAt':utc_now(),'status':'awaiting_wording_review'}
            result=store.create('ReplyResponseDraft',rid,iid,{**data,'contentHash':digest(data)},immutable=True)
        else:
            require(set(payload)=={'period','reviewId','draftId','contentHash','decision','reason'},400,'UNSUPPORTED_FIELD','Review the exact proposed response.')
            require(isinstance(payload['draftId'],str),422,'INVALID_CONTEXT','Choose an exact proposed-response identifier.')
            draft=store.get('ReplyResponseDraft',payload['draftId'])
            require(draft and draft['institutionId']==iid and draft['reviewId']==review['id'] and draft['contentHash']==payload['contentHash'],409,'EXACT_VERSION_MISMATCH','Inspect the exact proposed response before deciding.')
            require(draft['preparedBy']!=actor['id'],403,'FORBIDDEN','A different authorized reviewer inspects the proposed response.')
            require(isinstance(payload['decision'],str) and payload['decision'] in {'wording_reviewed','returned'} and isinstance(payload['reason'],str) and 0<len(payload['reason'].strip())<=4000,422,'REASON_REQUIRED','Give a wording-review decision and rationale.')
            require(not any(d['draftId']==draft['id'] for d in store.list('ReplyResponseDecision',iid)),409,'ALREADY_REVIEWED','This exact wording already has a review decision.')
            result=store.create('ReplyResponseDecision',rid,iid,{'period':period,'reviewId':review['id'],'draftId':draft['id'],'contentHash':draft['contentHash'],
                'decision':payload['decision'],'reason':payload['reason'].strip(),'sources':review['sources'],'reviewedBy':actor['id'],'reviewedAt':utc_now()},immutable=True)
    store.audit(actor,command,'SupervisoryPreparation',result['id'],iid,details={'period':period,'recordHash':result.get('contentHash'),'noAuthorityTransition':True})
    store.outbox('supervisory.preparation_saved',result['id'],iid,{'command':command})
    return result
