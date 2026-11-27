"""Deterministic stall evidence: local visual change plus action repetition."""
import io
import numpy as np
from PIL import Image


class StallEvidence:
    def __init__(self):
        self.previous = None
        self.quiet = 0

    def observe(self, png, history):
        frame = np.asarray(Image.open(io.BytesIO(png)).convert('L').resize((480, 270)), dtype=np.int16)
        if self.previous is None:
            self.previous = frame
            return None
        # Whole-screen fractions miss small text-field edits. Compare local tiles;
        # tolerate isolated antialiasing/cursor pixels without ignoring an edited field.
        diff = np.abs(frame - self.previous) > 16
        tiles = diff.reshape(10, 27, 20, 24).mean(axis=(1, 3))
        changed = bool(tiles.max() >= 0.01)
        self.previous = frame
        self.quiet = 0 if changed else self.quiet + 1
        actions = [h.split(': ', 1)[-1] for h in history]
        repeated = len(actions) >= 3 and len(set(actions[-3:])) == 1
        cycle = len(actions) >= 6 and actions[-6:-4] == actions[-4:-2] == actions[-2:]
        waiting = actions and all(a.startswith('wait(') for a in actions[-3:])
        if self.quiet >= 3 and (repeated or cycle) and not waiting:
            return 'repeated action or two-action cycle with no local visual progress for at least 3 observations'
        # Escape hatch for genuinely blocked screens even when Holo tries different
        # actions. A normal focus/select/type/commit sequence gets time to finish.
        if self.quiet >= 8:
            return 'no local visual progress for 8 observations despite attempted actions'
        return None
