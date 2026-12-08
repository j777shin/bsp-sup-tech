/* One real pinned synthetic report. Native structured filters are explicit;
   report slicers never become assistant context or an authorization boundary. */
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const columns = { period: ['Periods','period'], institutionType: ['Institutions','institution_type'], institutionId: ['Institutions','institution_id'], indicatorCode: ['Metrics','code'] };

export function reportFilters(filters = {}) {
  return Object.entries(columns).filter(([key]) => filters[key]).map(([key, [table, column]]) => ({
    $schema: 'http://powerbi.com/product/schema#basic', target: {table, column}, operator: 'In',
    values: [filters[key]], filterType: 1, requireSingleSelection: true
  }));
}

export function renderPowerBI(model = {}) {
  const state = model.powerbi || model;
  const source = state.source || {};
  return `<section data-powerbi aria-label="Power BI synthetic analytics"><div class="panel-header"><div><h2>Power BI analysis</h2><p>Real report · fixed synthetic 20-bank snapshot · NBFI excluded</p></div><button type="button" data-powerbi-load>Load report</button></div>
    <p class="powerbi-period"><strong>Selected reporting period: ${escapeHTML(state.selectedPeriod||"shown in native filters")}</strong> · snapshot includes reports through Q3 2026.</p><p data-powerbi-state role="status">${escapeHTML(state.message || 'Load the pinned synthetic report with the current native filters.')}</p>
    <p data-powerbi-mismatch class="notice notice-warning" ${state.nativeAdjustments ? '' : 'hidden'}>Working corrections differ from this fixed Power BI snapshot. Use native analytics for corrected values.</p>
    <p class="muted">Only the application’s period, bank type, bank and metric filters are sent to this report. Application edits do not refresh its data. Native structured facts provide assistant context. Report selections do not change that context. Filters are presentation; the full report requires access to all 20 institutions.</p>
    <p data-powerbi-source class="muted">${source.tablesSha256 ? `Snapshot ${escapeHTML(source.tablesSha256.slice(0,12))} · published ${escapeHTML(state.publishedAt)}` : 'Pinned snapshot metadata appears when the report loads.'}</p>
    <p class="powerbi-scroll-cue">Scroll the report horizontally for readable chart labels. The native filtered table and authenticated Power BI link are also available.</p><div class="powerbi-scroll" role="region" tabindex="0" aria-label="Scrollable Power BI report"><div data-powerbi-canvas style="height:760px;min-height:520px;width:100%;border:1px solid var(--border, #ccd4df);border-radius:8px;overflow:hidden" aria-label="Embedded Power BI analytical report"></div></div>
    <p data-powerbi-open hidden><a target="_blank" rel="noopener noreferrer">Open the authenticated report in Power BI</a></p></section>`;
}

export function bindPowerBI(root, {filters = {}, nativeAdjustments = false, requestEmbed} = {}) {
  const panel = root.matches?.('[data-powerbi]') ? root : root.querySelector('[data-powerbi]');
  if (!panel) return () => {};
  const state = panel.querySelector('[data-powerbi-state]');
  const canvas = panel.querySelector('[data-powerbi-canvas]');
  const button = panel.querySelector('[data-powerbi-load]');
  const mismatch = panel.querySelector('[data-powerbi-mismatch]');
  let report, renewal, disposed = false, loading = false;
  const say = text => { if (!disposed) state.textContent = text; };
  const fetchEmbed = requestEmbed || (async () => {
    const response = await fetch('/api/powerbi/embed', {credentials:'same-origin', cache:'no-store'});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error?.message || data.message || 'Power BI is unavailable. Native analysis remains available.');
    return data;
  });
  const schedule = data => {
    clearTimeout(renewal);
    const remaining = Date.parse(data.expiration) - Date.now();
    if (!Number.isFinite(remaining)) return;
    // Embed lifetime can be capped by the operator's remaining Entra session.
    // Short valid tokens must not create a one-second issuance/audit loop.
    const delay = remaining > 180000 ? remaining - 120000 : Math.max(30000, remaining / 2);
    renewal = setTimeout(async () => {
      try {
        const fresh = await fetchEmbed();
        if (disposed) return;
        if (fresh.tokenType !== 'Embed' || fresh.allowEdit !== false || fresh.reportId !== data.reportId || fresh.semanticModelId !== data.semanticModelId) throw new Error('The scoped report token changed.');
        await report.setAccessToken(fresh.accessToken);
        schedule(fresh);
      } catch { say('Power BI sign-in needs renewal. Reload the report; native analysis remains available.'); }
    }, delay);
  };
  const load = async () => {
    if (loading || disposed) return;
    loading = true; button.disabled = true; say('Verifying authorized report access…');
    try {
      const data = await fetchEmbed();
      if (disposed) return;
      if (!data.available || !data.accessToken) throw new Error(data.message || 'This report is unavailable for the current identity.');
      if (data.tokenType !== 'Embed' || data.allowEdit !== false) throw new Error('A report-scoped view token is required. Native analysis remains available.');
      const client = window.powerbi;
      const models = window['powerbi-client']?.models;
      if (!client || !models) throw new Error('The pinned Power BI client did not load. Native analysis remains available.');
      if (report) client.reset(canvas);
      mismatch.hidden = !(nativeAdjustments || data.nativeAdjustments);
      panel.querySelector('[data-powerbi-source]').textContent = `Source snapshot SHA256 ${data.source.tablesSha256} · published ${data.publishedAt}. Unweighted medians of available reported percentages; no pooled or asset-weighted ratios.`;
      const open = panel.querySelector('[data-powerbi-open]'); open.hidden = false;
      const webURL = new URL(data.webUrl);
      const urlFilter = Object.entries(columns).filter(([key]) => filters[key]).map(([key, [table, column]]) => `${table}/${column} eq '${String(filters[key]).replaceAll("'", "''")}'`).join(' and ');
      if (urlFilter) webURL.searchParams.set('filter', urlFilter);
      open.querySelector('a').href = webURL.toString();
      say('Loading Power BI visuals with the selected period, institution, type and metric…');
      report = client.embed(canvas, {type:'report', id:data.reportId, embedUrl:data.embedUrl,
        accessToken:data.accessToken, tokenType:models.TokenType.Embed, permissions:models.Permissions.Read,
        filters:reportFilters(filters), settings:{panes:{filters:{visible:false},pageNavigation:{visible:true}},background:models.BackgroundType.Transparent}});
      let selectionApplied = false, visuallyRendered = false;
      const ready = () => { if (selectionApplied && visuallyRendered) say(`Power BI rendered for ${filters.period || "the selected period"}. Fixed 20-bank snapshot; application edits do not refresh it. Visual selections do not change application or assistant context.`); };
      // The token is held only by the supported SDK; never stored in URLs/storage/logs.
      report.on('loaded', async () => {
        try { await report.setFilters(reportFilters(filters)); selectionApplied = true; ready(); }
        catch { say('Power BI could not apply the native filters. Reload before comparing values.'); }
      });
      report.on('rendered', () => { visuallyRendered = true; ready(); });
      report.on('error', () => say('Power BI could not render this report. Reload or open the authenticated report; native analysis remains available.'));
      schedule(data);
      button.textContent = 'Reload report';
    } catch (error) { say(error.message || 'Power BI is unavailable. Native analysis remains available.'); }
    finally { loading = false; if (!disposed) button.disabled = false; }
  };
  button.addEventListener('click', load);
  return () => { disposed = true; clearTimeout(renewal); button.removeEventListener('click',load); if (report) window.powerbi?.reset(canvas); };
}
