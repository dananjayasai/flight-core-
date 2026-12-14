# Sub-project D live checklist: STK-style property pages

Run in the real app with a scenario open. Tick each line; note anything that differs.

1. **Scenario Properties** (Scenario menu): the tree shows Basic (Time, Terrain, Description), 2D Graphics (Global Attributes), 3D Graphics (Models), Environment, FlightGear. Clicking "Basic" shows Time.
2. **Time / Description**: clear the name and press Apply: the Description page opens with the error under the name. Set Stop before Start: the Time page opens with the error.
3. **Terrain**: the Karnataka DTED tiles are listed (about 39 rows, Level 2, 1" spacing). Reload keeps the list. Tools > Terrain > Terrain Status reports the same count.
4. **Global Attributes**: untick "SUT aircraft and trail": the trail disappears from the map and the map's "Aircraft & Trail" box unticks. Untick View > Show Comm Links: the page's "Comm links" box unticks.
5. **3D Graphics > Models**: Tools > Platform Library... opens this page.
6. **SUT Properties**: Basic (Start Position, Route), Signature, Attachments. The Object Browser's SUT Route row opens Basic > Route.
7. **Facility at VOBG** (insert one near 13.20 N, 77.70 E): Position shows a ground height of roughly 880–900 m (DTED) and the antenna height = ground + mast. Change the latitude by 0.5° without applying: the ground line changes.
8. **AzElMask**: the chart is not flat (hills raise it in some directions); the summary names the highest and lowest angles. Move the Facility, Apply, reopen the page: the chart changes.
   Also change the mast height, switch to AzElMask, press Apply there: the chart updates.
9. **Description**: type notes, OK, save the scenario, close it, reopen it: the notes are back.
10. **2D Graphics > Range**: change the ring to 25 km, Apply: the map ring shrinks. The Add Emitter dialog (map right-click) shows a "Range Ring" box.
11. **Aircraft emitter**: Basic shows Definition, Route, Description; no AzElMask page.
12. **Rename** (F2) on an emitter with its Properties window open selects the Position/Definition page.
