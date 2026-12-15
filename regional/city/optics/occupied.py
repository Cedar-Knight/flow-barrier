"""Causal persistence check for weak, stationary detections in a 2+2 median view.

No vehicle identifiers, expected traffic or camera index are used. The auxiliary
measure is an occupancy observation only. It cannot add a line crossing. A
relocated camera must collect a fresh window before using this correction.
"""
from collections import deque
from tracking import Monitor,Observation

class QueueMonitor(Monitor):
    def __init__(self,settings):
        super().__init__(settings)
        self.weak=deque(maxlen=5)
        self.offset=None

    def sample(self,packet,detections):
        row=super().sample(packet,detections)
        now=packet.time
        if (self.offset!=packet.camera.offset or self.weak and
            now-self.weak[-1][0]>self.cfg.max_gap):
            self.weak.clear()
        self.offset=packet.camera.offset
        if not len(detections):
            self.weak.clear()
            return row
        keys,points=self.points(packet,detections)
        # The pinhole estimate is a tyre / road contact point. Suppress
        # duplicate boxes, limit the persistence test to the travel bands.
        candidates=[]
        for key,point in zip(keys,points):
            x,z,width,q,park,trailer,away,side=point
            if not 2.7<=abs(x-self.offset)<=self.cfg.outer:continue
            if not self.cfg.begin<=z<self.cfg.end or trailer>=.72 or park>.65:continue
            if not .85<=width<=7.:continue
            candidates.append((int(key),float(x),float(z),int(side),float(q)))
        self.weak.append((now,candidates))
        if len(self.weak)<5 or now-self.weak[0][0]<24:return row
        taken={item.index for item in row.objects}
        for key,x,z,side,confidence in sorted(candidates,key=lambda it:-it[4]):
            if key in taken:continue
            if any(abs(obj.x-x)<1.65 and abs(obj.z-z)<4 for obj in row.objects):continue
            histories=[any(s==side and abs(x-u)<=.75 and abs(z-v)<=1.05
                           for k,u,v,s,q in frame) for t,frame in self.weak]
            if sum(histories)<4:continue
            # Keep the key local and negative to prevent confusion with
            # persistent tracking IDs. No synthetic line or speed event.
            row.objects.append(Observation(-key-1,key,x,z,0.,side,True,confidence))
        return row
