"""The curb diagnostic must remain identifiable when comparing similar runs."""
import unittest
import recompute


class StreetSettings(unittest.TestCase):
    def setUp(self):
        root=recompute.E/'street/railF4'
        self.record=recompute.read(root/'account.json')
        self.inputs=recompute.read(root/'audit.json')['files']

    def test_which_run_blocked_departures(self):
        root=recompute.E/'street'
        names=[]
        for row in recompute.table(root/'attempts.csv'):
            folder=root/row['run']
            record=recompute.read(folder/'account.json')
            inputs=recompute.read(folder/'audit.json')['files']
            recompute.check_street_settings(record,inputs)
            self.assertEqual(int(row['departure_gate']),record['departure_gate'])
            if record['departure_gate']:names.append(record['run'])
        self.assertEqual(names,['railF4'])

    def test_rejects_incorrect_switches(self):
        for key in ('lane_refresh','turn_limit','west_inlet','rail','end_guard',
                    'arrival_gate','departure_gate','film','channel','curb_freeze'):
            with self.subTest(key=key):
                bad={**self.record,key:1-self.record[key]}
                with self.assertRaisesRegex(ValueError,key):
                    recompute.check_street_settings(bad,self.inputs)

    def test_rejects_absent_departure_evidence(self):
        for key in ('departures.csv','departures-stopped.csv'):
            with self.subTest(key=key):
                missing=dict(self.inputs)
                del missing[key]
                with self.assertRaisesRegex(ValueError,'departure record'):
                    recompute.check_street_settings(self.record,missing)
