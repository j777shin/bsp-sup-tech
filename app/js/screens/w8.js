import { DB, rows, get, fmtDate, fmtDT, label, userName, insert, audit, newId, nowStr, update, notify, AS_OF } from "../data.js";
import { esc, badge, table, link, code, dl, toast, sourceStrip } from "../ui.js";

// W8 AI signal summary. Reads Signal, NewsItem, IndicatorValue. Writes AISummary, AISummaryItem, TicklerEntry.
export function view(params, query) {
  const sums = rows("AISummary").sort((a, b) => b.generated_at.localeCompare(a.generated_at) || a.institution_id.localeCompare(b.institution_id));
  const sel = get("AISummary", query.s) || sums[0];
  const html = `
    <h1>AI signal summary</h1>
    <p class="sub">Weekly AI-drafted summary of a bank's signals. Every line cites a signal with its source and date. Nothing is saved to the supervisory record until a supervisor approves, edits or rejects it. <span class="src">DD 118; RM para 58-59</span></p>
    ${sourceStrip("W8", { systems: ["SFI Pulse", "IDEA", "SAFr QIT"] })}
    ${useCase(sums)}
    <div class="row">
      <div style="flex:2 1 380px">${table([
        { h: "Bank", f: (s) => link(`/w1/${s.institution_id}`, esc(get("Institution", s.institution_id).short_name), "mono") },
        { h: "Week", f: (s) => `${fmtDate(s.period_start)} – ${fmtDate(s.period_end)}`, cls: "nowrap" },
        { h: "Generated", f: (s) => fmtDT(s.generated_at), cls: "nowrap" },
        { h: "Lines", f: (s) => rows("AISummaryItem", (i) => i.summary_id === s.summary_id).length, num: true },
        { h: "Status", f: (s) => badge(s.status) },
      ], sums, { rowAttrs: (s) => `class="click ${sel && s.summary_id === sel.summary_id ? "sel" : ""}" data-s="${s.summary_id}"` })}</div>
      <div style="flex:3 1 480px">${sel ? detail(sel) : ""}</div>
    </div>`;
  const after = (root) => {
    root.querySelectorAll("tr[data-s]").forEach((tr) => { tr.onclick = () => { location.hash = `/w8?s=${tr.dataset.s}`; }; });
    const form = root.querySelector("#review");
    if (form) form.onsubmit = (e) => {
      e.preventDefault();
      const f = new FormData(form);
      const verdict = e.submitter.value;
      const reason = (f.get("review_reason") || "").trim();
      const edited = (f.get("edited_text") || "").trim();
      if (verdict === "rejected" && !reason) { root.querySelector("#rev-err").textContent = "A reason is required when rejecting."; return; }
      const status = verdict === "approved" && edited ? "edited_and_approved" : verdict;
      update("AISummary", sel.summary_id, { status, reviewed_by_user_id: DB.currentUser.user_id, reviewed_at: nowStr(), review_reason: reason || null, edited_text: edited || null },
        verdict === "rejected" ? "reject" : "approve", reason || null);
      if (status !== "rejected") {
        const tid = newId("TIC");
        const items = rows("AISummaryItem", (i) => i.summary_id === sel.summary_id);
        insert("TicklerEntry", { entry_id: tid, institution_id: sel.institution_id, entry_date: AS_OF, category: "other",
          text: edited || `Weekly AI summary approved: ${items.length} signal(s). ${sel.suggested_next_step || ""}`.trim(), author_user_id: DB.currentUser.user_id, source_ref: sel.summary_id });
        audit("create", "TicklerEntry", tid, { after: { source_ref: sel.summary_id } });
      }
      toast(status === "rejected" ? "Summary rejected and audited" : "Summary approved; written to the bank's tickler");
      notify();
    };
  };
  return { html, after };
}

function detail(s) {
  const inst = get("Institution", s.institution_id);
  const items = rows("AISummaryItem", (i) => i.summary_id === s.summary_id).sort((a, b) => a.order - b.order);
  const open = s.status === "draft_unreviewed";
  return `<div class="panel ai">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">
      <h2 style="margin:0">${esc(inst.name)}, week ${fmtDate(s.period_start)} to ${fmtDate(s.period_end)}</h2>
      <span class="ai-label">AI draft, ${esc(s.model_id)}, prompt ${esc(s.prompt_version)}</span>
    </div>
    <p class="muted small">${code(s.summary_id)} generated ${fmtDT(s.generated_at)} ${badge(s.status)}${s.reviewed_at ? ` · reviewed by ${esc(userName(s.reviewed_by_user_id))} ${fmtDT(s.reviewed_at)}` : ""}</p>
    <h3>Summary lines (each cites a signal)</h3>
    <ol style="padding-left:20px;margin:0">${items.map((i) => {
      const sig = get("Signal", i.signal_id);
      return `<li style="margin:6px 0">${esc(i.text)}<div class="small muted">source ${esc(i.source_label)}, ${fmtDate(i.source_date)} · cites ${link(`/w3/${sig.status}?sig=${sig.signal_id}`, esc(sig.signal_id), "mono")} ${badge(sig.status)}</div></li>`;
    }).join("")}</ol>
    <h3>Suggested next step</h3><p style="margin:0">${esc(s.suggested_next_step || "—")}</p>
    ${s.edited_text ? `<h3>Supervisor's edited version</h3><p style="margin:0">${esc(s.edited_text)}</p>` : ""}
    ${s.review_reason ? `<h3>Review reason</h3><p style="margin:0">${esc(s.review_reason)}</p>` : ""}
    ${open ? `<h3>Supervisor review</h3>
      <form class="form" id="review">
        <label>Edit the text before approving (optional) <textarea name="edited_text" placeholder="Leave empty to approve the draft as written"></textarea></label>
        <label>Reason (required when rejecting) <input type="text" name="review_reason"></label>
        <div class="actions"><span class="err" id="rev-err"></span><button value="rejected">Reject</button><button class="primary" value="approved">Approve</button></div>
      </form>
      <p class="note">Approving writes the summary to the bank's tickler on the bank view and an AuditEvent with actor type “ai” for the generation and “user” for the review. The sandbox model name is to be confirmed (RM para 58).</p>` : ""}
  </div>`;
}

// The use-case card the sprint asks of every AI use: authorised sources,
// expected output, quality checks, traceability and the review point
// (FSS feedback on the architecture; CS 40, 42 scenario 5; RM para 58-59).
function useCase(sums) {
  const items = rows("AISummaryItem");
  const cited = items.filter((i) => i.signal_id && get("Signal", i.signal_id) && i.source_label && i.source_date).length;
  const generated = rows("AuditEvent", (e) => e.actor_type === "ai").length;
  const reviewed = sums.filter((x) => x.status !== "draft_unreviewed").length;
  const models = [...new Set(sums.map((x) => `${x.model_id}, prompt ${x.prompt_version}`))].join("; ");
  const row = (k, v) => `<div class="uc-row"><dt>${k}</dt><dd>${v}</dd></div>`;
  return `<div class="panel usecase"><h2>AI use case: weekly signal summary</h2>
    <p class="small muted" style="margin:-4px 0 8px">Drawn from the shared AI-enabled supervisory services, not a module of its own. The same card applies to every AI use selected in the sprint.</p>
    <dl class="uc">
      ${row("Authorised sources", "This bank's signals for the week, the SFI Pulse news items and the indicator values behind them, as published by DSA. Nothing else; synthetic data only in the sprint.")}
      ${row("Expected output", "Up to a few lines, each tied to one signal, and one suggested next step. A draft, labelled as AI.")}
      ${row("Quality checks", `Every line must cite a signal with its source and date: <b>${cited} of ${items.length}</b> lines do. Model and prompt version are recorded (${esc(models || "none")}).`)}
      ${row("Traceability", `Line → signal → indicator value or news item → submission. Generation is logged with actor “AI” (${generated} events); the review is logged with the supervisor's name.`)}
      ${row("Review point", `The account officer approves, edits or rejects; a reason is required to reject. Nothing reaches the record before approval (${reviewed} of ${sums.length} reviewed).`)}
      ${row("Decision authority", "Stays with the supervisor. The summary decides nothing: decisions on each signal are recorded in the signals queue.")}
    </dl></div>`;
}
