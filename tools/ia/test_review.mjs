// Pruebas unitarias de js/review.js (5 estados, historial kind=revision, reglas de descarte).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { createRequire } from 'node:module';

const root = join(dirname(fileURLToPath(import.meta.url)), '../..');
const {
  REVIEW_STATUS, defaultReviewStatus, normalizeCaseReviews, applyReview,
  applyActionReview, reportStatus, reviewCounts, commitReview, commitDocumentReview, isActiveFinding,
  TEXTS, appendAudit,
} = await import(join(root, 'js/review.js'));
const { evaluateRules } = await import(join(root, 'js/ia-rules.js'));
const { ModalityRegistry } = await import(join(root, 'js/ai-hooks.js'));

const ejemplo = JSON.parse(readFileSync(join(root, 'data/case-ejemplo.json'), 'utf8'));

const tests = [];
const test = (name, fn) => { tests.push({ name, fn }); };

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

test('ejemplo genérico: exactamente 2 hallazgos ficticios (quiste hepático, nódulo pulmonar), ambos propuesta', () => {
  const c = normalizeCaseReviews(ejemplo);
  assert.deepEqual(c.findings.map(f => f.id), ['H1', 'H2']);
  assert.ok(/ficticio/i.test(c.findings[0].title) && /ficticio/i.test(c.findings[1].title));
  assert.deepEqual(c.findings.map(f => f.organ), ['higado', 'pulmon_izquierdo']);
  for (const f of c.findings) { assert.equal(f.source, 'interpretacion_ia'); assert.equal(f.review.status, 'propuesta'); assert.equal(defaultReviewStatus(f), 'propuesta'); }
  assert.equal(reportStatus(c.findings), 'preliminar');
  const counts = reviewCounts(c.findings);
  assert.equal(counts.propuesta, 2); assert.equal(counts.descartada || 0, 0);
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

test('reglas: el ejemplo ficticio (sin litiasis) no dispara reglas de litiasis ni de laboratorio', () => {
  const ev = evaluateRules(normalizeCaseReviews(ejemplo));
  const ids = ev.actions.map(a => a.id);
  assert.ok(!ids.includes('rule-4-seguimiento') && !ids.includes('rule-5-ph') && !ids.includes('rule-6-calcio'), ids);
  assert.ok(!ev.alerts.some(a => a.level === 'urgente'));
});

test('reglas: litiasis no obstructiva + pH 5 + calcio no medido (caso sintético mínimo)', () => {
  const caso = normalizeCaseReviews({ findings: [{ id: 'X1', type: 'litiasis_renal', title: 'Litiasis sintética', location: 'Riñón', source: 'interpretacion_ia' }, { id: 'X2', type: 'calcificacion_extrarrenal', title: 'Calcificación sintética A', source: 'interpretacion_ia' }, { id: 'X3', type: 'calcificacion_extrarrenal', title: 'Calcificación sintética B', source: 'interpretacion_ia' }],
    clinical: { laboratorios: [{ id: 'lab-cr', nombre: 'Creatinina', valor: '0.9', unidad: 'mg/dL', rango: { min: 0.7, max: 1.2 }, flag: 'normal' }, { id: 'lab-ego-ph', nombre: 'pH urinario', valor: '5', flag: 'border' }, { id: 'lab-ca', nombre: 'Calcio sérico', valor: null, flag: 'warn' }] } });
  const ids = evaluateRules(caso).actions.map(a => a.id);
  assert.ok(ids.includes('rule-4-seguimiento'), ids);
  assert.ok(ids.includes('rule-5-ph'), ids);
  assert.ok(ids.includes('rule-6-calcio'), ids);
});

test('detección local no sube el archivo', async () => {
  const r = await ModalityRegistry.detect({ name: 'labs.csv', type: 'text/csv' });
  assert.equal(r.modality, 'LAB');
  const dcm = await ModalityRegistry.detect({ name: 'slice.dcm', type: '' });
  assert.equal(dcm.kind, 'dicom');
});

test('solo la ficha informe-* recibe revisión; las demás de interpretacion_ia no', () => {
  const c = normalizeCaseReviews({
    findings: [],
    clinical: { documents: [
      { id: 'resumen', title: 'Resumen', source: 'interpretacion_ia' },
      { id: 'informe-medgemma', title: 'Informe IA (propuesta)', source: 'interpretacion_ia', review: { status: 'propuesta', reviewer: null, fecha: null, nota: null } },
      { id: 'informe-nuevo', title: 'Informe IA', source: 'interpretacion_ia' },
      { id: 'tc', title: 'TC', source: 'interpretacion_ia' },
    ] },
  });
  const byId = Object.fromEntries(c.clinical.documents.map(d => [d.id, d]));
  assert.equal(byId['informe-medgemma'].review.status, 'propuesta');
  assert.equal(byId['informe-nuevo'].review.status, 'propuesta');
  assert.equal(byId['resumen'].review, undefined);
  assert.equal(byId['tc'].review, undefined);
});

test('commitDocumentReview guarda el estado en el historial (fid doc:<id>)', async () => {
  const added = [];
  const doc = { id: 'informe-x', title: 'Informe IA (propuesta)', source: 'interpretacion_ia', review: { status: 'propuesta', reviewer: null, fecha: null, nota: null } };
  const editor = { caseData: { clinical: { documents: [doc] } }, store: { add: async (r) => added.push(r) } };
  const after = await commitDocumentReview(editor, 'informe-x', { status: 'confirmada', reviewer: 'médico' });
  assert.equal(after.review.status, 'confirmada');
  assert.equal(doc.review.status, 'confirmada');
  assert.equal(added[0].fid, 'doc:informe-x');
  assert.equal(added[0].kind, 'revision');
  assert.equal(added[0].after.review.status, 'confirmada');
});

for (const { name, fn } of tests) {
  await fn();
  console.log('PASS', name);
}
console.log('OK test_review.mjs');
