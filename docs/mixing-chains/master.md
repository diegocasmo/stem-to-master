# Master

Goal: reach the profile's loudness at or under -1 dBTP while keeping the kick and snare punch. The chain is drive, clipper, limiter, chosen as a whole in `master_stage`; only master.limit logs a decision, and its numbers cover all three.

### master.drive
- **Why:** sets how hard the mix hits the clipper and limiter, which sets the loudness.
- **Start:** gain to the target loudness, by a guarded secant search (at most 12 renders, steps of at most +6 dB, until within 0.003 LU).
- **Tool:** `Gain`.
- **Needed if:** always.
- **Worked if:** the chain lands within 0.003 LU of the target; else that clip level fails for that target.

### master.clip
- **Why:** a clipper shaves the shortest peaks, so the limiter does less to the drum hits. Some engineers never clip a master, so it is judged by the punch it costs.
- **Start:** a clipper at -2 dBFS, then at -3 dBFS, after the drive.
- **Tool:** pedalboard `Clipping`.
- **Needed if:** always tried.
- **Worked if:** the clip level whose master has the smaller worst crest loss (kick low, kick click, snare body, snare crack) wins.

### master.limit
- **Why:** a transparent true-peak limiter at the end brings the master to loudness safely.
- **Start:** ceiling `CEILING` -1.3 dB, true peak on, 4x oversampling, lookahead 2 ms, attack 10 ms, release 50 ms, recovery 10 ms. Targets from the profile's `master_integrated_lufs` (-7) down to `master_min_integrated_lufs` (-9) in 0.5 LU steps.
- **Tool:** `ZL Limiter`.
- **Needed if:** always.
- **Worked if:** the first target whose best chain has a worst crest loss at or under `CREST_LOSS_DB` 3.0 dB and holds both absolute drum punch gates is kept. If none passes, the quietest target that reached loudness is kept. master.louder then searches the failed targets. The export gates remain authoritative.

### master.louder
- **Why:** a louder target fails when the clipper flattens one drum. The punch faders aim at the mix in 1 dB steps, and the master takes back what the last step bought. 030 at -8 LUFS lost 2.99 dB of snare body; with the snare 0.5 dB down it reaches -7.5 LUFS with a 2.70 dB loss and every punch measure within 0.35 dB.
- **Start:** at each failed target, loudest first, the fader of the drum with the worst crest loss comes down in 0.5 dB steps (3 dB at most, no lower than 6 dB under its static balance), with master.limit's clip choice run again each time. A target where the other drum's punch is already lost is skipped. If no target passed, the kept (quietest) one is searched too.
- **Tool:** the drum bus fader.
- **Needed if:** a louder target failed, or none passed.
- **Worked if:** the first step that passes the crest loss decides the target. It is kept only if its worst crest loss is no worse than the kept master's (or `CREST_LOSS_DB`, if that one failed), every punch measure is within `HOLD_DB` 0.5 dB of the kept master, both punch gates pass and the reference tone (the gate's measure) is no worse. Else the fader goes back and the next quieter target is tried. Loudness is never bought with punch, crest margin or tone.

### attack.masking-cut

- **Why:** more drum attack EQ can brighten the kit without making the hits stand out. A cut on the accompaniment can give an attack room without pushing the drum further into the clipper.
- **Start:** after master.louder, take the drum with the larger remaining attack prominence deficit (kick click 5 dB, snare crack 7 dB). Among steady guitars, bass, synths and cymbals, find the greatest post-fader power in that drum's attack band in the surrounding hit windows, excluding attack windows. Center a bell on the log-frequency centroid of the geometric mean of the owner's background and the drum's attack power, measured in roughly third-octave bands.
- **Tool:** `PeakFilter`, Q 1, -1.5 then -3 dB. Keep the chosen master loudness and clip level, re-solving the master drive for each cut.
- **Worked if:** the smallest cut improves the chosen master attack prominence by at least 0.5 dB; all measured drum prominences, absolute hit peaks and width hold within 0.5 dB; the source's loudness and power below and above the attack band hold within 0.5 dB; reference tone does not worsen, and every master export gate still passes. Otherwise roll back the cut and keep the original master chain.
- The existing drum attack boosts stay in place. This rule tries a cut rather than another boost when those moves leave an attack deficit.

## Export gates

`tools/run.py` renders the recipe, writes `renders/mix.wav` (float) and the 24-bit master at the stems' rate, and measures the file written. The master is `master.wav` if every gate passes, else `master-failed-gates.wav`; `checks.json` holds the numbers.

- **loudness:** within 0.05 LU of the chosen target, and between the profile floor and target (±0.05).
- **true_peak:** at or under `TARGET_TP` -1.0 dBTP.
- **crest_loss:** worst crest loss at or under `CREST_LOSS_DB` 3.0 dB.
- **kick_punch:** kick low prominence in the master at or over `KICK_GATE_DB` 8.5 dB.
- **snare_punch:** snare body prominence in the master at or over `SNARE_GATE_DB` 9.0 dB.
- **width:** side/mid in 500 Hz-8 kHz over the full-band frames at or over `MIN_SIDE_MID_DB` -12.0 dB.

## Not built

- master.compress: no song needed it yet.
- master.tone: the profile's references are a printed comparison only; nothing reads them back to EQ the master.
