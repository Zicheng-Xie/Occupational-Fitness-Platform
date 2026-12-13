/* Regression tests for the static-preview failure and visible model commentary. */
const test = require('node:test');
const assert = require('node:assert/strict');
const client = require('../src/occupational_fitness_rag/web/static/retrieval_judgment.js');

test('file-server ENOENT is explained without a JSON syntax error', async () => {
  const response = new Response("Error: ENOENT: no such file or directory, open '/api/review-models'", {status: 404});
  await assert.rejects(client.readJsonResponse(response), error =>
    error.code === 'wrong_service' && error.message.includes('live assessment service') &&
    !error.message.includes('Unexpected token'));
});

test('a valid review response retains the actual model explanation', async () => {
  const result = await client.readJsonResponse(new Response(JSON.stringify({result: {
    fitness: 'undetermined', outcome: 'insufficient_information',
    explanation: 'The original evidence requires a completed investigation.'
  }})));
  const html = client.decisionSummary(result.result);
  assert.match(html, /Model decision/);
  assert.match(html, /Model explanation/);
  assert.match(html, /The original evidence requires a completed investigation\./);
});

test('live link keeps the exact screenshot condition when opened from a preview', () => {
  const condition = {dataset: 'refinement', query_id: 'BLACKOUT-QUERY', method: 'hybrid',
    top_k: 10, model: 'llama3:8b', evidence_mode: 'strict_topk'};
  const url = new URL(client.liveReviewURL('refinement', condition));
  assert.equal(url.origin, 'http://127.0.0.1:8781');
  for (const [key, value] of Object.entries(condition)) assert.equal(url.searchParams.get(key), String(value));
});

test('a different Top K or model cannot be substituted for a saved review', () => {
  const condition = {dataset: 'refinement', query_id: 'Q', method: 'hybrid', top_k: 10,
    model: 'llama3:8b', evidence_mode: 'strict_topk'};
  const records = [{condition: {...condition, top_k: 5}, result: {explanation: 'Wrong K'}},
    {condition, result: {explanation: 'Actual Top 10 review'}}];
  assert.equal(client.savedReview(records, condition).result.explanation, 'Actual Top 10 review');
  assert.equal(client.savedReview(records, {...condition, model: 'other-model'}), undefined);
});

test('model HTML is rendered as text', () => {
  const html = client.decisionSummary({fitness: 'no', outcome: 'temporarily_unfit',
    explanation: '<script>malicious()</script>'});
  assert.ok(!html.includes('<script>'));
  assert.match(html, /&lt;script&gt;/);
});

test('polling continues while a single validation repair is running', () => {
  assert.equal(client.isPendingReview({status: 'repairing'}), true);
  assert.equal(client.isPendingReview({status: 'failed'}), false);
  assert.equal(client.isPendingReview({status: 'completed'}), false);
});

test('a successful retry replaces the failed result for the same condition', () => {
  const condition = {query_id: 'Q', top_k: 10};
  const records = [{id: 'failed', condition, status: 'failed'},
    {id: 'retried', condition, status: 'completed', result: {explanation: 'Actual repaired response'}}];
  assert.equal(client.savedReview(records, condition).id, 'retried');
});

test('all four panels link only supplied originals and retain the exact check', () => {
  const source = (id, slot, section) => ({source_id: id, source_slot: slot, section,
    pdf_page: slot + 10, role: 'retrieved_topk', source_text: 'Original ' + id});
  const record = {id: 'a'.repeat(64), payload: {nurse_note: 'Original nurse note.',
    guideline_evidence: [source('A', 1, '1.2'), source('B', 2, '2.3')],
    cross_reference_audit: [{from_source_id: 'A', section: '2.3',
      status: 'not_fully_supplied', available_target_ids: ['B', 'NOT_SUPPLIED'],
      missing_target_ids: ['NOT_SUPPLIED']}]}, result: {checks: [{source_id: 'A', source_slot: 1,
      finding: 'information_missing', applicability: 'unresolved', comment: 'Pending review',
      patient_quote: 'Original nurse note.', guideline_quote: 'Original A'}]}};
  const html = client.reviewEvidenceDetails(record);
  assert.equal((html.match(/<summary>/g) || []).length, 4);
  assert.match(html, /evidence\/1\?check=1/);
  assert.match(html, /evidence\/1\?reference=2.3/);
  assert.match(html, /Supplied target passages/);
  assert.match(html, /evidence\/2/);
  assert.match(html, /Not supplied: NOT_SUPPLIED/);
  assert.ok(!html.includes('evidence/3'));
  const reproduced = html.split('Reproducibility record')[1];
  assert.match(reproduced, /evidence\/1/);
  assert.ok(!reproduced.includes('evidence/2'));
});

test('an unsupplied or forged source never receives a PDF link', () => {
  const record = {id: 'a'.repeat(64), payload: {guideline_evidence: []}};
  const html = client.evidenceLink(record, {source_id: 'FORGED', source_slot: 1}, '<script>bad</script>');
  assert.ok(!html.includes('<a'));
  assert.match(html, /&lt;script&gt;/);
});

test('paired review distinguishes missing evidence from a restriction and displays exact clause provenance', () => {
  const source = {source_id: 'A', source_slot: 1, section: '10.3', pdf_page: 220,
    role: 'retrieved_topk', source_text: 'Original guideline text.'};
  const result = {fitness: 'no', outcome: 'insufficient_information', explanation: 'A current value is missing.',
    checks: [{source_id: 'A', finding: 'information_missing', applicability: 'unresolved',
      comment: 'The result has not been documented.', patient_sentence: 1, guideline_clause: 2,
      guideline_pathway: 'unconditional', patient_quote: 'The result is pending.',
      guideline_quote: 'Original guideline text.'}]};
  const record = {id: 'a'.repeat(64), result, payload: {nurse_note: 'The result is pending.',
    patient_sentences: [{sentence: 1, text: 'The result is pending.', candidate_source_slots: [1, 2]}],
    guideline_evidence: [source], cross_reference_audit: []}};
  const summary = client.decisionSummary(result);
  assert.match(summary, /No — do not clear on current evidence/);
  assert.match(summary, /Required evidence is missing/);
  const details = client.reviewEvidenceDetails(record);
  assert.match(details, /excerpt #2 · unconditional pathway/);
  assert.match(details, /Case sentences and candidate Top 10 PDF passages/);
  assert.match(details, /Rank pairs are navigation aids/);
  assert.match(details, /evidence\/1\?check=1/);
});

test('older or partial saved records do not stop rendering or polling', () => {
  const record = {id: 'a'.repeat(64), payload: {nurse_note: 'Original.',
    guideline_evidence: [], patient_sentences: [{sentence: 1, text: 'Original.'}]},
    result: {fitness: 'no', outcome: 'insufficient_information', explanation: 'A measurement is missing.'}};
  assert.match(client.reviewEvidenceDetails(record), /All ten originals remain available/);
  assert.equal(client.isPendingReview({status: 'queued'}), true);
});

test('queue message shows the waiting duration and the model ahead', () => {
  const record = {id: 'selected', status: 'queued', submitted_at: '2026-11-11T15:00:00Z',
    queue_position: 3, queue_size: 8,
    active_review: {id: 'active', case_id: 'CASE-A', condition: {model: 'qwen-27b'}}};
  const message = client.queueMessage(record, Date.parse('2026-11-11T15:10:00Z'));
  assert.match(message, /10m 0s/);
  assert.match(message, /queue position 3 of 8/);
  assert.match(message, /CASE-A \/ qwen-27b/);
});
