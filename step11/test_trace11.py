"""Regression tests against archived data. Use python -B -m unittest step11.test_trace11."""
import csv
import gzip
import json
import unittest

from step11 import trace11 as tr


class TestTrace11(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lock = tr.read(tr.ROOT/'centralized.lock.json')
        with (tr.BASE/'report/runs.csv').open(encoding='utf-8-sig') as f:
            cls.rows = {int(x['job_id']): x for x in csv.DictReader(f)}

    def replay(self, job):
        directory = tr.BASE/'replays' if job in (27,30) else tr.DEFAULT/'raw'
        with gzip.open(directory/f'replay-{job:04d}.json.gz','rt') as file:
            return json.load(file)

    def test_empty_command_is_delivery_but_not_a_move(self):
        data = self.replay(30)
        summary, ticks, batches, _, obs = tr.extract(30,self.rows[30],data,self.lock)
        self.assertEqual(tr.n2_check(self.rows[30],obs)['complete_at'],'171')
        self.assertEqual(len(batches),1)
        self.assertEqual(ticks[171]['applied_id'],1)
        self.assertEqual(ticks[171]['state_tick'],172)
        self.assertEqual(summary['with_move_or_service'],0)

    def test_n2_reconstruction(self):
        audit = [tr.n2_check(r) for r in self.rows.values()
                 if r['network']=='N2' and r['method']=='C9A-net' and r['branch']=='B']
        self.assertEqual(len(audit),36)
        self.assertEqual(sum(r['ticks'] for r in audit),5570)
        self.assertEqual({r['job_id'] for r in audit if r['complete_batches']},{'30','54'})
        with self.assertRaisesRegex(ValueError,'packet audit'):
            tr.n2_check(dict(self.rows[30],packets_delivered='123'))

    def test_delayed_delivery_and_depletion(self):
        data = self.replay(33)
        report, _, batches, battery, _ = tr.extract(33,self.rows[33],data,self.lock)
        self.assertEqual([b['applied'] for b in batches],list(range(6,200,7))+[None])
        self.assertEqual(report['complete'],197)
        self.assertEqual(report['dead_id'],'vehicle_4')
        self.assertEqual(battery[-2]['battery'],.09)
        self.assertEqual(battery[-1]['battery'],0)
        self.assertEqual(sum(x['moved'] for x in battery),16)

    def test_wrong_command_rejected(self):
        data = self.replay(27)
        data['frames'][0]['applied']['logical_tick'] = 2
        with self.assertRaisesRegex(ValueError,'sequence mismatch'):
            tr.extract(27,self.rows[27],data,self.lock)


if __name__=='__main__':
    unittest.main()
