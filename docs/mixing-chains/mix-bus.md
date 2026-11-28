# Mix bus

Goal: finish the full-mix tone moves that one source cannot do alone. These steps are part of the mix; the master comes later.

The mix bus takes the rest of a tone move from context.md (presence, air, top) after its owners: when the two sources that own the band leave it more than 1 dB off the rule. Its gain is not judged by a render.

### mix-bus.presence
- **Why:** dull or harsh guitars against their own low-mids are a fault; what the owning sources cannot fix, the whole mix gets.
- **Start:** a bell at 3 kHz, Q 0.7, with gain the remaining distance to the presence rule (context.md), capped at 3 dB, in the direction of the move (boost or cut).
- **Tool:** `PeakFilter` on `mix`.
- **Needed if:** after presence on its owners, the mix's 2-4 kHz minus 125-250 Hz is still more than 1 dB off the rule in that direction.
- **Worked if:** always kept when needed; not judged.

### mix-bus.air
- **Why:** cymbals and guitars that leave the mix dull need a lift across the whole mix.
- **Start:** a high shelf at 7 kHz, Q 0.707, gain the remaining distance to the air rule, capped at 3 dB.
- **Tool:** `HighShelfFilter` on `mix`.
- **Needed if:** after air on its owners, the mix's 8-16 kHz minus 1-4 kHz is still more than 1 dB under the air rule (context.md: the darkest reference's air tilt minus the cymbal shift).
- **Worked if:** always kept when needed; not judged.

### mix-bus.top
- **Why:** the top octave sets how open the mix sounds.
- **Start:** a high shelf at 12 kHz, Q 0.707, gain the remaining distance to the top rule, capped at 3 dB.
- **Tool:** `HighShelfFilter` on `mix`.
- **Needed if:** after top on its owners, the mix's 11.3-16 kHz minus 5.6-11.3 kHz is still more than 1 dB under the top rule (context.md: the darkest reference's top tilt minus the cymbal shift).
- **Worked if:** always kept when needed; not judged.

### mix-bus.lowmid
- **Why:** a low-mid build-up spread over 200-600 Hz is not one third-octave resonance on one source, so lowmid.cut (context.md) can miss it. The references carry less of it than our masters.
- **Start:** last, after attack.masking-cut, at the chosen release loudness. Take the master's 250 Hz or 500 Hz octave, whichever sits further over the references' spread, and the point between the two (354 Hz). Try a bell at each, -0.75 then -1.5 dB.
- **Tool:** `PeakFilter` on `mix`, Q 0.7. Keep the chosen loudness and clip level, re-solving the master drive for each cut.
- **Needed if:** the master's 250 or 500 Hz octave sits over the references' spread.
- **Worked if:** the reference tone (the gate's paired distance) improves by at least 0.2 dB; no scored octave's gap grows by more than 0.2 dB; every drum prominence and absolute hit peak holds within 0.5 dB; width holds within 0.5 dB; and every master export gate still passes. Of the passing candidates, it keeps the one with the lowest tone. Otherwise it rolls back the cut and keeps the original master chain.
- The bands are shares of all the power, so the cut moves every octave, the sub included. That is why the whole tone is judged, not only the octave cut.

### mix-bus.lowband
- **Why:** the same build-up one octave pair lower. At 125 Hz the hard-panned guitar pair carries nearly all of the mix's low side (the bass and kick carry the low mid), so cutting the guitars there also narrows the lows toward the references, which pan alone can't do.
- **Start:** last, after mix-bus.lowmid, at the chosen release loudness. Take the master's 63 Hz or 125 Hz octave, whichever sits further over the references' spread. Two candidates, to keep the run short:
  - 125 Hz with a `gtr` bus: a low shelf on `gtr` at 150 Hz, -1 dB (Q 0.707), then a bell on `mix` at 125 Hz, -0.5 dB.
  - Otherwise (63 Hz, where the guitars are already high-passed, or no guitar bus): a bell on `mix` at that octave, -1 then -0.5 dB.
- **Tool:** `LowShelfFilter` on `gtr` (id guitars.lowband) or `PeakFilter` on `mix` (id mix-bus.lowband), Q 0.7. Keep the chosen loudness and clip level, re-solving the master drive for each cut.
- **Needed if:** the master's 63 or 125 Hz octave sits over the references' spread.
- **Worked if:** the same holds as mix-bus.lowmid (they share one trial-and-hold step). Otherwise it rolls back.

## Not built

- mix-bus.trial-master: the trial master is a measure in rebalance (balance.punch-targets), not a step in the mix.
- mix-bus.console: no song needed it yet.
- mix-bus.compress: no song needed it yet.
- mix-bus.tone: presence, air, top, low-mid and their mix-bus steps set the tone instead.
- mix-bus.rides: songs have no marked sections.
