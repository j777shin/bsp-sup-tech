"""Saved synthetic correspondence snapshots; no transmission or authority action."""
import base64
import copy
from html import escape
from pathlib import Path
from .core import require, uid, digest, utc_now
from .workflow import received_accepted, _terms_hash


def coverage(store, action):
    current = received_accepted(store, action)
    return {'missingItems': [i for i in action['requiredItems'] if i['id'] not in current['receivedItemIds']],
            'awaitingAdequacy': [i for i in action['requiredItems'] if i['id'] in current['receivedItemIds'] and i['id'] not in current['acceptedItemIds']],
            'unverifiedCommitments': [c for c in action['commitments'] if c.get('required', True) and c.get('status') != 'verified_complete'],
            'received': current['received'], 'accepted': current['accepted'], 'required': current['required'],
            'mode': 'deterministic_calculation', 'fit': 'ERRA-inspired proposed prototype fit; request coverage is not semantic adequacy.'}


def handle(store, actor, command, resource_id, iid, payload):
    if command != 'communication.prepare': return None
    require(actor['role'] == 'officer', 403, 'FORBIDDEN', 'An officer prepares a communication draft.')
    require(set(payload) == {'termsHash', 'assessmentVersionId'}, 400, 'UNSUPPORTED_FIELD', 'Name exact saved action terms and approved assessment context.')
    action = store.get('Action', resource_id)
    require(action and action['institutionId'] == iid, 404, 'NOT_FOUND', 'Select a saved action in this institution.')
    require(payload['termsHash'] == action['termsHash'] == _terms_hash(action), 409, 'EXACT_VERSION_MISMATCH', 'Inspect the current exact action terms before preparing a communication.')
    version = store.get('AssessmentVersion', payload['assessmentVersionId'])
    require(version and version['institutionId'] == iid and version['concernId'] == action['concernId'], 422, 'CONTEXT_MISMATCH', 'The approved assessment context must match this action and institution.')
    assessment = store.get('Assessment', version['assessmentId'])
    bound = action.get('preparation', {}).get('approvedAssessmentVersionId')
    require(version['id'] == (bound or assessment.get('approvedVersionId')), 409, 'EXACT_VERSION_MISMATCH', 'Use the action preparation basis, or explicitly select the current approved assessment as communication context.')
    finding = store.get('FindingVersion', action['findingVersionId'])
    require(finding and finding['institutionId'] == iid and finding['contentHash'] == action['findingContentHash'], 409, 'EXACT_VERSION_MISMATCH', 'The exact approved finding basis is unavailable.')
    from .service import fixture
    bank = next(b for b in fixture()['tables']['Institution'] if b['institution_id'] == iid)
    logo = Path(__file__).resolve().parents[1] / 'assets/brand/bsp-letterhead.jpeg'
    warnings = []
    from .evidence import assert_current_inputs
    from .core import DomainError
    for source_ref in version.get('evidenceManifest', []):
        source = store.get('EvidenceVersion', source_ref['versionId'])
        document = store.get('EvidenceDocument', source_ref.get('documentId'))
        try:
            assert_current_inputs(store, source)
            require(document and document['currentVersionId'] == source_ref['versionId'], 409, 'SOURCE_CORRECTED', 'Original source corrected.')
        except DomainError:
            warnings.append('Historical assessment source requires correction review: ' + source_ref['versionId'])
    snapshot = {'institutionName': bank['name'], 'period': version['period'], 'action': copy.deepcopy(action),
                'assessmentVersion': copy.deepcopy(version), 'findingVersion': copy.deepcopy(finding),
                'assessmentRelationship': 'Exact original action-preparation basis' if bound else 'Explicit communication context; the manual action originally binds its finding only',
                'coverage': coverage(store, action), 'preparedBy': actor['id'], 'preparedAt': utc_now(),
                'responses': [r for r in store.list('Response', iid) if r.get('actionId') == action['id']],
                'responseAssessments': [r for r in store.list('ResponseAssessment', iid) if r.get('actionId') == action['id']],
                'status': 'synthetic_draft', 'dataMode': 'synthetic', 'inferenceMode': 'deterministic_calculation',
                'externalConnection': 'unavailable', 'deliveryMode': 'not_sent', 'sourceWarnings': warnings,
                'issuerLogo': 'data:image/jpeg;base64,' + base64.b64encode(logo.read_bytes()).decode(),
                'issuer': 'Bangko Sentral ng Pilipinas · synthetic prototype only',
                'concern': copy.deepcopy(store.get('Concern', action['concernId']))}
    result = store.create('CommunicationArtifact', uid('COMM'), iid, {**snapshot, 'contentHash': digest(snapshot), 'actionId': action['id'], 'assessmentId': assessment['id']}, immutable=True)
    store.audit(actor, command, 'CommunicationArtifact', result['id'], iid, details={'actionId': action['id'], 'actionRevision': action['revision'], 'termsHash': action['termsHash'], 'assessmentVersionId': version['id'], 'contentHash': result['contentHash']})
    store.outbox('communication.prepared', result['id'], iid, {'artifactId': result['id']})
    return {'id': result['id'], 'revision': result['revision'], 'institutionId': iid, 'contentHash': result['contentHash'], 'status': result['status']}


def render(artifact):
    t = lambda value: escape(str(value if value is not None else 'Not recorded'))
    action, version, finding = (artifact[k] for k in ('action', 'assessmentVersion', 'findingVersion'))
    def table(headers, rows):
        return '<table><tr>'+''.join('<th>'+t(x)+'</th>' for x in headers)+'</tr>'+''.join('<tr>'+''.join('<td>'+t(v)+'</td>' for v in row)+'</tr>' for row in rows)+'</table>'
    html = '<!doctype html><html lang="en"><meta charset="utf-8"><title>Synthetic supervisory communication draft</title><style>body{font:16px/1.55 system-ui;max-width:1000px;margin:40px auto;padding:0 24px;color:#122b45}header{display:flex;align-items:center;gap:20px}header img{width:120px;height:auto}h1,h2{color:#073149}.notice{background:#fff4d9;padding:16px;border-left:4px solid #b88723}table{width:100%;border-collapse:collapse;margin:16px 0}td,th{border:1px solid #cdd8e3;padding:10px;text-align:left;vertical-align:top;overflow-wrap:anywhere}p,li{white-space:pre-wrap;overflow-wrap:anywhere}@media print{body{margin:0;font-size:11px}tr{break-inside:avoid}}</style>'
    html += '<header><img alt="Bangko Sentral ng Pilipinas" src="'+t(artifact['issuerLogo'])+'"><div><h1>Supervisory follow-up</h1><p>Communication draft · synthetic demonstration</p></div></header>'
    html += '<p class="notice">Fictional institution. Prepared from exact saved records. This file is not an official BSP issuance, does not grant approval and has not been sent. No signature is asserted.</p>'
    for warning in artifact.get('sourceWarnings', []): html += '<p class="notice">'+t(warning)+'. This snapshot preserves the selected historical basis.</p>'
    html += '<h2>To: '+t(artifact['institutionName'])+'</h2><p>Concern: '+t(artifact['concern']['title'])+'\nReporting period: '+t(artifact['period'])+'\nResponse due: '+t(action['deadline'])+'</p>'
    html += '<h2>Requested action</h2><p>'+t(action['terms'])+'</p>'
    html += table(['Requested information / evidence','Request item'], [[i['label'], i['id']] for i in action['requiredItems']])
    html += table(['Commitment','Original due','Effective due','Verification'], [[c['label'], c.get('originalDeadline', c['deadline']), c.get('effectiveDeadline', c['deadline']), c.get('status', 'unverified').replace('_',' ').capitalize()] for c in action['commitments']])
    c = artifact['coverage']
    html += '<h2>Response coverage and proposed follow-up</h2><p>'+t(c['fit'])+'\n'+t(c['received'])+'/'+t(c['required'])+' items received; '+t(c['accepted'])+' accepted by a human reviewer.</p>'
    for title, items in [('Request the missing information', c['missingItems']), ('Await human adequacy review', c['awaitingAdequacy']), ('Await independent verification', c['unverifiedCommitments'])]:
        html += '<h3>'+t(title)+'</h3><ul>'+(''.join('<li>'+t(i['label'])+'</li>' for i in items) or '<li>No item in this category.</li>')+'</ul>'
    html += '<p>Proposed next step: obtain missing evidence, review adequacy item by item, then independently verify commitments. Receipt, verification and closure remain separate decisions.</p>'
    html += table(['Saved response / human assessment','Exact record fingerprint'], [[r['id'], digest(r)] for r in artifact.get('responses', []) + artifact.get('responseAssessments', [])])
    html += '<h2>Exact saved basis</h2>'+table(['Record','Version / identity'], [['Artifact', artifact['id']], ['Artifact hash', artifact['contentHash']], ['Action revision', str(action['revision'])], ['Action terms hash', action['termsHash']], ['Action state at preparation', action['status']], ['Approved finding', finding['id']+' / '+finding['contentHash']], ['Assessment context', version['id']+' / '+version['contentHash']], ['Relationship to action', artifact['assessmentRelationship']], ['Prepared by / time', artifact['preparedBy']+' / '+artifact['preparedAt']]])
    html += '<h3>Approved finding wording</h3><p>'+t(finding['wording'])+'</p><h3>Assessment context</h3>'
    html += table(['Section','Saved rationale','State'], [[s.get('label', s['id']), s['rationale'], s['state'].replace('_',' ').capitalize()] for s in version['sections']])
    html += '<p>Issuer identity is BSP in this synthetic prototype. WBG support does not imply co-issuance. Saved snapshot remains unchanged after later action or assessment edits.</p></html>'
    return html
