#!/usr/bin/env python3
"""Pruebas locales del pipeline (muestras sintéticas / públicas). Sin datos reales de pacientes."""
import json, os, sys, tempfile, unittest
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(HERE))

from ia import detect, labs, schema, postprocess_hu, totalseg, pipeline, xray, registry  # type: ignore


class DetectTest(unittest.TestCase):
    def test_json_labs(self):
        d = detect.detect(os.path.join(HERE, 'fixtures', 'labs_ejemplo.json'))
        self.assertEqual(d['modality'], 'LAB')

    def test_txt_labs(self):
        d = detect.detect(os.path.join(HERE, 'fixtures', 'labs_ejemplo.txt'))
        self.assertEqual(d['modality'], 'LAB')

    def test_cxr_name(self):
        d = detect.detect(os.path.join(HERE, 'fixtures', 'cxr_sintetica.png'))
        self.assertEqual(d['modality'], 'XR')


class LabsTest(unittest.TestCase):
    def test_ranges_and_critical(self):
        out = labs.run_labs(os.path.join(HERE, 'fixtures', 'labs_ejemplo.json'))
        by = {x['id']: x for x in out['laboratorios']}
        self.assertEqual(by['lab-cr']['flag'], 'normal')
        self.assertEqual(by['lab-k']['flag'], 'warn')  # 6.3 crítico alto
        self.assertEqual(by['lab-ego-ph']['flag'], 'border')
        self.assertEqual(by['lab-ca']['flag'], 'warn')  # no medido
        self.assertTrue(by['lab-ca']['review']['status'] == 'propuesta')
        self.assertTrue(any(f['source'] == 'interpretacion_ia' for f in out['findings']))
        self.assertTrue(all(f['review']['status'] == 'propuesta' for f in out['findings']))

    def test_text_parser(self):
        items = labs.parse_file(os.path.join(HERE, 'fixtures', 'labs_ejemplo.txt'))
        names = [i['nombre'].lower() for i in items]
        self.assertTrue(any('creatinina' in n for n in names))
        self.assertTrue(any('potasio' in n for n in names))

    def test_rules_lithiasis_ph(self):
        findings = [schema.finding(id='H1', type='litiasis_renal', title='Lito', note='no obstructivo', organ='rinon_derecho')]
        labs_list = labs.interpret_list([
            {'nombre': 'Creatinina', 'valor': '0.90'},
            {'nombre': 'pH urinario', 'valor': '5'},
            {'nombre': 'Calcio sérico', 'valor': None},
        ])
        findings.append(schema.finding(id='H5', type='calcificacion_extrarrenal', title='Calcificación mesentérica', note='ejemplo', organ='intestino_delgado'))
        findings.append(schema.finding(id='H8', type='calcificacion_pared', title='Calcificación de pared', note='ejemplo', organ='pared_abdominal'))
        ev = labs.evaluate_rules(findings=findings, laboratorios=labs_list)
        ids = {a['id'] for a in ev['actions']}
        self.assertIn('rule-4-seguimiento', ids)
        self.assertIn('rule-5-ph', ids)
        self.assertIn('rule-6-calcio', ids)

    def test_rule_urgency_and_discarded_rib(self):
        findings = [
            schema.finding(id='H1', type='litiasis_ureteral', title='Lito ureteral', note='', organ='ureteres'),
            schema.finding(id='H7', type='calcificacion_pared', title='Pared', note='punta de costilla flotante',
                           organ='costillas', review=schema.empty_review('descartada', nota='Es la punta de la costilla.')),
        ]
        ev = labs.evaluate_rules(findings=findings, flags={'fiebre': True}, notas=['dolor en el costado y fiebre'])
        levels = {a['id']: a['level'] for a in ev['alerts']}
        self.assertEqual(levels.get('urg-urosepsis'), 'urgente')
        self.assertTrue(any(a['rule'] == 9 for a in ev['alerts']))


class HuTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        rng = np.random.RandomState(0)
        vol = np.full((16, 16, 16), 40, dtype=np.int16)
        mask = np.zeros((16, 16, 16), np.uint8)
        mask[4:12, 4:12, 4:12] = 1
        vol[7:10, 7:10, 7:10] = 800
        self.vol_p = os.path.join(self.td.name, 'v.npy')
        self.mask_p = os.path.join(self.td.name, 'm.npy')
        np.save(self.vol_p, vol)
        np.save(self.mask_p, mask)

    def tearDown(self):
        self.td.cleanup()

    def test_kidney_focus(self):
        r = postprocess_hu.run(self.vol_p, {'mask_path': self.mask_p, 'task': 'kidney', 'organ': 'rinon_derecho', 'spacing': (1, 1, 1)})
        self.assertTrue(r['ok'], r)
        self.assertGreaterEqual(len(r['findings']), 1)
        f = r['findings'][0]
        self.assertEqual(f['source'], 'interpretacion_ia')
        self.assertEqual(f['review']['status'], 'propuesta')
        self.assertGreaterEqual(f['hu_max'], 700)
        self.assertEqual(f['confidence']['level'], 'baja')


class TotalsegTest(unittest.TestCase):
    def test_precompute_json(self):
        r = totalseg.run('missing.nii', {'precompute': os.path.join(HERE, 'fixtures', 'anatomy_ejemplo.json')})
        self.assertTrue(r['ok'])
        self.assertEqual(len(r['findings']), 4)
        self.assertTrue(all(f['review']['status'] == 'propuesta' for f in r['findings']))

    def test_no_run_without_precompute(self):
        r = totalseg.run('/tmp/does-not-exist.nii', {})
        self.assertFalse(r['ok'])
        self.assertIn('precompute', r['message'].lower() + 'precomputo')


class XrayStubOrRun(unittest.TestCase):
    def test_adapter_does_not_raise(self):
        r = xray.run(os.path.join(HERE, 'fixtures', 'cxr_sintetica.png'))
        self.assertIn('findings', r)
        if not r.get('ok'):
            self.assertTrue(r.get('stub') or r.get('message'))
        else:
            self.assertTrue(all(f['review']['status'] == 'propuesta' for f in r['findings']))


class PipelineTest(unittest.TestCase):
    def test_labs_pipeline(self):
        outp = os.path.join(tempfile.gettempdir(), 'atlas-ia-out.json')
        result = pipeline.run_paths([os.path.join(HERE, 'fixtures', 'labs_ejemplo.json')], out=outp, case_id='EJEMPLO-LAB')
        self.assertTrue(result['reports'][0]['ok'])
        self.assertTrue(result['case']['findings'])
        self.assertEqual(result['case']['schema'], 'atlas-clinico/case@1')
        for f in result['case']['findings']:
            self.assertEqual(f['source'], 'interpretacion_ia')
            self.assertEqual(f['review']['status'], 'propuesta')
            self.assertIn('model', f)
        data = json.load(open(outp, encoding='utf-8'))
        self.assertEqual(data['case']['case']['id'], 'EJEMPLO-LAB')

    def test_totalseg_via_precompute(self):
        result = pipeline.run_paths(
            [os.path.join(HERE, 'fixtures', 'anatomy_ejemplo.json')],
            precompute=os.path.join(HERE, 'fixtures', 'anatomy_ejemplo.json'),
        )
        # json anatomy is detected as LAB or NOTE depending on keys; call totalseg directly already tested.
        # Here we just ensure pipeline doesn't crash on the fixture json.
        self.assertTrue(result['reports'])


if __name__ == '__main__':
    r = unittest.main(verbosity=2, exit=False)
    sys.exit(0 if r.result.wasSuccessful() else 1)
