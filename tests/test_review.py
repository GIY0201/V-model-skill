# SPDX-License-Identifier: MPL-2.0
"""Opt-in review gates on real CLI inputs. Identities below are test fixtures."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

from test_assurance import fixture, evidence
from test_management import SCRIPTS


class Review(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.a = evidence(fixture())
        self.a.facts['example'] = False
        self.a.body = self.a.body.replace('<!-- vmodel:example -->', '')
        self.a.write(self.root)
        self.policy = dict(project=self.a.doc['project'], profiles=[])

    def put(self, name, data):
        (self.root / name).write_text(json.dumps(data), encoding='utf-8')

    def call(self, stage, *options, code=0):
        p = subprocess.run([sys.executable, '-IB', str(SCRIPTS/'review.py'), 'design.md',
                            '--stage', stage, '--facts', 'facts.json', '--json', *options],
                           cwd=self.root, capture_output=True, encoding='utf-8', timeout=10,
                           env=dict(os.environ, VMODEL_HOME=str(self.root/'state')))
        self.assertEqual(p.returncode, code, (p.stderr, p.stdout[:800]))
        d = json.loads(p.stdout)
        if code != 2:
            self.assertEqual(d['gate']['passed'], code == 0)
            self.assertFalse(d['executionAuthorized'])
            self.assertFalse(d['executed'])
        return d

    def test_trace_and_no_overwrite(self):
        before = (self.root/'design.md').read_bytes()
        result = self.call('complete', '--export', 'out')
        out = self.root/'out'
        self.assertEqual(len(result['trace']), len(self.a.doc['items']))
        self.assertIn('V-04', result['trace']['I-01']['tests'])
        self.assertIn('I-01', result['trace']['V-04']['refs'])
        self.assertEqual(json.loads((out/'trace.json').read_text())['basis'], result['basis'])
        for name in ['requirements', 'architecture', 'modules', 'tests', 'risks', 'audit']:
            self.assertTrue((out/(name+'.md')).is_file())
        self.call('complete', '--export', 'out', code=2)
        self.assertEqual(before, (self.root/'design.md').read_bytes())

    def test_example_never_passes_product_gate(self):
        self.a.facts['example'] = True
        self.a.write(self.root)
        self.call('design')
        self.call('complete', code=1)
        self.call('integration', code=1)

    def test_integration_requires_current_results(self):
        self.call('integration')
        del self.a.facts['records']['E-V-04']
        self.a.write(self.root)
        self.call('design')
        self.call('integration', code=1)
        self.call('complete', code=1)

    def test_profiles_need_evidence_for_each_stage(self):
        for profile in ('aerospace','automotive','medical','systems'):
            args = ['--profile',profile]
            report = self.call('design', *args, code=1)
            receipt = dict(basis=report['basis'],reviews={})
            self.assertEqual(len(report['reviews']), 4)
            for row in report['reviews']:
                receipt['reviews'][row['id']] = dict(author='creator', reviewer='second',
                    source='review-31', outcome='accepted', refs=[row['kind']+'-01'])
            self.put('review.json', receipt)
            args += ['--evidence','review.json']
            self.call('complete', *args)
            receipt['reviews'][report['reviews'][-1]['id']]['reviewer'] = 'CREATOR'
            self.put('review.json', receipt)
            self.call('complete', *args, code=1)
            self.call('design', *args)
            receipt['basis'] = '0'*64
            self.put('review.json', receipt)
            self.call('design', *args, code=1)

    def test_profile_cannot_replace_missing_behavior(self):
        del self.a.doc['assurance']
        self.a.facts.pop('checks')
        self.a.write(self.root)
        self.call('design', code=1)
        self.call('complete', code=1)

    def test_task_selection(self):
        self.a.doc['results'].clear()
        self.a.facts['checks'].clear()
        self.a.facts['outputs'].clear()
        self.a.state['evidence'].clear()
        self.a.facts['records'].clear()
        self.a.doc['assurance']['holds'] = {'M-02':'user hold'}
        self.a.write(self.root)
        self.call('implement', '--task','M-01')
        self.call('implement', '--task','M-02',code=1)
        self.call('implement', code=2)
        self.call('complete', '--task','M-01',code=2)

    def test_external_links(self):
        self.policy['links'] = [dict(kind='SysML',external='urn:example:port',id='I-01'),
                                dict(kind='HIL',external='bench-42',id='V-04')]
        self.put('policy.json',self.policy)
        report = self.call('design','--policy','policy.json')
        self.assertEqual(report['trace']['V-04']['external'][0]['kind'],'HIL')
        self.policy['links'][0]['id']='I-old'
        self.put('policy.json',self.policy)
        self.call('design','--policy','policy.json',code=2)

    def test_policy_binding_and_busy_work(self):
        self.policy['profiles'] = ['systems']
        self.put('policy.json', self.policy)
        opts = ['--policy', 'policy.json']
        first = self.call('design', *opts, code=1)
        self.call('design', *opts, '--profile', 'medical', code=2)
        self.put('review.json', dict(basis=first['basis'], reviews={'systems.design': dict(
            author='dev', reviewer='peer', refs=['R-01'], outcome='accepted', source='entry-23')}))
        opts += ['--evidence', 'review.json']
        self.call('design', *opts)
        self.call('integration', *opts, code=1)
        self.a.facts['busy'] = ['M-01']
        self.a.write(self.root)
        self.call('integration', code=1)
        self.a.facts['outputs'].clear()
        self.a.write(self.root)
        changed = self.call('design', *opts, code=1)
        self.assertNotEqual(changed['basis'], first['basis'])
        self.assertEqual(changed['reviews'][0]['status'], 'missing')

    def test_policy_unknown_fields_and_wrong_kind(self):
        for bad in [dict(project='another'), dict(profiles=['systems']*2),
                    dict(profile='medical'),dict(links=[dict(kind='MIL',external='x',id='D-01')])]:
            self.put('policy.json',dict(self.policy, **bad))
            self.call('design','--policy','policy.json',code=2)
        (self.root/'policy.json').write_text('{"profiles":[],"profiles":[]}')
        self.call('design','--policy','policy.json',code=2)

    sample = ('<coverage line-rate="1"><packages><package><classes><class filename="src/core.py">'
              '<lines><line number="1" hits="1" branch="true" condition-coverage="50% (1/2)"/>'
              '<line number="2" hits="0"/></lines></class></classes></package></packages></coverage>')

    def coverage_check(self, xml, code=0, missing=False, **overrides):
        threshold = dict(component='D-01', lines=50, branches=50)
        threshold.update(overrides)
        self.policy['coverage'] = {'src/core.py': threshold}
        self.put('policy.json', self.policy)
        opts = ['--policy', 'policy.json']
        review = self.call('design', *opts)
        if missing:
            return self.call('complete', *opts, code=code)
        (self.root/'report.xml').write_bytes(xml.encode())
        self.put('review.json', dict(basis=review['basis'], coverage=dict(
            run='real-run-1', sha256=hashlib.sha256(xml.encode()).hexdigest())))
        return self.call('complete', *opts, '--evidence', 'review.json', '--coverage', 'report.xml', code=code)

    def test_cobertura_scope_and_raw_counts(self):
        r = self.coverage_check(self.sample)
        self.assertEqual(r['coverage']['files']['src/core.py'],dict(lines=[1,2],branches=[1,2]))
        self.coverage_check(self.sample, missing=True, code=1)
        self.coverage_check(self.sample, code=1, branches=51)
        self.coverage_check(self.sample, code=1, lines=51)
        self.coverage_check(self.sample.replace('src/core.py','backup/src/core.py'), code=1)
        self.coverage_check(self.sample.replace(' branch="true" condition-coverage="50% (1/2)"',''),code=1)

    def test_cobertura_bad_inputs(self):
        node = '<class filename="src/core.py"><lines/></class>'
        for bad in ['<!DOCTYPE coverage>'+self.sample, self.sample[:-2],
                    self.sample.replace('number="2"','number="1"'),
                    self.sample.replace('1/2','2/1'),self.sample.replace('50%', '100%'),
                    self.sample.replace('</classes>',node+'</classes>')]:
            self.coverage_check(bad,code=2)
        for key in ('/abs.py','../x.py','a/./x.py','a//x.py','x\\y'):
            self.policy['coverage'] = {key:dict(component='D-01',lines=100)}
            self.put('policy.json',self.policy)
            self.call('design','--policy','policy.json',code=2)

    def test_cobertura_proof_and_binding(self):
        self.coverage_check(self.sample)
        opts = ['--policy','policy.json','--coverage','report.xml']
        self.call('integration',*opts,code=1)
        opts += ['--evidence','review.json']
        self.call('integration',*opts)
        (self.root/'report.xml').write_bytes(self.sample.encode()+b' ')
        self.call('integration',*opts,code=1)
        self.policy['coverage']['src/core.py']['lines'] = 10
        self.put('policy.json',self.policy)
        self.call('complete',*opts,code=1)

    def test_project_objective_keeps_task_boundary(self):
        self.a.doc['results'].clear()
        self.a.facts['checks'].clear()
        self.a.facts['outputs'].clear()
        self.a.state['evidence'].clear()
        self.a.facts['records'].clear()
        self.a.write(self.root)
        obj = dict(stage='implement', reference='plan-7', question='Boundary checked?',
                   refs=['I-01','D-02'], tasks=['M-02'])
        self.policy['objectives'] = {'joint':obj}
        self.put('policy.json', self.policy)
        opts = ['--policy','policy.json']
        r = self.call('implement','--task','M-01',*opts)
        self.assertFalse(r['reviews'][0]['required'])
        self.assertIn('project.joint',r['trace']['D-02']['reviews'])
        self.assertIn('project.joint · missing',self.call('complete',*opts,code=1)['gate']['reasons'])
        obj['tasks'] = ['M-01']
        self.put('policy.json',self.policy)
        self.call('implement','--task','M-01',*opts,code=1)

    def test_objective_cannot_be_satisfied_by_other_links(self):
        self.policy['objectives'] = dict(edge=dict(stage='complete',reference='trial-7',
            question='Quality measured?', refs=['I-01','V-04']))
        self.put('policy.json',self.policy)
        opts = ['--policy','policy.json']
        r = self.call('complete',*opts,code=1)
        entry = dict(author='a',reviewer='b',source='result-34',outcome='accepted',refs=['V-04'])
        rec = dict(basis=r['basis'], reviews={'project.edge':entry})
        self.put('review.json',rec)
        opts += ['--evidence','review.json']
        self.call('complete',*opts,code=2)
        entry['refs'].append('I-01')
        self.put('review.json',rec)
        self.call('complete',*opts)
        entry['reviewer'] = 'Ａ'
        self.put('review.json',rec)
        self.call('complete',*opts,code=1)

    def test_reports_escape_input_and_explain_holds(self):
        self.policy['profiles'] = ['aerospace']
        self.policy['links'] = [dict(kind='SysML',external='<img src=x> | [link](bad)',id='I-01')]
        self.put('policy.json',self.policy)
        self.call('design','--policy','policy.json','--export','docs',code=1)
        review = (self.root/'docs/audit.md').read_text(encoding='utf-8')
        arch = (self.root/'docs/architecture.md').read_text(encoding='utf-8')
        self.assertIn('설계 보류', review)
        self.assertIn('aerospace.design', review)
        self.assertIn('tests.md#item-',arch)
        self.assertIn('&lt;img',arch)
        self.assertNotIn('<img',arch)
        self.assertNotIn('[link](bad)',arch)
        self.assertIn('기록 당시', (self.root/'docs/tests.md').read_text(encoding='utf-8'))

    def test_repeated_arguments_cannot_change_the_gate(self):
        for pair in (['--stage','complete','--stage','design'],
                     ['--stage','implement','--task','M-02','--task','M-01'],
                     ['--stage','design','--policy','one','--policy','two']):
            p = subprocess.run([sys.executable, '-IB', str(SCRIPTS/'review.py'), 'design.md',
                                *pair],cwd=self.root,capture_output=True,timeout=10)
            self.assertEqual(p.returncode,2)
            self.assertIn('중복 지정',p.stderr.decode())
