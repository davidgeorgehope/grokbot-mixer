"""Issue #80 fix: the placement TARGET is each deck's position where the pro's incoming deck actually ENTERS the mix.
Our engine's exit/cue are the deck positions at the START of our blend window (the incoming fader starts rising there),
so hitting this target lines our blend up in time with the pro's. The old target was the deck position at the
tracklist's listed mix-in time, which sits near the pro's crossfader cross (about half a blend later).
Entry = first clip bar where the incoming deck's full-band level is within ENTRY_DB of its own solo level for 2 bars
in a row (pro_only deck levels measured from the pro's mix). Pairs without measured deck levels fall back to half the
pro blend length before the listed time (the cross sits ~ at the listed time: median clip bar 16 vs 17.4)."""
import numpy as np
BAR = 1.3793; ENTRY_DB = 24.0


def entry_shift(dl, mixin_s, pro_len):
    """bars to add to the listed-time pro exit/cue to get the pro's entry; (shift, source)."""
    je = float(mixin_s) / BAR
    if dl and dl.get('all') and dl['all'].get('b'):
        n = int(dl.get('n_bars') or len(dl['all']['b'])); b = np.asarray(dl['all']['b'][:n], float)
        solo = float(np.median(b[-max(2, min(8, n - int(je) - 8)):]))
        on = np.where((b > solo - ENTRY_DB) & (np.r_[b[1:], b[-1]] > solo - ENTRY_DB))[0]
        if len(on): return float(on[0] - je), 'measured_entry'
    return -float(pro_len or 16) / 2.0, 'half_len_before_listed'
