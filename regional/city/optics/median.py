"""A static camera-side prior for divided 2+2 streets with known handedness.

Enable only where the surveyed camera plane is the physical divider. A moving
divider requires the matching extrinsic offset and an independent clearance
interlock. This module never authorises an opening.
"""
def median_sign(track):
    # Speed comes from motion between image observations in ground coordinates.
    # Use it first. The cab classifier is least reliable for occluded queues.
    if track.vz>.14:return 1
    if track.vz<-.14:return -1
    if abs(track.x)>=1.5:return int(track.side)
    if abs(track.away-.5)>.36:return 1 if track.away>.5 else -1
    return int(track.side)
