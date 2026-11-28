/* Local-model proposals bound to the exact originals in the preserved report. */
(() => {
  'use strict';
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[c]));
  const sameCondition = (a, b) => Object.keys(b).every(k => a?.[k] === b[k]);
  const isPendingReview = record => ['queued', 'running', 'repairing'].includes(record?.status);
  function queueMessage(record, now = Date.now()) {
    if (record.status !== 'queued') return '';
    const seconds = Math.max(0, Math.floor((now - Date.parse(record.submitted_at)) / 1000)) || 0;
    const elapsed = Math.floor(seconds / 60) + 'm ' + seconds % 60 + 's';
    const active = record.active_review;
    return 'Waiting ' + elapsed + (record.queue_position ? ' · queue position ' + record.queue_position +
      ' of ' + record.queue_size : '') + (active && active.id !== record.id
      ? ' · currently processing ' + active.case_id + ' / ' + active.condition.model +
        ' (' + (active.status === 'repairing' ? 'validation retry' : active.status) + ')' : '') + '.';
  }
  const savedReview = (records, condition) => {
    const matches = records.filter(r => sameCondition(r.condition, condition));
    return matches.findLast(r => r.result) || matches.at(-1);
  };
  async function readJsonResponse(response) {
    const text = await response.text();
    let result;
    try { result = JSON.parse(text); }
    catch {
      const error = new Error('This address returned a file-server response instead of the local review API. Open the live assessment service to run the model.');
      error.code = 'wrong_service';
      throw error;
    }
    if (!response.ok) throw new Error(result.detail || response.statusText || 'Local review request failed');
    return result;
  }
  function liveReviewURL(dataset, condition, origin = 'http://127.0.0.1:8781') {
    const url = new URL('/' + encodeURIComponent(dataset) + '/index.html', origin);
    for (const [key, value] of Object.entries(condition)) url.searchParams.set(key, value);
    url.hash = 'local-model-review';
    return url.href;
  }
  function decisionSummary(result) {
    const wording = result.checks?.some(c => 'patient_sentence' in c)
      ? {yes: 'Yes — evidence supports fitness', no: 'No — do not clear on current evidence'}
      : {yes: 'Yes — model proposal', no: 'No — model proposal',
      undetermined: 'Undetermined — further information required'};
    const reason = result.outcome === 'insufficient_information' && result.fitness === 'no'
      ? 'Required evidence is missing' : result.outcome.replaceAll('_', ' ');
    return `<h3>Model decision</h3><div class="decision">${esc(wording[result.fitness])}</div>
      <p><strong>${esc(reason)}</strong></p>
      <h3>Model explanation</h3><pre>${esc(result.explanation)}</pre>`;
  }
  function evidenceLink(record, source, label, check = null, reference = null,
                        origin = 'http://127.0.0.1:8781') {
    const supplied = record.payload.guideline_evidence.some(s =>
      s.source_slot === source.source_slot && s.source_id === source.source_id);
    if (!supplied) return esc(label);
    let href = 'evidence_guide.pdf#page=' + Number(source.pdf_page);
    if (/^[a-f0-9]{64}$/.test(record.id)) {
      const url = new URL('/api/reviews/' + record.id + '/evidence/' + source.source_slot, origin);
      if (check != null) url.searchParams.set('check', check);
      if (reference != null) url.searchParams.set('reference', reference);
      href = url.href;
    }
    return `<a class="pdf-evidence-link" target="_blank" rel="noopener" href="${esc(href)}"
      title="Open the PDF page with focused, case-linked yellow highlights">${esc(label)}</a>`;
  }
  function reviewEvidenceDetails(record, origin = 'http://127.0.0.1:8781') {
    const p = record.payload, r = record.result, sources = p.guideline_evidence || [];
    const link = (s, label, check = null, reference = null) =>
      evidenceLink(record, s, label, check, reference, origin);
    const label = s => 'Section ' + s.section + ' · PDF ' + s.pdf_page;
    const byId = id => sources.find(s => s.source_id === id);
    let text = '';
    if (r) text += '<details open><summary>Evidence-to-patient checks</summary>' + (r.checks || []).map((c, i) => {
      const s = byId(c.source_id);
      return `<div class="review-check"><strong>${esc(c.finding.replaceAll('_', ' '))}</strong> · ${esc(c.applicability)}
        <p>${esc(c.comment)}</p><p>Patient wording${c.patient_sentence ? ' · sentence ' + esc(c.patient_sentence) : ''}:</p><blockquote>${esc(c.patient_quote || 'Not documented')}</blockquote>
        <p>Guideline wording${c.guideline_clause ? ' · excerpt #' + esc(c.guideline_clause) : ''}${
          c.guideline_pathway ? ' · ' + esc(c.guideline_pathway) + ' pathway' : ''}:</p>
        <blockquote>${esc(c.guideline_quote)}</blockquote>
        ${s ? '<p>' + link(s, s.source_id + ' · ' + label(s), i + 1) + '</p>' : ''}</div>`;
    }).join('') + '</details>';
    const audit = p.cross_reference_audit || [];
    const gaps = audit.filter(l => l.status !== 'available_units_supplied');
    text += `<details${gaps.length ? ' open' : ''}><summary>Cross-chapter dependency audit · ${gaps.length} unresolved links</summary>`;
    text += audit.length ? audit.map(l => {
      const from = byId(l.from_source_id);
      const targets = (l.available_target_ids || []).filter(id =>
        !(l.missing_target_ids || []).includes(id)).map(byId).filter(Boolean);
      return `<div class="review-check"><p>${esc(l.from_source_id)} → Section ${esc(l.section)}:
        <strong>${esc(l.status.replaceAll('_', ' '))}</strong></p>
        ${from ? '<p>Reference wording: ' + link(from, label(from), null, l.section) + '</p>' : ''}
        ${targets.length ? '<p>Supplied target passages: ' + targets.map(s => link(s, label(s))).join(' · ') + '</p>' : ''}
        ${l.missing_target_ids?.length ? '<p>Not supplied: ' + esc(l.missing_target_ids.join(', ')) + '</p>' : ''}</div>`;
    }).join('') : '<p>No explicit section dependency recorded in these originals.</p>';
    text += '</details>';
    if (p.patient_sentences) {
      const slots = new Map(sources.map(s => [s.source_slot, s]));
      text += '<details open><summary>Case sentences and candidate Top 10 PDF passages</summary>' +
        p.patient_sentences.map(g => `<div class="review-check"><strong>Sentence ${esc(g.sentence)}</strong>
          <blockquote>${esc(g.text)}</blockquote>${
          (g.candidate_source_slots || []).filter(i => slots.has(i)).map(i =>
            '<p>' + link(slots.get(i), '#' + i + ' · ' + label(slots.get(i))) + '</p>').join('')
          || '<p>All ten originals remain available to the model.</p>'}</div>`).join('') +
        '<p>Rank pairs are navigation aids; the model can cite any applicable supplied original.</p></details>';
    }
    text += '<details><summary>Exact model input: original note and all supplied passages</summary>' +
      `<h3>Original nurse note</h3><pre>${esc(p.nurse_note)}</pre>` + sources.map(s => `
      <h3>Slot ${s.source_slot} · ${esc(s.role)} · ${esc(s.source_id)}</h3>
      <p>${link(s, label(s))}</p><pre>${esc(s.source_text)}</pre>`).join('') + '</details>';
    const citedIds = new Set((r?.checks || []).map(c => c.source_id));
    const cited = sources.filter(s => citedIds.has(s.source_id));
    text += '<details><summary>Reproducibility record</summary>';
    if (cited.length) text += '<p>Guideline originals cited by this saved review:</p><ul>' +
      cited.map(s => '<li>' + link(s, s.source_id + ' · ' + label(s)) + '</li>').join('') + '</ul>';
    text += `<pre>${esc(JSON.stringify({id: record.id, model_digest: record.model_digest,
      condition: record.condition, payload_sha256: record.payload_sha256,
      prompt_tokens: record.raw_response?.prompt_eval_count, output_tokens: record.raw_response?.eval_count,
      retry_of: record.retry_of, model_calls: record.model_calls,
      attempts: record.attempts?.map(a => ({number: a.number, status: a.status,
        seconds: a.seconds, validation_error: a.validation_error}))}, null, 2))}</pre></details>`;
    return text;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = {readJsonResponse, savedReview, sameCondition, liveReviewURL, decisionSummary,
      isPendingReview, evidenceLink, reviewEvidenceDetails, queueMessage};
  }
  if (typeof document === 'undefined') return;
  const embedded = document.querySelector('#data, #dataset');
  if (!embedded) return;
  const data = JSON.parse(embedded.textContent);
  const dataset = window.fitnessReviewDataset;
  const cached = JSON.parse(document.getElementById('fitness-review-cache')?.textContent || '[]');
  const modelNames = ['qwen3.6:27b-q8_0', 'qwen3.5:9b-q4_K_M', 'qwen3.5:9b-q8_0', 'qwen3.5:27b-q4_K_M', 'llama3:8b', 'qwen3.5:4b-q4_K_M'];
  const pairedMode = 'paired_top10';
  const labels = data.labels || Object.fromEntries(data.targets.flatMap(m => [
    [m, data.names[m] + ' / Original'],
    [m + '__protected_completion', data.names[m] + ' / Allocation only'],
    [m + '__literal_facets', data.names[m] + ' / Literal facets']
  ]));
  const panel = document.createElement('section');
  panel.id = 'local-model-review';
  panel.innerHTML = `
    <style>
      #local-model-review{scroll-margin-top:20px;border-top:3px solid #2a576e}
      #local-model-review .review-controls{display:flex;gap:14px;flex-wrap:wrap;align-items:end}
      #local-model-review label{display:inline-flex;flex-direction:column;gap:6px;font-size:12px}
      #local-model-review button{cursor:pointer;background:#214e68;color:white;padding:10px 16px}
      #local-model-review button:disabled{opacity:.5;cursor:wait}
      #local-model-review pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.7 Segoe UI,Arial,sans-serif}
      #local-model-review .decision{font-size:24px;font-weight:650;margin:12px 0}
      #local-model-review .review-warning{padding:12px;border-left:3px solid #b08232;background:#fbf6eb}
      #local-model-review .review-meta{color:#61748a;font-size:12px}
      #local-model-review .review-check{border-top:1px solid #dce4ed;padding:12px 0}
      #local-model-review blockquote{white-space:pre-wrap;overflow-wrap:anywhere}
      #local-model-review .pdf-evidence-link{display:inline-flex;align-items:center;gap:7px;
        border:1px solid #ded6a9;border-radius:6px;padding:4px 9px;margin:3px 0;color:#325268;
        background:#fffdf4;text-decoration:none;font-size:12px;line-height:1.6}
      #local-model-review .pdf-evidence-link::before{content:'';width:9px;height:9px;
        background:#f7d95c;border-radius:2px;flex-shrink:0}
      #local-model-review .pdf-evidence-link:hover{background:#fff5bf;border-color:#d7b84a}
      #local-model-review .pdf-evidence-link:focus-visible{outline:2px solid #356e91;outline-offset:3px}
    </style>
    <h2>Local-model fitness assessment</h2>
    <p>The original nurse note plus the actual Top-K guideline originals from the selected
    method are sent to the local model. This is a provisional proposal for the selected scope;
    it does not replace clinical review or the production rule result.</p>
    <div class="review-controls">
      <label>Case / module<select id="jr-scope"></select></label>
      <label>Retrieval method / variant<select id="jr-method"></select></label>
      <label>Original evidence<select id="jr-k"><option value="5">Top 5</option><option value="10" selected>Top 10</option></select></label>
      <label>Local decision model<select id="jr-model"></select></label>
      <label>Evidence policy<select id="jr-policy"><option value="paired_top10">Sentence-paired Top 10</option>
        <option value="strict_topk">Exact Top K only (legacy)</option>
        <option value="explicit_references">Top K + explicit section references</option></select></label>
      <button id="jr-run">Assess selected evidence</button>
      <button id="jr-all">Assess all methods for this scope</button>
      <button id="jr-retry" hidden>Retry failed assessment</button>
    </div>
    <p><label>Previously generated model decisions<select id="jr-saved"></select></label></p>
    <p><label style="flex-direction:row"><input type="checkbox" id="jr-auto">
      Assess automatically when the selected case, method, Top K or model changes</label></p>
    <p class="review-meta">In sentence-paired mode, Yes means the evidence supports fitness for the
    selected scope. No means the evidence does not support clearance. The reason distinguishes a
    documented restriction from a missing fact or clause.</p>
    <p id="jr-connection"></p>
    <p><a id="jr-live" target="_blank" rel="noopener">Open live assessment for this exact selection</a>
      · <button id="jr-reconnect">Reconnect local service</button></p>
    <div id="jr-output" aria-live="polite"></div>
    <p><a href="/refinement/index.html#local-model-review">Five-method refinement review</a> ·
      <a href="/ten-methods/index.html#local-model-review">All ten preserved methods</a></p>`;
  const anchor = document.getElementById('cases') || document.getElementById('case-view')?.closest('section');
  if (anchor) anchor.after(panel);
  else document.querySelector('main').append(panel);
  const el = id => document.getElementById('jr-' + id);
  const caseIds = [...new Set(data.queries.map(q => q.case_id))];
  el('scope').innerHTML = caseIds.map(cid => {
    const scopes = data.queries.filter(q => q.case_id === cid);
    return (scopes.length > 1 ? `<option value="CASE:${esc(cid)}">${esc(cid)} / All requested modules</option>` : '') +
      scopes.map(q => `<option value="${esc(q.query_id)}">${esc(q.case_id + ' / ' + q.module)}</option>`).join('');
  }).join('');
  el('method').innerHTML = Object.entries(labels).map(([k, v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join('');
  el('model').innerHTML = modelNames.map(m => `<option>${esc(m)}</option>`).join('');
  let revision = 0;
  let connected = false;
  let installedModels = [];
  let timer;
  let applying = false;
  let activeReview = null;
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  const value = () => ({dataset, query_id: el('scope').value, method: el('method').value,
    model: el('model').value, top_k: Number(el('k').value), evidence_mode: el('policy').value});
  function render(record) {
    try {
      activeReview = record;
      el('retry').hidden = !record || record.status !== 'failed';
      if (!record) {
        el('output').innerHTML = `<p>No saved model decision for this exact selection yet.
          Choose a previously generated decision above, or open the live assessment service.</p>`;
        return;
      }
      const p = record.payload, r = record.result;
      let text = `<p class="review-meta">${esc(record.status)} · ${esc(record.condition.model)} ·
        ${esc(p.assessment_scope.join(', '))} · ${p.guideline_evidence.length} whole originals supplied
        ${record.seconds == null ? (record.started_at ? ' · ' +
          Math.max(0, Math.floor((Date.now() - Date.parse(record.started_at)) / 1000)) + ' seconds elapsed' : '')
          : ' · ' + record.seconds.toFixed(1) + ' seconds'}</p>`;
      if (record.error) {
        text += `<p class="review-warning">${esc(record.user_message ||
          'The model output failed validation. No fitness decision was accepted. Retry this assessment; the original failed response remains in the audit.')}</p>
          <details><summary>Technical validation details</summary><pre>${esc(record.error)}</pre></details>`;
      }
      if (isPendingReview(record)) text += `<p class="review-warning">${
        record.status === 'queued' ? esc(queueMessage(record)) :
        record.status === 'repairing' ? 'The first response had invalid references. One validation repair is running with the same local model, original note and exact retrieved evidence.' :
        'The local model is assessing the original note and supplied evidence. The decision and explanation will appear here automatically.'}</p>`;
      if (record.recovery_note) text += `<p class="review-meta">${esc(record.recovery_note)}</p>`;
      if (r) {
        text += decisionSummary(r);
        if (r.validation_warnings?.length) text += `<p class="review-warning">${r.validation_warnings.map(esc).join('<br>')}</p>`;
        text += `<p class="review-meta">Selected patient wording and guideline passages are resolved to
          the actual originals by the application. Their clinical support and conclusion require review.</p>`;
        if (r.missing_information?.length) text += '<p><strong>Decisive missing information</strong></p><ul>' +
          r.missing_information.map(x => `<li>${esc(x)}</li>`).join('') + '</ul>';
      }
      text += reviewEvidenceDetails(record, window.fitnessReviewLiveOrigin);
      if (!r && record.raw_response?.message?.content) text += `<details><summary>Unaccepted model response — audit only</summary>
        <pre>${esc(record.raw_response.message.content)}</pre></details>`;
      el('output').innerHTML = text;
    } catch (error) {
      el('output').innerHTML = `<p class="review-warning">Display error · ${esc(error.message)}.
        The assessment record is retained. Refresh this page to load the latest interface.</p>
        <p>Record ${esc(record?.id)} · ${esc(record?.status)}</p>`;
    }
  }
  async function api(path, body) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 30000);
    try {
      const response = await fetch(path, {cache: 'no-store', signal: controller.signal,
        ...(body ? {method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify(body)} : {})});
      return await readJsonResponse(response);
    } finally { clearTimeout(timeout); }
  }
  async function assess(retryId = null, resumeId = null) {
    const seq = ++revision, condition = value();
    const saved = savedReview(cached, condition);
    render(saved);
    if (!connected) { el('live').click(); return; }
    if (!installedModels.includes(condition.model)) {
      el('connection').textContent = 'The selected model is not installed. Reconnect after download or select an installed model.';
      return;
    }
    el('run').disabled = true;
    try {
      let record = resumeId ? await api('/api/reviews/' + resumeId) :
        typeof retryId === 'string' ? await api('/api/reviews/' + retryId + '/retry', {}) :
        await api('/api/reviews', condition);
      let connectionFailures = 0;
      el('connection').textContent = 'Local review service connected.';
      while (seq === revision) {
        const prior = cached.findIndex(r => r.id === record.id);
        if (prior >= 0) cached[prior] = record; else cached.push(record);
        render(record);
        if (!isPendingReview(record)) {
          savedOptions();
          break;
        }
        await sleep(1800);
        if (seq !== revision) break;
        try {
          record = await api('/api/reviews/' + record.id);
          connectionFailures = 0;
          el('connection').textContent = 'Local review service connected.';
        } catch (error) {
          connectionFailures += 1;
          el('connection').textContent = 'Connection interrupted. Reconnecting (' + connectionFailures +
            '/5). The last displayed status may be out of date.';
          if (connectionFailures >= 5) throw error;
        }
      }
    } catch (error) {
      if (seq === revision) {
        render(savedReview(cached, condition));
        el('connection').textContent = error.message + ' Saved model decisions remain available.';
      }
    } finally {
      if (seq === revision) el('run').disabled = false;
    }
  }
  function changed() {
    el('k').disabled = el('policy').value === pairedMode;
    if (el('k').disabled) el('k').value = '10';
    ++revision;
    el('run').disabled = false;
    clearTimeout(timer);
    render(savedReview(cached, value()));
    el('live').href = liveReviewURL(dataset, value(), window.fitnessReviewLiveOrigin);
    el('saved').value = savedReview(cached, value())?.id || '';
    if (el('auto').checked && connected) timer = setTimeout(assess, 500);
  }
  function sync() {
    if (applying) return;
    const cid = document.getElementById('case')?.value;
    const module = document.getElementById('module')?.value;
    const scopes = data.queries.filter(q => q.case_id === cid);
    const q = scopes.find(q => q.module === module) || scopes[0];
    if (q) el('scope').value = scopes.length > 1 && (!module || module === 'all') ? 'CASE:' + cid : q.query_id;
    const method = document.getElementById('method')?.value;
    if (method && labels[method]) el('method').value = method;
    const limit = document.getElementById('limit')?.value;
    if (limit) el('k').value = limit;
    changed();
  }
  ['scope', 'method', 'k', 'model', 'policy'].forEach(id => el(id).addEventListener('change', changed));
  ['case', 'method', 'module', 'limit'].forEach(id => document.getElementById(id)?.addEventListener('change', sync));
  el('run').addEventListener('click', assess);
  el('retry').addEventListener('click', () => {
    if (activeReview?.status === 'failed') assess(activeReview.id);
  });
  el('all').addEventListener('click', async () => {
    if (!connected) { el('live').click(); return; }
    if (!installedModels.includes(value().model)) {
      el('connection').textContent = 'Select an installed model before queuing assessments.';
      return;
    }
    el('all').disabled = true;
    try {
      for (const method of Object.keys(labels)) {
        await api('/api/reviews?priority=batch', {...value(), method});
      }
      el('connection').textContent = 'All methods queued for this exact case/module, Top K, model and evidence policy. Calls run one at a time.';
      await assess();
    } catch (error) { el('connection').textContent = error.message; }
    finally { el('all').disabled = false; }
  });
  function savedOptions() {
    el('saved').innerHTML = '<option value="">Select a saved decision and explanation</option>' +
      cached.filter(r => r.condition.dataset === dataset && r.result).map(r =>
        `<option value="${esc(r.id)}">${esc(r.case_id + ' / ' + r.module + ' · ' +
          (labels[r.condition.method] || r.condition.method) + ' · Top ' + r.condition.top_k +
          ' · ' + r.condition.model)}</option>`).join('');
  }
  function selectCondition(condition) {
    if (!condition || condition.dataset !== dataset) return;
    applying = true;
    const q = data.queries.find(q => q.query_id === condition.query_id);
    const cid = q?.case_id || condition.query_id.replace(/^CASE:/, '');
    const mainCase = document.getElementById('case');
    if (mainCase) { mainCase.value = cid; mainCase.dispatchEvent(new Event('change')); }
    const mainMethod = document.getElementById('method');
    if (mainMethod) {
      mainMethod.value = condition.method.split('__')[0];
      mainMethod.dispatchEvent(new Event('change'));
    }
    const mainModule = document.getElementById('module');
    const requestedModule = q?.module || 'all';
    if (mainModule && [...mainModule.options].some(o => o.value === requestedModule)) {
      mainModule.value = requestedModule;
      mainModule.dispatchEvent(new Event('change'));
    }
    const mainLimit = document.getElementById('limit');
    if (mainLimit) { mainLimit.value = condition.top_k; mainLimit.dispatchEvent(new Event('change')); }
    for (const [id, key] of [['scope', 'query_id'], ['method', 'method'], ['k', 'top_k'],
      ['model', 'model'], ['policy', 'evidence_mode']]) el(id).value = condition[key];
    applying = false;
    changed();
  }
  el('saved').addEventListener('change', () => {
    const saved = cached.find(r => r.id === el('saved').value);
    if (saved) selectCondition(saved.condition);
  });
  savedOptions();
  sync();
  const search = new URLSearchParams(location.search);
  if (search.has('query_id')) selectCondition({dataset,
    query_id: search.get('query_id'), method: search.get('method') || el('method').value,
    top_k: Number(search.get('top_k') || 10), model: search.get('model') || el('model').value,
    evidence_mode: search.get('evidence_mode') || pairedMode});
  async function connect() {
    el('connection').textContent = 'Connecting to the local assessment service…';
    try {
      const result = await api('/api/review-models');
      if (result.service !== 'occupational-fitness-evidence-review') {
        throw new Error('This preview does not provide the model review API. Open the live assessment link.');
      }
      connected = true;
      const selectedModel = el('model').value;
      installedModels = result.models;
      el('model').innerHTML = modelNames.map(m => `<option value="${esc(m)}"${
        installedModels.includes(m) ? '' : ' disabled'}>${esc(m)}${
        installedModels.includes(m) ? '' : ' (not installed)'}</option>`).join('');
      el('model').value = modelNames.includes(selectedModel) ? selectedModel : modelNames[0];
      el('run').textContent = 'Assess selected evidence';
      el('connection').textContent = result.models.includes(modelNames[0])
        ? 'Local Ollama connected.'
        : 'Local Ollama connected. The preferred Qwen 27B model is not installed; choose an available model.';
      changed();
      const pending = savedReview(cached, value());
      if (isPendingReview(pending)) assess(null, pending.id);
    } catch (error) {
      connected = false;
      el('run').textContent = 'Open live assessment';
      el('connection').textContent = error.message + ' Saved decisions and explanations can still be viewed above.';
      render(savedReview(cached, value()));
    }
  }
  el('reconnect').addEventListener('click', connect);
  if (location.protocol === 'file:') {
    el('connection').textContent = 'Offline snapshot: saved model reviews are available. For new local-model calls, run scripts/start_retrieval_review.ps1 and open http://127.0.0.1:8781/';
    el('run').textContent = 'Open live assessment';
  } else {
    connect();
  }
})();
