import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from connector import Adapter, Ledger, Refusal, ROOT, TEMPLATE, sha

class MVP(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.base=self.root/'fixtures'
        shutil.copytree(ROOT/'fixtures',self.base)
        self.db=self.root/'sample.sqlite'
        self.adapter=Adapter(self.base)
        self.ledger=Ledger(self.db,self.adapter)

    def draft(self, case='TEST-01'):
        return self.ledger.create('analyst-demo',TEMPLATE,case)[0]

    def test_incomplete_and_manifest(self):
        run=self.draft()
        row=self.ledger.get('analyst-demo',run)
        self.assertEqual(json.loads(row['draft'])['missing'],['PROOF'])
        self.assertTrue(Ledger.verify(row['draft'],row['manifest']))
        with self.assertRaises((ValueError,TypeError)):
            Ledger.verify(row['draft'] + b' ',row['manifest'])

    def test_complete(self):
        row=self.ledger.get('analyst-demo',self.draft('TEST-02'))
        self.assertEqual(json.loads(row['draft'])['missing'],[])

    def test_permissions_and_allowlist(self):
        with self.assertRaises(Refusal): self.ledger.create('viewer-demo',TEMPLATE,'TEST-01')
        with self.assertRaises(Refusal): self.ledger.create('reviewer-demo',TEMPLATE,'TEST-01')
        with self.assertRaises(Refusal): self.ledger.create('analyst-demo',TEMPLATE,'TEST-99')
        with self.assertRaises(Refusal): self.ledger.create('analyst-demo','unknown','TEST-01')
        with self.assertRaises(Refusal): self.ledger.list('viewer-demo')
        with self.assertRaises(Refusal): self.ledger.get('reviewer-demo',self.draft())

    def test_unsafe_path_fails_closed(self):
        for parts in (('..','secrets'),('TEST-01/NAME.txt',),('TEST-01:','NAME.txt')):
            with self.assertRaises(Refusal): self.adapter.path(parts)

    def test_duplicate_and_changed_source_conflict(self):
        run=self.draft()
        old=self.ledger.get('analyst-demo',run)
        self.assertEqual(self.ledger.create('analyst-demo',TEMPLATE,'TEST-01'),(run,False))
        self.assertEqual(len(self.ledger.list('analyst-demo')),1)
        (self.base/'TEST-01'/'NAME.txt').write_text('Synthetic changed source.',encoding='utf-8')
        with self.assertRaisesRegex(Refusal,'Конфликт'): self.draft()
        self.assertEqual(self.ledger.get('analyst-demo',run),old)

    def test_persistent_history_and_separation(self):
        run=self.draft()
        self.ledger.submit('analyst-demo',run)
        reopened=Ledger(self.db,self.adapter)
        row=reopened.get('reviewer-demo',run)
        self.assertEqual(row['state'],'in_review')
        self.assertEqual([x['state'] for x in row['history']],['draft','in_review'])
        proof=sha(row['manifest'])
        with self.assertRaises(Refusal): reopened.review('analyst-demo',run,proof,'review_pass','not independent')
        with self.assertRaises(Refusal): reopened.review('reviewer-demo',run,'0'*64,'review_pass','wrong hash')
        self.assertEqual(reopened.get('reviewer-demo',run)['state'],'in_review')
        reopened.review('reviewer-demo',run,proof,'changes_requested','Test verdict, not acceptance')
        after=Ledger(self.db,self.adapter).get('analyst-demo',run)
        self.assertEqual(after['state'],'changes_requested')
        self.assertEqual(after['history'][-1]['actor'],'reviewer-demo')
        self.assertEqual(json.loads(after['history'][-1]['evidence'])['manifest_sha256'],proof)

    def test_review_pass_is_not_acceptance(self):
        run=self.draft()
        self.ledger.submit('analyst-demo',run)
        row=self.ledger.get('reviewer-demo',run)
        self.ledger.review('reviewer-demo',run,sha(row['manifest']),'review_pass','Synthetic review')
        self.assertEqual(self.ledger.get('analyst-demo',run)['state'],'review_pass')
        with self.assertRaises(Refusal): self.ledger.submit('analyst-demo',run)

    def test_entry_point_returned_state(self):
        out=subprocess.check_output([sys.executable,'-B',str(ROOT/'app.py'),'--demo'],text=True,encoding='utf-8')
        row=json.loads(out)
        self.assertEqual((row['state'],row['missing']),('in_review',['PROOF']))

if __name__ == '__main__': unittest.main()
