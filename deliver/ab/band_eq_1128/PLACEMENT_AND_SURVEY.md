# Mixer-EQ A/B: 3 pairs (2026-11-29)

**What differs.** Only the mixer moves differ: the channel faders and the low, mid and high EQ knobs on both decks. Placement is
identical on A and B: same tracks, same outgoing exit bar, same incoming cue bar, same 16-bar blend, same tempo.

**The clips.** Each clip is 44 s, laid out as 8 bars of the outgoing alone, then the 16-bar blend from 0:11 to 0:33, then 8 bars of the incoming alone.
`pairN_{A,B}.png` shows the 4 lanes (fader, low, mid, high) for each deck. Red is outgoing and blue is incoming; the blend is shaded grey.

**How we checked A and B really differ.** We measured the loudness gap between A and B in each band, bar by bar, from 0:11 to 0:38.
The count is the number of bars where that gap is 2 dB or more:

| pair | low | mid | high |
|---|---|---|---|
| 1 | 8 | 7 | 7 |
| 2 | 11 | 6 | 6 |
| 3 | 6 | 4 | 10 |

So every band differs, spread across the blend, not in a single moment.

Times are track time = source bar × 1.379 s (174 BPM). Pro times are in the original YouTube mix.

## Pair 1: Alpha Rhythm & Echomatics "Lost Grace" -> Alpha Rhythm "Wardenfell" (liquiddnbftw mix)
- **Ours (A and B):**
  - The outgoing plays its last 16 bars, bars 224 to 240 (5:09 to 5:31), to the end of its outro.
  - The incoming comes in at bar 48 (1:06), 16 bars into its first drop.
- **Pro:**
  - The pro left the outgoing early, at bar 143 (about 3:17) in its breakdown, with 97 bars still to play.
  - The incoming drop (bar 32, 0:44) lands right at the handoff.
  - In the mix, the blend starts at 17:42 and the faders and bass cross together at 18:00. The blend is 42 bars, but almost all of it is the incoming breakdown rising. The real overlap is about 5 bars.
- **Why we differ:**
  - Our default engine counts every skipped outgoing bar as a cost, so it plays the outgoing to its end.
  - It picks the cue from a 16-bar grid (0/16/32/48...), and its scorer chose 48 over the pro's 32.
  - We don't model the pro's "cut in the breakdown, slam the next drop" move.

## Pair 2: Etherwood "The Rain Will Fall" -> Etherwood "In Stillness" (Alpha Rhythm mix)
- **Ours (A and B):**
  - The outgoing plays the last 16 bars of its second drop, bars 160 to 176 (3:41 to 4:03), ending where its outro starts.
  - The incoming comes in at bar 56 (1:17), in its intro, 16 bars before its drop at 72.
- **Pro:**
  - The pro started the blend at the outgoing's outro, bar 177 (4:04), and brought the incoming in from near its start (bar 4, 0:06).
  - In the mix, the blend runs 20:44 to about 21:17: faders cross at 21:15 and the bass swaps at 21:17. The overlap is about 20 bars.
- **Why we differ:**
  - Close on the outgoing: we end exactly where the pro starts.
  - Ours is the shorter 16-bar blend, so we start the incoming 52 bars further into its intro, and its drop arrives 16 bars after the handoff.
  - The pro let the whole intro play over the outro.

## Pair 3: Technimatic "Unity" -> Technimatic "Lakota (LSB Remix)" (Sirenity mix)
- **Ours (A and B):**
  - The outgoing plays bars 176 to 192 (4:03 to 4:25): the end of its second drop into the outro at 191.
  - The incoming comes in at bar 48 (1:06), 14 bars into its first drop.
- **Pro:**
  - The pro cut out mid-drop: the outgoing at bar 159 (3:40), 31 bars into its drop, and the incoming at bar 79 (1:49), 45 bars into its drop.
  - In the mix, the blend starts at 40:03 and the faders and bass cross together at 40:05: a quick drop-to-drop swap with about 8.5 bars of overlap.
- **Why we differ:**
  - The engine's late-exit preference again (17 bars later than the pro on the outgoing).
  - On the incoming, it takes the first 16-bar grid point inside the drop, not the pro's later point.

## Survey (per pair; no pro clip)
1. Rate A: 1 to 5. How smooth and professional is the transition?
2. Rate B: 1 to 5. Same question.
3. Which do you prefer: A, B, or no preference?

Optional: one line on why.

Play A and B in either order. The pairs use different random A/B assignments.
