from test_guard import Temp
from wait_reasons import classify

class Reason(Temp):
    def test_exclusive_main_lane_causes(self):
        initial=dict(available=1,pending=0,unknown=0,reservations=0,physical=0,current=0,parked=0)
        self.assertEqual(classify(initial),'clear_at_poll')
        self.assertEqual(classify(dict(initial,current=1)),'body_only')
        self.assertEqual(classify(dict(initial,reservations=2)),'path_only')
        self.assertEqual(classify(dict(initial,reservations=2,physical=1)),'path_and_body')
        self.assertEqual(classify(dict(initial,reservations=2,physical=1,unknown=1)),'unresolved')
        self.assertEqual(classify(dict(initial,reservations=2,pending=1,available=0)),'signal')
