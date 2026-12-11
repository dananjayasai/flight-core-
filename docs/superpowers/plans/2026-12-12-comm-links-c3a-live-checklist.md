# Comm Links C3a - live checks in FlightGear

Run with FlightGear started from FlightCore, a scenario open, the SUT airborne. Links are worked out on the 1 Hz line-of-sight tick, so give each change a few seconds. Read results in the Emitters dock: the new columns **Eb/N0 (dB)**, **BER**, **Margin (dB)** and **Link** are at the right-hand end.

1. **Default pair.**
   - Setup: insert two Facilities about 50 km apart on open ground. On the first, Insert > Transmitter... > Insert Default; on the second, Insert > Receiver... > Insert Default.
   - Expected: the receiver's row reads Link **Up** with a margin of about 23.6 dB (17.6 dB at 100 km, plus 6 dB for half the range); the transmitter's row reads **transmitting**; a green line joins the two Facilities on the 2D map.
2. **Out of range.**
   - Setup: give the SUT a Receiver (Insert Default) and fly away from the transmitting Facility in a straight line.
   - Expected: the SUT row appears at the top of the table with the receiver under it; Margin falls as range grows; Link changes Up → **Marginal** (margin under 3 dB) → **Down** once the margin is negative, near the range the receiver's Properties > Performance page gave as "Range at 0 dB margin". The line turns green → amber → red.
3. **Terrain.**
   - Setup: fly the SUT low behind a ridge from the transmitting Facility.
   - Expected: Link reads **Down: terrain** and the map line is dashed red; climbing back into view restores it.
4. **Relay.**
   - Setup: an Aircraft platform flying between the SUT and a distant Facility. On the Aircraft: a Receiver with Link from = the SUT's Transmitter (give the SUT one), and a Transmitter at 2000 MHz whose Relay page says Relay of that receiver, bent pipe. On the Facility: a Receiver with Link from = the Aircraft's relay transmitter.
   - Expected: the Facility receiver is Up through two hops; its Link Budget window (double-click its row) shows "Hop 1 of 2" and "Hop 2 of 2" and an "End to end" block; the relay transmitter's row reads **relaying**. Switching the relay to **regenerative** changes the BER; turning the SUT's transmitter off makes the relay read **no input** and the Facility receiver **Down: relay input down**.
5. **Link Budget window.**
   - Action: press Copy in a Link Budget window and paste into Notepad; then rename the transmitter it uses (Object Browser > Rename...); then delete that transmitter.
   - Expected: the pasted text matches the window; after the rename the receiver still links to it (the window shows the new name); after the delete the receiver reads **Down: no transmitter**.
6. **Complex model with a tracking dish.**
   - Setup: set the transmitting Facility's Transmitter to Complex, power 40 dBm, line loss 1 dB, with an embedded Gaussian 5° x 5° antenna whose Pointing is Track, target SUT.
   - Expected: the SUT receiver's margin rises by roughly the dish's peak gain (about 30 dB) compared with the isotropic Simple transmitter, and stays up as the SUT moves (the dish follows it).
7. **Scenario round trip and the toggle.**
   - Action: Scenario > Save, close, reopen; then untick View > **Show Comm Links**, restart FlightCore.
   - Expected: every transmitter, receiver, link and relay is back with the same Link values; the map lines are hidden after the restart until the toggle is ticked again.
