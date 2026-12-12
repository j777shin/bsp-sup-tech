/** Calculated RAM ratings from the configured methodology, cell basis, preparer/reviewer and history.
 * The server calculates (backend/ram_engine.py). The browser only displays results and,
 * for the editor preview, reads the same heat map the server sends. No rule is hard-coded here. */
import { esc, text, label, list, find, person, date, dateTime, section, table, empty } from '../components.js';

export const methodology = d => d.ramCalculation?.methodology || null;
export const calculation = (d, version) => version ? d.ramCalculation?.versions?.[version.id] || null : null;
const SCALE_FOR = { inherentRisk:'inherentRisk', riskManagement:'qrm', qrm:'qrm', netRisk:'netRisk', rating:'support', support:'support', composite:'composite' };
export function rating(d, scale, code) {
  const labels = methodology(d)?.labels?.[SCALE_FOR[scale] || scale];
  if (code == null) return 'Not calculated';
  return labels?.[code] ? text(labels[code]) : label(code);
}
export function riskAreas(d, fallback) {
  const areas = methodology(d)?.riskAreas;
  return areas?.length ? areas.map(a => [a.code, a.label]) : fallback.map(code => [code, null]);
}
export function choices(d, scale, codes) { return codes.map(code => [code, methodology(d)?.labels?.[SCALE_FOR[scale] || scale]?.[code] || code]); }
export function calculatedNet(d, inherent, qrm) { return methodology(d)?.netRiskHeatMap?.[inherent]?.[qrm] || null; }
const tone = code => ({high:'danger', above_average:'warning', distressed:'danger', vulnerable:'warning', weak:'danger', needs_improvement:'warning'}[code] || 'neutral');
const badge = (d, scale, code) => `<span class="status status-${tone(code)}">${rating(d, scale, code)}</span>`;

export function methodologyBadge(d) {
  const m = methodology(d);
  return m ? `<span class="status status-warning" data-methodology-status="${esc(m.status)}">Interim BSP methodology · not validated</span>` : '';
}

export function summary(d, version) {
  const m = methodology(d), c = calculation(d, version);
  if (!m || !c) return '';
  const composite = c.composite || {}, tiers = Object.fromEntries((m.compositeTiers || []).map(t => [t.code, t.label]));
  const compositeNote = composite.notApplicable ? 'Not applicable for this combination' : composite.options?.length === 2 ? `${text(tiers[composite.tier] || composite.tier)} · ${text(tiers.lower || 'Lower Tier')}: ${rating(d,'composite',composite.options[1])}` : composite.rating ? 'Single outcome for this combination' : 'Needs every activity and support component';
  const differing = c.differingCells?.length || 0, unexplained = c.unexplainedDifferences?.length || 0;
  const provenance = c.frozen ? 'Frozen with the submitted version' : c.methodology?.appliedRetrospectively ? 'Recalculated for display · this version predates the engine' : 'Recalculated on every save';
  return `<section class="panel ram-calculated" aria-label="Calculated RAM ratings" data-ram-calculation><div class="section-heading"><h2>Calculated RAM ratings</h2>${methodologyBadge(d)}</div>
    <div class="ram-calculated-grid">
      <div><span class="summary-label">Overall net risk</span><strong data-calculated="overallNetRisk">${rating(d,'netRisk',c.overallNetRisk)}</strong><span>Importance-weighted across significant activities</span></div>
      <div><span class="summary-label">Overall support</span><strong data-calculated="overallSupport">${rating(d,'support',c.overallSupport)}</strong><span>${(c.supportComponents||[]).map(s=>`${text(s.component)} ${rating(d,'support',s.rating)}`).join(' · ')||'No support components'}</span></div>
      <div><span class="summary-label">Composite rating</span><strong data-calculated="composite">${composite.notApplicable?'Not applicable':rating(d,'composite',composite.rating)}</strong><span>${compositeNote}</span></div>
      <div><span class="summary-label">Examiner judgment</span><strong data-calculated="differing">${differing?`${differing} ${differing===1?'cell differs':'cells differ'}`:'Matches calculation'}</strong><span>${unexplained?`${unexplained} without a recorded reason`:differing?'Every difference has a reason':'Recorded net risk equals the calculation'}</span></div>
    </div>
    <p class="small muted">${text(provenance)} · ${text(m.title)} v${text(c.methodology?.version||m.version)} · Calculated ratings are a reference; the examiner's recorded rating is the judgment under review.</p>
    ${c.issues?.length?`<ul class="ram-calculation-issues">${c.issues.map(i=>`<li>${text(i.message)}</li>`).join('')}</ul>`:''}
    <details><summary>Methodology, source and open questions</summary>${methodologyDetails(d, c)}</details></section>`;
}

function methodologyDetails(d, c) {
  const m = methodology(d), agg = m.aggregation || {}, risk = Object.keys(m.netRiskHeatMap || {}), qrm = Object.keys(m.labels?.qrm || {});
  const heat = `<table class="ram-heat-map"><caption>Net risk heat map · inherent risk by quality of risk management</caption><thead><tr><th scope="col">Inherent risk</th>${qrm.map(q=>`<th scope="col">${rating(d,'qrm',q)}</th>`).join('')}</tr></thead><tbody>${risk.map(r=>`<tr><th scope="row">${rating(d,'inherentRisk',r)}</th>${qrm.map(q=>`<td>${badge(d,'netRisk',m.netRiskHeatMap[r][q])}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  return `<dl class="metadata"><dt>Status</dt><dd>${text(m.statusLabel)}</dd><dt>Source</dt><dd>${text(m.source?.document)} · received ${date(m.source?.receivedOn)}</dd><dt>Source SHA-256</dt><dd class="mono break">${text(m.source?.sha256)}</dd><dt>Methodology fingerprint</dt><dd class="mono break">${text(c.methodology?.hash||m.hash)}</dd><dt>Averaging</dt><dd>${text(agg.methodOptions?.[agg.method]||agg.method)}</dd><dt>Rounding</dt><dd>${text(agg.roundingNote)}</dd><dt>Activity inherent risk</dt><dd>${text(agg.activityInherentRiskNote)}</dd><dt>Overall support</dt><dd>${text(agg.overallSupportNote)}</dd></dl>${heat}<h3>Questions for BSP to confirm</h3><ol class="ram-open-questions">${(m.openQuestions||[]).map(q=>`<li>${text(q)}</li>`).join('')}</ol><p class="small muted">Edit <code>config/methodology/bsp-ram-interim-v0.1.json</code> to change scales, tables or aggregation. Each submission freezes the methodology fingerprint it used.</p>`;
}

export function matrixCell(d, version, s) {
  const c = calculation(d, version)?.cells?.[s.id];
  if (!c || !c.applicable) return '';
  if (!c.calculatedNetRisk) return '<span class="matrix-calc">Calculation pending ratings</span>';
  return c.differs ? `<span class="matrix-calc matrix-calc-differs" data-calc-differs="${esc(s.id)}">Calculated ${rating(d,'netRisk',c.calculatedNetRisk)} · ${c.judgmentReason?'judgment recorded':'no reason recorded'}</span>` : '';
}
export function activityNet(d, version, activityId) {
  const a = calculation(d, version)?.activities?.find(x => x.activityId === activityId);
  if (!a) return '<td class="matrix-empty">—</td>';
  return `<td class="matrix-activity-net" data-activity-net="${esc(activityId)}">${a.complete?badge(d,'netRisk',a.netRisk):'<span class="matrix-calc">Incomplete</span>'}<span class="matrix-calc">IR ${rating(d,'inherentRisk',a.inherentRisk)} · QRM ${rating(d,'qrm',a.adjustedQrm)}${a.importance?` · Importance ${text(a.importance)}`:''}</span></td>`;
}
export function overallRow(d, version, areas) {
  const c = calculation(d, version);
  if (!c) return '';
  return `<tfoot><tr><th scope="row">Overall net risk</th>${areas.map(([code])=>{const col=c.columns?.[code];return `<td class="matrix-overall">${col?.cells?badge(d,'netRisk',col.netRisk):'<span class="matrix-calc">No cells</span>'}${col?.cells?`<span class="matrix-calc">IR ${rating(d,'inherentRisk',col.inherentRisk)} · QRM ${rating(d,'qrm',col.qrm)}</span>`:''}</td>`;}).join('')}<td class="matrix-overall" data-overall-net>${badge(d,'netRisk',c.overallNetRisk)}</td></tr></tfoot>`;
}

/** BCB-style header: who prepared the cell, who reviewed the version, and when. */
export function cellHeader(d, a, version, s) {
  const approvedReview = version && list(d,'Review').find(r => r.versionId === version.id && r.status === 'approved');
  const openReview = version && list(d,'Review').find(r => r.versionId === version.id && r.status === 'open');
  const kind = version && find(d,'AssessmentDraft',version.id) ? 'Working draft' : approvedReview ? 'Approved version' : openReview ? 'Submitted · awaiting review' : 'Preserved version';
  const reviewed = approvedReview ? `${person(d,approvedReview.decidedBy)} · ${dateTime(approvedReview.decidedAt)}` : openReview ? 'Awaiting independent review' : 'Not yet reviewed';
  return `<dl class="ram-cell-header" data-ram-cell-header><dt>Institution</dt><dd>${text(d.institution?.name)}</dd><dt>Activity / risk</dt><dd>${text(s.label)}</dd><dt>Status</dt><dd>${text(kind)} · ${label(s.state)}</dd><dt>Prepared by</dt><dd>${s.reviewedBy?`${person(d,s.reviewedBy)} · ${dateTime(s.reviewedAt)}`:version?.submittedBy?`${person(d,version.submittedBy)} · submitted ${dateTime(version.submittedAt)}`:'Not yet prepared in this draft'}</dd><dt>Reviewed by</dt><dd>${reviewed}</dd></dl>`;
}

export function cellCalculation(d, version, s) {
  const calc = calculation(d, version), c = calc?.cells?.[s.id];
  if (!c) return '';
  if (!c.applicable) return '<p class="small muted">Not applicable this cycle · excluded from the calculation.</p>';
  const a = calc.activities?.find(x => x.activityId === s.activityId);
  const judgment = c.differs ? `<p class="notice notice-warning" data-judgment-differs><strong>Examiner judgment differs</strong> · Recorded ${rating(d,'netRisk',c.recordedNetRisk)}; calculated ${rating(d,'netRisk',c.calculatedNetRisk)}. ${c.judgmentReason?`Reason: ${text(c.judgmentReason)}`:'No reason recorded. Earlier judgments predate this methodology; changing a rating now requires a reason.'}</p>` : c.calculatedNetRisk ? '<p class="small muted" data-judgment-matches>Recorded net risk equals the calculation.</p>' : '';
  return `<section class="ram-cell-calculation" aria-label="Rating basis"><h3>Rating basis</h3><table class="ram-basis"><tbody><tr><th scope="row">Inherent risk</th><td>${rating(d,'inherentRisk',c.inherentRisk)}</td></tr><tr><th scope="row">Quality of risk management</th><td>${rating(d,'qrm',c.qrm)}</td></tr><tr><th scope="row">Calculated net risk</th><td data-calculated-net="${esc(c.calculatedNetRisk||'')}">${c.calculatedNetRisk?badge(d,'netRisk',c.calculatedNetRisk):'Needs both ratings'} <span class="small muted">heat map</span></td></tr><tr><th scope="row">Recorded net risk</th><td>${rating(d,'netRisk',c.recordedNetRisk)}</td></tr>${a?`<tr><th scope="row">${text(a.label)} · activity net risk</th><td>${a.complete?badge(d,'netRisk',a.netRisk):'Incomplete'} <span class="small muted">IR ${rating(d,'inherentRisk',a.inherentRisk)} × QRM ${rating(d,'qrm',a.adjustedQrm)}${a.controlFunctionsApplied?' (after Compliance and Internal Audit)':''}</span></td></tr>`:''}</tbody></table>${judgment}</section>`;
}

/** Every preserved version of this cell, with who submitted it and the review outcome. */
export function cellHistory(d, a, s, versionName) {
  const versions = list(d,'AssessmentVersion').filter(v => v.assessmentId === a.id && v.sections?.some(x => x.id === s.id)).sort((x,y) => String(x.submittedAt).localeCompare(String(y.submittedAt)));
  if (!versions.length) return '';
  const rows = versions.slice().reverse().map(v => {
    const cell = v.sections.find(x => x.id === s.id), review = list(d,'Review').filter(r => r.versionId === v.id).at(-1);
    const outcome = v.id === a.approvedVersionId ? 'Approved · current' : review ? label(review.status) : v.scenarioHistory ? 'Approved · scenario history' : 'Submitted';
    const judgment = s.type === 'ram' ? `${rating(d,'netRisk',cell.netRisk)}<span class="cell-detail">IR ${rating(d,'inherentRisk',cell.inherentRisk)} · QRM ${rating(d,'qrm',cell.riskManagement)}</span>` : rating(d,'support',cell.rating);
    return [text(versionName(d,v.id)), judgment, `${person(d,v.submittedBy)}<span class="cell-detail">${date(v.submittedAt)}</span>`, review?.decidedBy ? `${text(outcome)}<span class="cell-detail">${person(d,review.decidedBy)} · ${date(review.decidedAt)}</span>` : text(outcome)];
  });
  return `<details class="ram-cell-history" data-ram-cell-history open><summary>Assessment history · ${versions.length} ${versions.length===1?'version':'versions'}</summary>${table(['Version','Rating','Submitted','Outcome'],rows,{caption:'Preserved versions of this cell'})}</details>`;
}

export function judgmentField(d, s) {
  if (s.type !== 'ram') return '';
  return `<div class="ram-judgment" data-judgment-panel><p class="field-help" data-live-calculated aria-live="polite"></p><button type="button" class="secondary-action" data-use-calculated>Use calculated net risk</button><label>Reason the net risk differs from the calculation <span class="small muted">(required when they differ)</span><textarea name="judgmentReason">${esc(s.judgmentReason||'')}</textarea></label></div>`;
}

export function bind(root, api) {
  const d = api.state.data, form = root.querySelector('form[data-form=assessment-section]');
  if (!form?.elements.inherentRisk || !form.elements.netRisk) return;
  const hint = form.querySelector('[data-live-calculated]'), use = form.querySelector('[data-use-calculated]'), reason = form.elements.judgmentReason;
  const update = () => {
    const calc = calculatedNet(d, form.elements.inherentRisk.value, form.elements.riskManagement.value), differs = calc && calc !== form.elements.netRisk.value;
    if (hint) hint.innerHTML = calc ? `Calculated net risk: <strong>${rating(d,'netRisk',calc)}</strong> · ${differs ? 'your net risk differs, so record a reason.' : 'your net risk matches.'}` : 'Choose inherent risk and risk management to see the calculated net risk.';
    if (use) { use.disabled = !calc || !differs; use.dataset.value = calc || ''; }
    if (reason) reason.required = Boolean(differs) && form.elements.state.value === 'updated';
  };
  ['inherentRisk','riskManagement','netRisk','state'].forEach(name => form.elements[name]?.addEventListener('change', update));
  if (use) use.onclick = () => { form.elements.netRisk.value = use.dataset.value; form.elements.state.value = 'updated'; form.elements.netRisk.dispatchEvent(new Event('change', {bubbles:true})); api.announce('Calculated net risk copied into the editor. Review the rationale and evidence, then save the section.'); };
  update();
}
