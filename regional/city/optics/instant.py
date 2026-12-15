"""Image-only supplement to the occupancy total. Never infer motion from a single box."""

def supplement(points,taken,existing,near,far,outer,high,offset):
    keep=[]
    centres=list(existing)
    for key,p in sorted(points,key=lambda x:(-x[1][3],x[0])):
        x,z,width,q,park,trailer,away,side=p
        if key in taken or q<high or park>.65 or trailer>=.72:continue
        if not (near<=z<far and 2.7<=abs(x-offset)<=outer and .85<=width<=7.):continue
        if any(abs(a-x)<1.65 and abs(b-z)<4. for a,b in centres):continue
        keep.append((int(key),int(side)))
        centres.append((x,z))
    return keep

def inventory(tracker,packet,raw,usable):
    indices,points=tracker.points(packet,raw)
    confirmed=[(int(o.index),int(o.sign)) for o in tracker.saved]
    positions=[(o.x,o.z) for o in tracker.saved]
    cfg=tracker.cfg
    extra=supplement(zip(indices,points),{j for j,_ in confirmed},positions,
                     cfg.begin,cfg.end,cfg.outer,cfg.high,packet.camera.offset) if usable else []
    return dict(raw=raw[:,:4].copy(),confirmed=confirmed,extra=extra,usable=int(usable))
