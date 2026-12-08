import { esc, text, label, status, date, periodLabel, list, find, head, section, table, field, area, options, submit, reason, empty, selectedAssessment } from '../components.js';
import { citations } from '../evidence.js';

function documentDetail(d, document, route, href) {
  if (!document) return '';
  const versions = list(d, 'EvidenceVersion').filter(v => v.documentId === document.id).reverse();
  const current = find(d, 'EvidenceVersion', document.currentVersionId);
  const next = /^\d+$/.test(current?.version || '') ? String(Number(current.version) + 1) : '';
  return section(text(document.title), `<div class="inline-meta">${status(document.qualityStatus, 'quality')}<span>${text(document.sourceOwner)} · ${periodLabel(document.period)}</span><button type="button" class="btn" data-evidence="${esc(document.currentVersionId)}">Open current version</button></div><dl class="metadata"><dt>Received</dt><dd>${date(document.receivedDate)}</dd><dt>Source scope</dt><dd>This institution</dd><dt>Records custodian</dt><dd>${text(document.recordsCustodian)}</dd></dl><h3>Version history</h3>${table(['Version', 'Received', 'Quality', 'Document'], versions.map(version => [`Version ${text(version.version)}${version.id === document.currentVersionId ? ' · Current' : ''}`, date(version.receivedDate), status(version.qualityStatus, 'quality'), `<button type="button" class="link-button" data-evidence="${esc(version.id)}">Inspect version ${text(version.version)}</button>${d.actor.role==='officer'&&version.period===d.period.id?`<a class="assistant-evidence-link" href="${href('w2',{assessment:selectedAssessment(d,route)?.id||'',section:'',view:'',assistant:'1',assistantRun:'',assistantProposal:'',assistantEvidence:version.id})}">Use this version for a RAM proposal</a>`:''}`]))}${d.actor.role === 'officer' ? `<details class="edit-panel" id="correct-document"><summary>Create corrected version</summary><p class="small muted">Earlier assessments keep their original cited version. A correction flags affected work for review.</p><form data-form="evidence-correct" data-id="${esc(document.id)}" data-resource-id="${esc(document.id)}" class="form-grid">${field('version', 'New version', next)}${field('receivedDate', 'Received date', '', 'date')}${area('content', 'Corrected plain text', current?.content || '')}${reason()}${submit('Create corrected version')}</form></details>` : ''}`);
}

function correctionHistory(d,href) {
  const notices=list(d,'CorrectionNotice');
  if(!notices.length)return '';
  return `<details class="panel"><summary>Source corrections requiring review · ${notices.length}</summary><p class="field-help">Corrections create a successor source version. Earlier cited text and decisions remain preserved.</p>${table(['Document / version change','Affected work','Reason'],notices.map(notice=>[`${text(find(d,'EvidenceDocument',notice.documentId)?.title||'Evidence document')}<div class="correction-version-pair">${citations(d,[notice.previousVersionId,notice.successorVersionId])}</div>`,(notice.affectedWork||[]).map(ref=>{const work=find(d,ref.kind,ref.id),assessmentId=work?.assessmentId||ref.kind==='Assessment'&&ref.id;return assessmentId&&ref.kind!=='AssessmentVersion'?`<a href="${href('w2',{assessment:assessmentId,view:'',section:''})}">${text(label(ref.kind))}</a><small class="cell-note">${text(ref.id)}</small>`:`${text(label(ref.kind))}<small class="cell-note">${text(ref.id)}</small>`;}).join('<br>')||'No linked work was found',text(notice.reason)]))}</details>`;
}

function importer(d) {
  const definitions = list(d, 'IndicatorDefinition').filter(def => def.sourceStatus !== 'draft');
  return `<details class="edit-panel import-panel" id="import-panel"><summary>Import evidence or observations</summary><p>Enter a document or indicator observation, preview its validation, then commit. Documents support UTF-8 plain text (.txt), up to 100 KB.</p><form data-form="import-preview" class="form-grid" novalidate><label>Import type<select name="kind">${options([['evidence', 'Evidence document'], ['indicators', 'Indicator observation']], 'evidence')}</select></label><label>Entry method<select name="entryMode">${options([['structured', 'Structured entry'], ['advanced', 'Advanced JSON']], 'structured')}</select></label><div class="structured-import form-grid" data-import-type="evidence"><label>Plain text file (optional)<input type="file" accept=".txt,text/plain" data-import-file data-ui-only="true"><span class="small muted">The selected text appears below for inspection. No PDF extraction or OCR.</span></label>${field('title', 'Document title')}${field('sourceOwner', 'Source owner')}${field('evidencePeriod', 'Reporting period', d.period.id)}${field('receivedDate', 'Received date', '', 'date')}${field('version', 'Version', '1')}<label>Evidence quality<select name="qualityStatus">${options([['unverified', 'Unverified'], ['verified', 'Verified'], ['incomplete', 'Incomplete']], 'unverified')}</select></label>${area('content', 'Plain text document')}</div><div class="structured-import form-grid" data-import-type="indicators" hidden><label>Indicator<select name="indicatorCode"><option value="">Choose an indicator</option>${definitions.map(def => `<option value="${esc(def.code)}">${text(def.name)}</option>`).join('')}</select></label>${field('observationPeriod', 'Reporting period', d.period.id)}${field('value', 'Published value (decimal source units)', '', 'text', false)}<p class="small muted">For a percentage, enter a decimal fraction: 0.068 represents 6.8%. Leave missing values empty.</p>${field('source', 'Published source / source owner')}<label>Data quality<select name="observationQuality">${options([['unverified', 'Unverified'], ['published', 'Published source'], ['verified', 'Verified'], ['missing', 'Missing']], 'unverified')}</select></label>${field('qualityReason', 'Quality reason, when applicable', '', 'text', false)}<details><summary>Derived ratio inputs (optional)</summary><p class="small muted">A published value takes precedence. A missing or zero denominator remains unavailable.</p>${field('numerator', 'Numerator (decimal)', '', 'text', false)}${field('denominator', 'Denominator (decimal)', '', 'text', false)}</details></div><div class="form-grid advanced-import" data-import-advanced hidden>${area('items', 'JSON array of items', '', false)}<p class="small muted">Advanced batches: up to 50 documents or 100 observations, within 256 KB. The same field validation applies.</p></div><p class="field-error" data-import-error role="alert" hidden></p>${submit('Preview import')}</form><div id="import-preview" aria-live="polite"></div></details>`;
}

export function render(d, route, href) {
  const documents = list(d, 'EvidenceDocument');
  const sources = [...new Set(documents.map(doc => doc.sourceOwner))].sort();
  const selected = find(d, 'EvidenceDocument', route.query.document);
  const result = d.importResult;
  return head(d, 'Evidence', 'Documents and immutable versions supporting this institution’s work.', d.actor.role === 'officer' ? '<button type="button" class="btn primary" data-open-import>Import evidence</button>' : '') +
    section('Document library', `<div class="table-toolbar"><label>Find evidence<input type="search" data-library-search data-ui-only="true" value="${esc(route.query.evidenceSearch || '')}" placeholder="Document title or source"></label><label>Source owner<select data-library-source data-ui-only="true"><option value="">All source owners</option>${options(sources, route.query.evidenceSource || '')}</select></label><label>Quality<select data-library-quality data-ui-only="true"><option value="">All qualities</option>${options([['verified', 'Verified'], ['unverified', 'Unverified'], ['incomplete', 'Incomplete']], route.query.evidenceQuality || '')}</select></label><span class="small muted" data-library-count>${documents.length} documents</span></div>${documents.length ? `<div class="table-scroll" tabindex="0" role="region" aria-label="Evidence library, scrollable table"><table class="evidence-library"><thead><tr>${['Document', 'Source owner', 'Period', 'Received', 'Quality', 'Version', ''].map(title => `<th scope="col">${title}</th>`).join('')}</tr></thead><tbody>${documents.map(doc => { const version = find(d, 'EvidenceVersion', doc.currentVersionId); return `<tr data-document-search="${esc((doc.title + ' ' + doc.sourceOwner).toLocaleLowerCase())}" data-document-source="${esc(doc.sourceOwner)}" data-document-quality="${esc(doc.qualityStatus)}"><th scope="row"><a href="${href('w4', { document: doc.id })}">${text(doc.title)}</a></th><td>${text(doc.sourceOwner)}</td><td>${periodLabel(doc.period)}</td><td>${date(doc.receivedDate)}</td><td>${status(doc.qualityStatus, 'quality')}</td><td>${text(version?.version)}</td><td><button type="button" class="link-button" data-evidence="${esc(doc.currentVersionId)}">Open current version</button></td></tr>`; }).join('')}</tbody></table></div>` : empty('No documents have been imported for this institution.')}<p data-library-empty class="small muted" hidden>No documents match these filters.</p>`) +
    (route.query.document && !selected ? section('Document unavailable', empty('This document is unavailable in the selected institution.')) : documentDetail(d, selected, route, href)) +
    (d.actor.role === 'officer' ? importer(d) : '') + `<div id="import-result" aria-live="polite">${result ? `<p class="notice notice-success">${text(result)}</p>` : ''}</div>` +
    correctionHistory(d,href);
}

function parseItems(form, d) {
  const values = Object.fromEntries(new FormData(form));
  if (values.entryMode === 'advanced') {
    const items = JSON.parse(values.items);
    if (!Array.isArray(items)) throw new Error('Advanced input must be a JSON array.');
    return { kind: values.kind, items };
  }
  if (values.kind === 'evidence') return { kind: 'evidence', items: [{ title: values.title, sourceOwner: values.sourceOwner, period: values.evidencePeriod, receivedDate: values.receivedDate, version: values.version, content: values.content, qualityStatus: values.qualityStatus }] };
  const definition = list(d, 'IndicatorDefinition').find(def => def.code === values.indicatorCode && def.sourceStatus !== 'draft');
  const observation = { indicatorCode: values.indicatorCode, period: values.observationPeriod, value: values.value?.trim() || null, source: values.source, qualityStatus: values.observationQuality, unit: definition?.unit };
  if (values.qualityReason?.trim()) observation.qualityReason = values.qualityReason.trim();
  for (const name of ['numerator', 'denominator']) if (values[name]?.trim()) observation[name] = values[name].trim();
  return { kind: 'indicators', items: [observation] };
}

export function bind(root, api) {
  const d = api.state.data;
  const librarySearch = root.querySelector('[data-library-search]');
  const source = root.querySelector('[data-library-source]');
  const quality = root.querySelector('[data-library-quality]');
  const filter = () => {
    const query = librarySearch.value.trim().toLocaleLowerCase();
    let count = 0;
    root.querySelectorAll('[data-document-search]').forEach(row => { row.hidden = !row.dataset.documentSearch.includes(query) || Boolean(source.value && row.dataset.documentSource !== source.value) || Boolean(quality.value && row.dataset.documentQuality !== quality.value); count += Number(!row.hidden); });
    root.querySelector('[data-library-count]').textContent = `${count} of ${list(d, 'EvidenceDocument').length} documents`;
    root.querySelector('[data-library-empty]').hidden = count > 0 || !list(d, 'EvidenceDocument').length;
    Object.assign(api.state.route.query, { evidenceSearch: librarySearch.value, evidenceSource: source.value, evidenceQuality: quality.value });
    history.replaceState(null, '', api.href('evidence', { document:api.state.route.query.document||'',evidenceSearch: librarySearch.value, evidenceSource: source.value, evidenceQuality: quality.value }));
  };
  if (librarySearch) { librarySearch.oninput = filter; source.onchange = filter; quality.onchange = filter; filter(); }
  root.querySelector('[data-open-import]')?.addEventListener('click', () => { const panel = root.querySelector('#import-panel'); panel.open = true; panel.scrollIntoView({ block: 'start' }); panel.querySelector('select').focus(); });
  const correction = root.querySelector('form[data-form="evidence-correct"]');
  if (correction) {
    correction.save = async () => {
      if (!correction.reportValidity()) return null;
      return api.command('evidence.correct', find(d, 'EvidenceDocument', correction.dataset.id), Object.fromEntries(new FormData(correction)), correction);
    };
    correction.onsubmit = event => { event.preventDefault(); return correction.save(); };
  }
  const form = root.querySelector('form[data-form="import-preview"]');
  if (!form) return;
  let validated = null;
  const error = form.querySelector('[data-import-error]');
  const previewHost = root.querySelector('#import-preview');
  const invalidate = () => { if (validated) { validated = null; previewHost.innerHTML = '<p class="notice">The input changed. Preview it again before committing.</p>'; } };
  const setMode = () => {
    const values = Object.fromEntries(new FormData(form));
    form.querySelectorAll('[data-import-type]').forEach(group => { const active = values.entryMode !== 'advanced' && group.dataset.importType === values.kind; group.hidden = !active; group.querySelectorAll('input,textarea,select').forEach(control => { control.disabled = !active; }); });
    const advanced = form.querySelector('[data-import-advanced]'); advanced.hidden = values.entryMode !== 'advanced'; advanced.querySelector('textarea').disabled = advanced.hidden;
    invalidate();
  };
  form.querySelector('[name=kind]').onchange = setMode;
  form.querySelector('[name=entryMode]').onchange = setMode;
  form.addEventListener('input', invalidate);
  form.addEventListener('change', invalidate);
  setMode();
  form.querySelector('[data-import-file]').onchange = async event => {
    error.hidden = true;
    const file = event.target.files?.[0]; if (!file) return;
    try {
      if (!file.name.toLocaleLowerCase().endsWith('.txt')) throw new Error('Choose a UTF-8 plain text (.txt) file. Other formats are not supported.');
      if (file.size > 100000) throw new Error('This file exceeds the 100 KB document limit.');
      const content = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
      form.elements.content.value = content;
      if (!form.elements.title.value.trim()) form.elements.title.value = file.name.replace(/\.txt$/i, '');
      form.elements.content.dispatchEvent(new Event('input', { bubbles: true }));
    } catch (failure) { error.hidden = false; error.textContent = failure.message; event.target.value = ''; }
  };
  const preview = async () => {
    error.hidden = true;
    try {
      const input = parseItems(form, d);
      const resourceId = 'IMPORT-' + crypto.randomUUID();
      const result = await api.request('/api/command', { method: 'POST', headers: { 'Content-Type': 'application/json', 'If-Match': '"0"', 'Idempotency-Key': crypto.randomUUID() }, body: JSON.stringify({ command: input.kind + '.preview', resourceId, institutionId: api.state.route.query.institution, payload: { items: input.items } }) });
      const value = result.result || result;
      validated = value.rejected?.length ? null : { ...input, resourceId };
      previewHost.innerHTML = `<div class="import-step"><h3>Review import preview</h3><p><b>${value.valid} valid item(s)</b> · ${(value.rejected || []).length} rejected</p>${value.rejected?.length ? table(['Item', 'Problem'], value.rejected.map(item => [text(item.row), text(item.message)])) : ''}${value.items?.length ? table(input.kind === 'evidence' ? ['Document', 'Source owner', 'Period', 'Version'] : ['Indicator', 'Period', 'Value', 'Quality'], value.items.map(item => input.kind === 'evidence' ? [text(item.title), text(item.sourceOwner), periodLabel(item.period), text(item.version)] : [text(item.indicatorCode), periodLabel(item.period), text(item.value ?? 'Unavailable'), status(item.qualityStatus, 'quality')])) : ''}${input.kind === 'evidence' && value.items?.length ? `<details><summary>Inspect proposed plain text</summary>${value.items.map(item => `<h4>${text(item.title)}</h4><pre class="import-text-preview">${text(item.content)}</pre>`).join('')}</details>` : ''}${validated ? '<button type="button" class="primary" id="commit-import">Commit validated items</button>' : '<p>Correct the highlighted fields above and preview again. No items have been committed.</p>'}</div>`;
      const commit = previewHost.querySelector('#commit-import');
      if (commit) commit.onclick = async () => {
        const inputToCommit = validated; if (!inputToCommit) return null;
        commit.disabled = true;
        const result = await api.command(inputToCommit.kind + '.import', null, { items: inputToCommit.items }, form, inputToCommit.resourceId);
        if (result) {
          const value = result.result || result;
          const message = `${value.createdCount} new ${inputToCommit.kind === 'evidence' ? 'document version(s)' : 'observation(s)'} imported. ${inputToCommit.items.length - value.createdCount} identical item(s) already existed.`;
          api.state.importResult = message;
          const target = document.getElementById('import-result'); if (target) target.innerHTML = `<p class="notice notice-success">${text(message)}</p>`;
          api.announce(message);
        } else if (commit.isConnected) commit.disabled = false;
        return result;
      };
      return null;
    } catch (failure) { error.hidden = false; error.textContent = failure.message; return null; }
  };
  form.save = async () => { api.announce('Preview the import and use Commit validated items before switching.', true); return null; };
  form.onsubmit = event => { event.preventDefault(); return preview(); };
}
