# SPDX-License-Identifier: MPL-2.0
"""Exercise the candidate through its public CLIs and temporary project copies."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from test_management import Example, SCRIPTS, core

EXAMPLES = SCRIPTS.parent / 'examples'


class Candidate(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.env = dict(os.environ, VMODEL_HOME=str(self.root / 'local'))
        self.record = Example('handover').write(self.root)

    def call(self, *args, code=0):
        p = subprocess.run([sys.executable, '-IB', *args], cwd=self.root, env=self.env,
                           capture_output=True, encoding='utf-8', timeout=20)
        self.assertEqual(p.returncode, code, p.stderr + p.stdout[:280])
        return p.stdout

    def progress(self, action, *opts, code=0):
        return json.loads(self.call(SCRIPTS / 'progress.py', action, self.record, *opts, code=code))

    def check(self, *opts, code=0, record=None):
        return json.loads(self.call(SCRIPTS / 'check_design.py', record or self.record, '--json', *opts, code=code))

    def test_missing_plan_has_actionable_read_only_diagnosis(self):
        original = self.record.read_bytes()
        result = self.check('--require-assurance','--completion','--save-as','forbidden.md',code=2)
        self.assertIn('행동 검증 계획 필요',result['input_error'])
        self.assertEqual(set(result['missingOwners']),{'G-01','R-01','R-02'})
        self.assertIn('references/assurance.md',result['recovery'])
        self.assertFalse((self.root/'forbidden.md').exists())
        self.assertEqual(original,self.record.read_bytes())
        self.assertTrue(self.check()['matrix'])

    def test_compact_sync_keeps_untouched_text_and_history(self):
        a = Example()
        a.state['tasks']['M-code']['outputs']['api']['watch'] = ['code']
        a.doc['history'] = [{'event':'preserve spacing and escapes'}]
        def compact(obj):
            return json.dumps(obj, ensure_ascii=True, separators=(', ',':'))
        initial = ('\ufeff## 변경 실험\n```vmodel\n'+compact(a.doc)+'\n```\n\n```project-state\n'+
                   compact(a.state)+'\n```\n').replace('\n','\r\n').encode()
        self.record.write_bytes(initial)
        source = self.root / 'code'
        source.write_text('before')
        self.progress('connect','--allow','code','--exclusive')
        source.write_text('after')
        self.assertTrue(self.progress('sync')['saved'])
        result = self.record.read_bytes()
        self.assertIn(compact(a.doc['items']).encode(),result)
        self.assertIn(compact(a.doc['history'][0]).encode(),result)
        self.assertIn(compact(a.state).encode(),result)
        self.assertTrue(result.startswith(b'\xef\xbb\xbf'))
        self.assertNotIn(b'\n',result.replace(b'\r\n',b''))
        updated = core.read_record(self.record)[0]
        self.assertEqual(updated['results']['V-code']['status'],'stale')
        self.assertEqual(updated['history'][-1]['filesChanged'],1)
        self.assertFalse(self.progress('sync')['saved'])
        self.assertEqual(self.record.read_bytes(),result)

    def test_disconnect_only_removes_owned_files(self):
        own, old, user = (self.root/name for name in ('AGENTS.md','CLAUDE.md','GEMINI.md'))
        old.touch()
        args = ['--tool','codex','--tool','claude','--tool','gemini']
        self.progress('connect',*args)
        self.progress('connect',*args)
        user.write_bytes(user.read_bytes()+b'personal\r\n')
        self.progress('disconnect')
        self.assertEqual(old.read_bytes(),b'')
        self.assertEqual(user.read_bytes(),b'personal\r\n')
        self.assertFalse(own.exists())

    def test_preexisting_empty_or_replaced_file_not_deleted(self):
        path = self.root/'AGENTS.md'
        self.progress('connect','--tool','codex')
        other = self.root/'replacement'
        other.write_bytes(path.read_bytes())
        other.replace(path)
        self.progress('disconnect')
        self.assertTrue(path.exists())

    def test_complete_example_replay_live_and_wrong_order(self):
        record = EXAMPLES/'lesson.ko.md'
        facts = EXAMPLES/'lesson.facts.json'
        opts = ['--facts',facts,'--completion','--require-assurance']
        saved = self.check(*opts,record=record)
        self.assertTrue(saved['context']['example'])
        self.assertTrue(saved['completion']['complete'])
        self.assertFalse(saved['verification']['executed'])
        self.assertEqual(saved['completion']['evidenceMode'],'replay')
        for row in saved['assurance']['cases'].values():
            self.assertEqual((row['status'],row['mode']),('verified','replay'))
        adapter = EXAMPLES/'lesson_adapter.py'
        code = EXAMPLES/'lesson.py'
        live = self.check(*opts,'--run-dir','run','--watch',adapter,'--watch',code,
                          '--run',sys.executable,'-IB',adapter,record=record)
        self.assertTrue(live['verification']['passed'])
        self.assertEqual(live['completion']['evidenceMode'],'run')
        self.assertEqual(live['assurance'],saved['assurance'])
        self.assertTrue(all(v['mode']=='run' for v in live['verification']['cases'].values()))
        self.assertEqual(json.loads((self.root/'run/summary.json').read_text()),live['verification'])
        bad = json.loads(facts.read_text())
        sample = bad['checks']['V-order']
        sample['events'].insert(0,'question')
        path = self.root/'bad.json'
        path.write_text(json.dumps(bad))
        rejected = self.check('--facts',path,*opts[2:],code=1,record=record)
        self.assertFalse(rejected['completion']['complete'])
        self.assertEqual(rejected['assurance']['cases']['V-order']['status'],'violation')

    def test_exact_event_replay_rejects_duplicates_and_extra_observations(self):
        record = EXAMPLES/'lesson.ko.md'
        for key, event in [('V-order','question'),('V-empty','noBody'),('V-order','unplanned')]:
            with self.subTest(key=key,event=event):
                facts = json.loads((EXAMPLES/'lesson.facts.json').read_text())
                facts['checks'][key]['events'].append(event)
                path = self.root/'extra.json'
                path.write_text(json.dumps(facts))
                bad = self.check('--facts',path,'--completion','--require-assurance',code=1,record=record)
                self.assertFalse(bad['completion']['complete'])
                self.assertEqual(bad['assurance']['cases'][key]['status'],'violation')

    def test_default_order_allows_repeats_but_exact_cannot_be_silently_relaxed(self):
        from copy import deepcopy
        from test_assurance import fixture, evidence

        a = evidence(fixture())
        a.facts['checks']['V-01']['events'].extend(['other', 'recall'])
        self.assertEqual(a.evaluate(final=True)['assurance']['cases']['V-01']['status'], 'verified')
        stricter = deepcopy(a.doc)
        stricter['assurance']['cases']['V-01']['exact'] = True
        self.assertEqual(core.assurance.weakened(stricter, a.doc), ['V-01'])
        self.assertEqual(core.assurance.weakened(a.doc, stricter), [])
        altered = deepcopy(stricter)
        altered['assurance']['cases']['V-01']['steps'].append('other')
        self.assertEqual(core.assurance.weakened(stricter, altered), ['V-01'])
        a.doc['assurance']['cases']['V-01']['exact'] = 1
        self.assertIn('exact', self.check(record=a.write(self.root), code=2)['input_error'])

    def test_partial_plan_points_to_missing_owner(self):
        from test_assurance import fixture

        a = fixture()
        del a.doc['assurance']['cases']['V-02']
        record = a.write(self.root)
        problem = self.check('--require-assurance', record=record, code=2)
        self.assertIn('R-01', problem['input_error'])
        self.assertIn('references/assurance.md', problem['input_error'])

    def test_false_live_pass_cannot_reuse_saved_success(self):
        import shutil
        folder = self.root / 'demo'
        shutil.copytree(EXAMPLES, folder)
        adapter = folder / 'lesson_adapter.py'
        original = adapter.read_text(encoding='utf8')
        anchor = '    return rows'
        self.assertEqual(original.count(anchor), 1)
        adapter.write_text(original.replace(
            anchor, '    rows["V-order"]["events"].append("question")\n' + anchor),
            encoding='utf8')
        result = self.check(
            '--facts', folder/'lesson.facts.json', '--completion', '--require-assurance',
            '--run-dir', 'repeat', '--watch', adapter, '--watch', folder/'lesson.py',
            '--run', sys.executable, '-IB', adapter, record=folder/'lesson.ko.md', code=1)
        stored = result['assurance']['cases']['V-order']
        current = result['verification']['cases']['V-order']
        self.assertEqual((stored['mode'], stored['status']), ('replay', 'verified'))
        self.assertEqual((current['mode'], current['status']), ('run', 'violation'))
        self.assertFalse(result['verification']['passed'])
        self.assertFalse(result['completion']['complete'])
        self.assertEqual(result['completion']['evidenceMode'], 'run')
        self.assertEqual([json.loads(line) for line in (self.root/'repeat/stdout.log').read_bytes().splitlines()],
                         [json.loads(line) for line in (folder/'lesson.raw.jsonl').read_bytes().splitlines()])

    def test_disconnect_without_file_history_preserves_file(self):
        self.progress('connect', '--tool', 'codex')
        state = next((self.root/'local').glob('*/connection.json'))
        config = json.loads(state.read_bytes())
        del config['createdGuides']
        state.write_text(json.dumps(config))
        self.progress('disconnect')
        old = self.root/'AGENTS.md'
        self.assertEqual(old.read_bytes(), b'')
        self.progress('connect', '--tool', 'codex')
        self.progress('disconnect')
        self.assertEqual(old.read_bytes(), b'')
