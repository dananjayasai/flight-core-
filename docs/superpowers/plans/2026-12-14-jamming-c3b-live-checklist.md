# Jamming and ESM C3b - live checks in FlightGear

Run with FlightGear started from FlightCore, a scenario open, the SUT airborne. Jamming, interference and ESM are worked out on the 1 Hz line-of-sight tick, so give each change a few seconds. Read results in the Emitters dock: **J/S (dB)** and **Burn-through (km)** are the last two columns, **Link** is just before them.

1. **Self-protection jammer against a radar.**
   - Setup: a Facility with a Fire-control radar about 20 km from the SUT. On the SUT: Insert > Jammer... > Insert Default (70 dBm barrage, 8-12 GHz).
   - Expected: the Facility's Detection % drops (about 94% at 20 km); its radar row shows a J/S value and a Burn-through value; the SUT row lists the jammer with Link **jamming**; a dotted purple line joins the SUT and the Facility on the 2D map. Untick the jammer (Object Browser > Transmitting): Detection % returns to exactly its old value and the purple line goes.
2. **Stand-off jammer and burn-through.**
   - Setup: move the jammer to a second Facility 30 km from the radar (Insert > Jammer... on that Facility; remove the SUT's).
   - Expected: fly toward the radar; Detection % rises again once the SUT is inside the Burn-through range shown on the radar row.
3. **Spot jammer.**
   - Action: open the jammer's Properties, set Technique to **Spot** (Bandwidth becomes 10 MHz) and Frequency to 9500 MHz.
   - Expected: J/S rises by about 26 dB (the same power in a band 400 times narrower); setting Frequency to 9600 MHz moves it out of the radar's band and J/S reads "--".
4. **Comm link jammed.**
   - Setup: the C3a default pair (Transmitter and Receiver on two Facilities 50 km apart, Up). On a third Facility near the receiver: a jammer at 1000 MHz, Spot, 10 MHz.
   - Expected: the receiver's Link reads **Down: jammed**; its Link Budget window shows Jamming J/N, C/(N0+J0+I0), "Jammed by" naming the jammer, and "Margin without J and I" still positive; a dotted purple line joins the jammer and the receiver. Removing the jammer brings the link back Up with the same margin as before.
5. **Interference.**
   - Setup: a second default Transmitter (1000 MHz) on another Facility near the receiver of check 4, no jammer.
   - Expected: the receiver's margin drops; the Link Budget window shows Interference I/N and C/(N+J+I); no "Jammed by" line (a strong enough interferer can push the margin below 0, and the link then reads Down: jammed, with "Margin without J and I" still at least 0).
6. **ESM receiver on the SUT.**
   - Setup: on the SUT, Insert > Receiver... > Insert Default, then in its Properties set Role to **ESM** (the Link and Performance pages disappear).
   - Expected: the ESM row reads **hears N**, its tooltip listing each radar, jammer and transmitter it hears with the received power; SUT RWR and the RWR scope now follow the ESM (radars are heard much further out than with the old intercept ranges, out to the radio horizon). Set Sensitivity to 0 dBm: SUT RWR reads No and the RWR blips go. Delete the ESM: SUT RWR returns to its old values.
7. **ESM on a platform.**
   - Setup: a Facility with an ESM receiver (as in 6) and the SUT's default radar.
   - Expected: the Facility's Emitter RWR column follows its ESM receiver (Yes while it hears the SUT radar).
8. **Scenario round trip.**
   - Action: Scenario > Save, close, reopen.
   - Expected: every jammer (technique, bandwidth) and ESM receiver (sensitivity, range, gain) is back with the same readings; View > **Show Comm Links** hides the purple lines with the comm lines.
