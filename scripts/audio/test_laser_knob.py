"""Self-check for the laser audio modes: python scripts/audio/test_laser_knob.py"""
import numpy as np

from render_chart import knob_owner, knob_position

for mirror, expected in ((False, (0.25, 0.75, 0.0)), (True, (0.75, 0.25, 0.0))):
    assert tuple(knob_position(0.25, mirror, mode) for mode in (0, 1, 2)) == expected

left = np.array([5, 5, 5, 0, 0], np.float32)
right = np.array([5, 0, 5, 5, 0], np.float32)
# Ties before the first difference take that difference's owner; later ties keep the last owner.
assert knob_owner(left, right).tolist() == [True, True, True, False, False]
assert knob_owner(np.zeros(3, np.float32), np.zeros(3, np.float32)).all()
print("ok")
