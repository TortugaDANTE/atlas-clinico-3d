// Pruebas unitarias de js/review.js (5 estados, historial kind=revision, reglas de descarte).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { createRequire } from 'node:module';

const root = join(dirname(fileURLToPath(import.meta.url)), '../..');
const {
  REVIEW_STATUS, defaultReviewStatus, normalizeCaseReviews, applyReview,
  applyActionReview, reportStatus, reviewCounts, commitReview, isActiveFinding,
  TEXTS, appendAudit,
} = await import(join(root, 'js/review.js'));
const { evaluateRules } = await import(join(root, 'js/ia-rules.js'));
const { ModalityRegistry } = await import(join(root, 'js/ai-hooks.js'));

const ejemplo = JSON.parse(readFileSync(join(root, 'data/case-ejemplo.json'), 'utf8'));

const test = (name, fn) => { fn(); console.log('PASS', name); };

test('cinco estados y textos de interfaz', () => {
  assert.deepEqual(REVIEW_STATUS, ['propuesta', 'pendiente', 'confirmada', 'descartada', 'modificada']);
  assert.ok(TEXTS.disclaimer.includes('no son un diagnóstico'));
  assert.equal(TEXTS.confirmar, 'Confirmar');
  assert.equal(TEXTS.descartar, 'Descartar');
  assert.equal(TEXTS.modificar, 'Modificar');
  assert.equal(TEXTS.pendiente, 'Dejar pendiente');
  assert.ok(TEXTS.alDescartar.includes('obligatorio'));
  assert.ok(TEXTS.urgencia.includes('fiebre'));
});

test('ejemplo genérico: H7 descartada (punta de costilla) con nota y audit; H6 de reporte sin forzar propuesta', () => {
  const c = normalizeCaseReviews(ejemplo);
  const h7 = c.findings.find(f => f.id === 'H7');
  const h6 = c.findings.find(f => f.id === 'H6');
  const h1 = c.findings.find(f => f.id === 'H1');
  assert.equal(h7.review.status, 'descartada');
  assert.ok(/costilla/i.test(h7.review.nota));
  assert.ok(h7.audit.length >= 2);
  assert.equal(h6.source, 'reporte');
  assert.equal(defaultReviewStatus(h6), null);
  assert.equal(h1.review.status, 'propuesta');
  assert.equal(reportStatus(c.findings), 'preliminar');
  assert.equal(isActiveFinding(h7), false);
  const counts = reviewCounts(c.findings);
  assert.equal(counts.descartada, 1);
  assert.ok(counts.propuesta >= 4);
});

test('descartar exige nota; pendiente y confirmada no', () => {
  const f = { id: 'H1', source: 'interpretacion_ia', review: { status: 'propuesta', reviewer: null, fecha: null, nota: null } };
  assert.throws(() => applyReview(f, { status: 'descartada' }));
  const d = applyReview(f, { status: 'descartada', nota: 'Punta de costilla.', reviewer: 'dra' });
  assert.equal(d.review.status, 'descartada');
  assert.equal(d.review.nota, 'Punta de costilla.');
  assert.ok(d.audit.at(-1).a === 'descartada');
  const p = applyReview(f, { status: 'pendiente' });
  assert.equal(p.review.status, 'pendiente');
  const ok = applyReview(f, { status: 'confirmada', reviewer: 'dra' });
  assert.equal(ok.review.status, 'confirmada');
  assert.equal(reportStatus([ok, { id: 'H6', source: 'reporte' }]), 'revisado');
});

test('acciones sugeridas tienen su propia revisión', () => {
  const f = {
    id: 'H3', source: 'interpretacion_ia',
    suggested_actions: [{ id: 'H3-A1', kind: 'lab', text: 'Estudio metabólico', review: { status: 'propuesta', reviewer: null, fecha: null, nota: null } }],
  };
  const out = applyActionReview(f, 'H3-A1', { status: 'confirmada', reviewer: 'dra' });
  assert.equal(out.suggested_actions[0].review.status, 'confirmada');
  assert.throws(() => applyActionReview(f, 'H3-A1', { status: 'descartada' }));
});

test('commitReview escribe kind revision en el store', async () => {
  const added = [];
  const finding = { id: 'H1', source: 'interpretacion_ia', review: { status: 'propuesta', reviewer: null, fecha: null, nota: null } };
  const editor = {
    viewer: { findings: [finding], updateFinding(id, patch) { Object.assign(finding, patch); } },
    store: { add: async rec => { added.push(rec); return rec; } },
    onChange() {},
  };
  const out = await commitReview(editor, 'H1', { status: 'confirmada', reviewer: 'médico tratante' });
  assert.equal(out.review.status, 'confirmada');
  assert.equal(finding.review.status, 'confirmada');
  assert.equal(added[0].kind, 'revision');
  assert.equal(added[0].after.review.status, 'confirmada');
});

test('reglas: litiasis no obstructiva + pH 5 + calcio no medido (ejemplo)', () => {
  const ev = evaluateRules(normalizeCaseReviews(ejemplo));
  const ids = ev.actions.map(a => a.id);
  assert.ok(ids.includes('rule-4-seguimiento'), ids);
  assert.ok(ids.includes('rule-5-ph'), ids);
  assert.ok(ids.includes('rule-6-calcio'), ids);
  assert.ok(ev.alerts.some(a => a.rule === 9));
});

test('detección local no sube el archivo', async () => {
  const r = await ModalityRegistry.detect({ name: 'labs.csv', type: 'text/csv' });
  assert.equal(r.modality, 'LAB');
  const dcm = await ModalityRegistry.detect({ name: 'slice.dcm', type: '' });
  assert.equal(dcm.kind, 'dicom');
});

console.log('OK test_review.mjs');
