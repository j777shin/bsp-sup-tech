import { esc, text, status, date, dateTime, periodLabel, list, find, empty, selectedAssessment } from './components.js';

const optionTitle = (version, document) => version?.title || document?.title || 'Previously selected evidence';
const localText = value => String(value ?? '').toLocaleLowerCase();

// Stored locators and assistant citations use Python str.splitlines(). Match
// those boundaries without normalizing or rewriting the actual source text.
export function evidenceLines(value) {
  const source=String(value??'');
  if(!source)return [];
  const lines=source.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/);
  if(/[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]$/.test(source))lines.pop();
  return lines;
}

export function evidenceChoice(d, name = 'evidenceVersionIds', selected = []) {
  const selectedIds = new Set((Array.isArray(selected) ? selected : []).map(value => typeof value === 'string' ? value : value.versionId).filter(Boolean));
  const versions = list(d, 'EvidenceVersion');
  const all = [...versions, ...[...selectedIds].filter(id => !versions.some(v => v.id === id)).map(id => ({ id }))];
  const rows = all.map(version => {
    const doc = find(d, 'EvidenceDocument', version.documentId);
    const current = doc?.currentVersionId === version.id;
    const title = optionTitle(version, doc);
    return `<div class="evidence-choice" data-choice-text="${esc(localText([title, version.sourceOwner || doc?.sourceOwner, version.period, version.version, version.id, version.createdAt, current ? 'current' : 'earlier'].join(' ')))}"><label class="check"><input type="checkbox" name="${esc(name)}" value="${esc(version.id)}" ${selectedIds.has(version.id) ? 'checked' : ''}><span><span class="choice-title">${text(title)}</span><span class="evidence-choice-meta">${version.documentId ? `${text(version.sourceOwner || doc?.sourceOwner)} · ${periodLabel(version.period || doc?.period)} · Version ${text(version.version)} · ${current ? 'Current' : 'Earlier version'}${version.derivedInputStatus==='stale'?' · Derived input corrected':version.provenance?' · Derived analytical evidence':''}` : 'Source access changed; review this saved selection.'}${version.documentId?` · ${text(version.id.slice(-12))} · saved ${dateTime(version.createdAt)}`:''}</span></span></label><button type="button" class="link-button" data-evidence="${esc(version.id)}" ${version.documentId ? '' : 'disabled'} aria-label="Preview ${esc(title)}${version.version ? ', version ' + esc(version.version) : ''}">Preview</button></div>`;
  });
  return `<fieldset class="evidence-choices" data-evidence-choice><legend>Supporting evidence <span class="selection-count" aria-live="polite">${selectedIds.size} selected</span></legend><label class="choice-search">Find a document<input type="search" data-evidence-search data-ui-only="true" placeholder="Title, source, period or version" autocomplete="off"></label><div class="evidence-choice-list">${rows.join('') || empty('No evidence is available for this institution.')}</div><p class="choice-no-results small muted" hidden>No documents match this search.</p><p class="small muted">Choose relevant versions. Earlier cited versions remain available.</p></fieldset>`;
}

export function citations(d, idsOrCitations = []) {
  return (idsOrCitations || []).map(ref => {
    const id = typeof ref === 'string' ? ref : ref.versionId || ref.id;
    const version = find(d, 'EvidenceVersion', id);
    const locator = typeof ref === 'object' ? ref.locator || ref.locators?.[0] : null;
    return `<button type="button" class="citation" data-evidence="${esc(id)}" ${locator ? `data-locator="${esc(JSON.stringify(locator))}"` : ''}>${text(version?.title || 'Cited evidence')} · Version ${text(version?.version || 'unavailable')}${locator ? ` · lines ${text(locator.startLine)}–${text(locator.endLine)}` : ''}</button>`;
  }).join(' ');
}

export function bindEvidence(root, api) {
  root.querySelectorAll('[data-evidence-choice]').forEach(choice => {
    const search = choice.querySelector('[data-evidence-search]');
    const update = () => {
      const query = localText(search.value).trim();
      let visible = 0;
      choice.querySelectorAll('.evidence-choice').forEach(row => { row.hidden = !row.dataset.choiceText.includes(query); row.style.display = row.hidden ? 'none' : ''; visible += Number(!row.hidden); });
      choice.querySelector('.selection-count').textContent = `${choice.querySelectorAll('input[type=checkbox]:checked').length} selected`;
      choice.querySelector('.choice-no-results').hidden = visible > 0;
    };
    search.addEventListener('input', update);
    choice.querySelectorAll('input[type=checkbox]').forEach(input => input.addEventListener('change', update));
    update();
  });
  root.querySelectorAll('[data-evidence]').forEach(button => {
    button.onclick = () => {
      let locator = null;
      try { locator = button.dataset.locator ? JSON.parse(button.dataset.locator) : null; } catch { /* Invalid locators are ignored; source content is still safely inspectable. */ }
      if (!locator) {
        const form = button.closest('form'), id = button.dataset.evidence;
        const start = form?.elements.namedItem('citationStart:' + id), end = form?.elements.namedItem('citationEnd:' + id), section = form?.elements.namedItem('citationSection:' + id);
        if (start && end) locator = { section: section?.value || 'Selected passage', startLine: Number(start.value), endLine: Number(end.value) };
      }
      return openEvidence(button.dataset.evidence, button, api, locator);
    };
  });
}

let sequence = 0;
let detachViewer = () => {};
let restoreBackground = () => {};
let activeStorageKey = null;
const VIEWER_STORAGE_PREFIX = 'bsp:evidence-viewer:v1:';
function viewerContext(api) {
  const d = api.state.data;
  return { actorId: d?.actor.id, institutionId: d?.institution.institution_id, assessmentId: selectedAssessment(d, api.state.route)?.id || null };
}
function storageKey(context) {
  return VIEWER_STORAGE_PREFIX + JSON.stringify([context.actorId, context.institutionId, context.assessmentId]);
}
function persistViewer(value) {
  if (!value?.storageKey) return;
  // Persist only a location in a document, never its content or authorization.
  try { sessionStorage.setItem(value.storageKey, JSON.stringify({ id: value.id, locator: value.locator ? { section: value.locator.section, startLine: value.locator.startLine, endLine: value.locator.endLine } : null, scroll: value.scroll || 0 })); } catch { /* Restricted browser storage leaves the in-memory viewer usable. */ }
}
function forgetViewer(key) {
  if (key) try { sessionStorage.removeItem(key); } catch { /* Storage may be unavailable. */ }
}
function savedViewer(api, context) {
  const key = storageKey(context);
  try {
    const value = JSON.parse(sessionStorage.getItem(key) || 'null');
    if (!value) return null;
    const version = typeof value.id === 'string' && find(api.state.data, 'EvidenceVersion', value.id);
    const locator = value.locator;
    const validLocator = !locator || (typeof locator.section === 'string' && locator.section.length <= 300 && Number.isInteger(locator.startLine) && Number.isInteger(locator.endLine) && locator.startLine > 0 && locator.endLine >= locator.startLine);
    if (!version || version.institutionId !== context.institutionId || !validLocator || !Number.isFinite(value.scroll) || value.scroll < 0) { forgetViewer(key); return null; }
    return { id: value.id, locator, scroll: value.scroll, ...context, storageKey: key };
  } catch { forgetViewer(key); return null; }
}
const viewerMode = () => window.innerWidth < 900 ? 'modal' : window.innerWidth < 1600 ? 'drawer' : 'wide';

function makeInert(host) {
  const siblings = [...host.parentElement.children].filter(node => node !== host);
  const previous = siblings.map(node => [node, node.inert]);
  siblings.forEach(node => { node.inert = true; });
  return () => previous.forEach(([node, inert]) => { node.inert = inert; });
}

export function closeEvidence(api, trigger, forget = true, restoreFocus = true) {
  sequence += 1;
  detachViewer();
  restoreBackground();
  const host = document.getElementById('evidence-host');
  host?.querySelector('dialog[open]')?.close();
  if (host) { host.replaceChildren(); delete host.dataset.mode; }
  document.body.classList.remove('evidence-open');
  const id = api.state.evidence?.id;
  if (forget) forgetViewer(api.state.evidence?.storageKey || activeStorageKey);
  activeStorageKey = null;
  api.state.evidence = null;
  const fallback = id && [...document.querySelectorAll('[data-evidence]')].find(button => button.dataset.evidence === id);
  const target = trigger?.isConnected ? trigger : fallback;
  if (restoreFocus) {
    if (target) target.focus();
    else document.getElementById('main')?.focus({ preventScroll: true });
  }
}

export async function openEvidence(id, trigger, api, selectedLocator = null, restoring = false) {
  detachViewer();
  restoreBackground();
  const { state, request } = api;
  const host = document.getElementById('evidence-host');
  if (!host || !state.data) return;
  const oldState = state.evidence;
  const version = find(state.data, 'EvidenceVersion', id);
  const doc = find(state.data, 'EvidenceDocument', version?.documentId);
  const locator = selectedLocator || version?.locator || null;
  const mode = viewerMode();
  const marker = ++sequence;
  const savedScroll = restoring && oldState?.id === id ? oldState.scroll || 0 : 0;
  const context = viewerContext(api);
  activeStorageKey = storageKey(context);
  state.evidence = { id, locator, scroll: savedScroll, ...context, storageKey: activeStorageKey };
  persistViewer(state.evidence);
  host.dataset.mode = mode;
  document.body.classList.add('evidence-open');
  const tag = mode === 'modal' ? 'dialog' : 'aside';
  const history = list(state.data, 'EvidenceVersion').filter(v => v.documentId === version?.documentId);
  host.innerHTML = `<${tag} class="evidence-viewer" aria-labelledby="evidence-title" ${mode === 'modal' ? 'aria-modal="true"' : 'role="complementary"'}><div class="evidence-viewer-head"><div><p class="eyebrow">Evidence · Version ${text(version?.version || 'unavailable')}</p><h2 id="evidence-title">${text(optionTitle(version, doc))}</h2></div><button type="button" id="close-evidence" aria-label="Close evidence viewer">Close</button></div><div class="evidence-body"><dl class="metadata evidence-meta"><dt>Source owner</dt><dd>${text(version?.sourceOwner || doc?.sourceOwner)}</dd><dt>Reporting period</dt><dd>${periodLabel(version?.period || doc?.period)}</dd><dt>Received</dt><dd>${date(version?.receivedDate || doc?.receivedDate)}</dd><dt>Quality</dt><dd>${status(version?.qualityStatus || doc?.qualityStatus, 'quality')}</dd></dl><p class="citation-location">${text(locator?.section || 'Full document')}${locator ? ` · lines ${text(locator.startLine)}–${text(locator.endLine)}` : ''}</p><div id="evidence-content" class="document-content" role="region" aria-label="Document content" tabindex="0">Loading evidence…</div><div class="evidence-links"><a class="btn" href="/api/evidence/${encodeURIComponent(id)}/download">Download plain text</a><details><summary>Version history</summary>${history.map(v => `<button type="button" class="history-version ${v.id === id ? 'current' : ''}" data-view-version="${esc(v.id)}">Version ${text(v.version)} · ${date(v.receivedDate)}${v.id === doc?.currentVersionId ? ' · Current' : ''}${v.id === id ? ' · Viewing' : ''}</button>`).join('') || '<p>No version history available.</p>'}<dl class="metadata"><dt>Version ID</dt><dd class="mono break">${text(id)}</dd><dt>Content fingerprint</dt><dd class="mono break">${text(version?.contentHash)}</dd><dt>Records custodian</dt><dd>${text(doc?.recordsCustodian)}</dd></dl></details></div></div></${tag}>`;
  const panel = host.firstElementChild;
  const closeButton = panel.querySelector('#close-evidence');
  const body = panel.querySelector('.evidence-body');
  closeButton.onclick = () => closeEvidence(api, trigger);
  panel.querySelectorAll('[data-view-version]').forEach(button => { button.onclick = () => openEvidence(button.dataset.viewVersion, trigger, api); });
  const onKey = event => {
    if (event.key === 'Escape') { event.preventDefault(); closeEvidence(api, trigger); }
    if (event.key === 'Tab' && mode === 'modal') {
      const controls = [...panel.querySelectorAll('button:not([disabled]),a[href],summary,[tabindex="0"]')].filter(el => { const closed = el.closest('details:not([open])'); return el.getClientRects().length && (!closed || (el.tagName === 'SUMMARY' && el.parentElement === closed)); });
      const first = controls[0], last = controls.at(-1);
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
    }
  };
  panel.addEventListener('keydown', onKey);
  panel.addEventListener('cancel', event => { event.preventDefault(); closeEvidence(api, trigger); });
  body.addEventListener('scroll', () => { if (state.evidence?.id === id) { state.evidence.scroll = body.scrollTop; persistViewer(state.evidence); } });
  let resizeTimer;
  const onResize = () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { if (state.evidence?.id === id && viewerMode() !== mode) openEvidence(id, trigger, api, state.evidence.locator, true); }, 100); };
  window.addEventListener('resize', onResize);
  detachViewer = () => { clearTimeout(resizeTimer); window.removeEventListener('resize', onResize); panel.removeEventListener('keydown', onKey); };
  if (mode === 'modal') { panel.showModal(); restoreBackground = makeInert(host); }
  else restoreBackground = () => {};
  if (!restoring) closeButton.focus({ preventScroll: true });
  try {
    const content = await request('/api/evidence/' + encodeURIComponent(id) + '/content');
    if (marker !== sequence || state.evidence?.id !== id || state.data.actor.id !== state.evidence.actorId || state.data.institution.institution_id !== state.evidence.institutionId || viewerContext(api).assessmentId !== state.evidence.assessmentId) return;
    const target = panel.querySelector('#evidence-content');
    const plain = typeof content === 'string' ? content : content.content || '';
    target.replaceChildren();
    evidenceLines(plain).forEach((line, index) => {
      const row = document.createElement('span');
      const cited = locator && index + 1 >= Number(locator.startLine) && index + 1 <= Number(locator.endLine);
      row.className = 'document-line' + (cited ? ' cited-line' : '');
      row.dataset.line = String(index + 1);
      const number = document.createElement('span'); number.className = 'line-number'; number.setAttribute('aria-hidden', 'true'); number.textContent = String(index + 1);
      const passage = document.createElement('span'); passage.textContent = line || ' ';
      row.append(number, passage); target.append(row);
    });
    if (restoring) body.scrollTop = savedScroll;
    else { const selected = target.querySelector('.cited-line'); if (selected) body.scrollTop = Math.max(0, selected.offsetTop - body.offsetTop - body.clientHeight / 3); }
    state.evidence.scroll = body.scrollTop; persistViewer(state.evidence);
  } catch (error) {
    if (marker === sequence) {
      if (error.status === 403 || error.status === 404) forgetViewer(state.evidence?.storageKey);
      panel.querySelector('#evidence-content').textContent = error.status === 403 ? 'Access to this evidence is no longer permitted.' : 'Evidence could not be loaded. ' + error.message;
    }
  }
}

export function restoreEvidence(api) {
  const context = viewerContext(api);
  let previous = api.state.evidence;
  if (previous && (previous.actorId !== context.actorId || previous.institutionId !== context.institutionId || previous.assessmentId !== context.assessmentId)) {
    closeEvidence(api, null, false, false);
    previous = null;
  }
  if (!previous) {
    if (document.getElementById('evidence-host')?.childElementCount || document.body.classList.contains('evidence-open')) closeEvidence(api, null, false, false);
    previous = savedViewer(api, context);
  }
  if (!previous) return;
  api.state.evidence = previous;
  return openEvidence(previous.id, null, api, previous.locator, true);
}
