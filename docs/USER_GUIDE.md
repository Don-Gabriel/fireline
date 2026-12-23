# Fireline: guide for the duty officer

This guide is for the person at the fire desk. It follows one fire from the first report to the
report written afterwards, and then lists what to do when something goes wrong. It names the buttons
as they are written on the screen.

## Replay a crew reassignment

Open **Guided demo** from any desk screen. On smaller screens, **Views** opens the navigation menu. The demo follows a simulated fire near Coonoor using an example roster. Blue squares identify tasks for the Coonoor crew. Dark dots show other units’ tasks. Orange cells show the projected final footprint under each plan. Each square on the grid measures 100 m across.

1. The first plan projects 12 ha burned. The Coonoor crew has five tasks.
2. Select **Apply wind report**. At minute 60 the wind changes from easterly to southerly. The tasks shift north and the new projection is 6 ha.
3. Select **Apply crew delay**. At minute 80 the crew reports a 30-minute delay. Two tasks remain assigned to Coonoor. The projection rises to 7 ha.

These are successive estimates for a simulated exercise. Actual burned ground cannot shrink. Press **Escape** or **Close demo** to return to the current screen, or select **See the evidence** for the wider results. No incident is opened and no crew is reserved. The [replay builder](../scripts/build_guided_demo.py) uses the example roster in a temporary database. Run `python -m pytest tests/test_guided_demo.py -q` to verify the saved snapshots.

## Compare forecasts in a live trial

Open **Live trial**. Check the session status above the controls. The default is **Blackout edge** on seed **3107**. **Terrain + edge** is experimental. Press **Run trial** after changing the method or seed. To use the measured CAL01 model, first load the original participant ZIP in **Blackout**. The bundled replay alone opens in practice mode for trials. Play, pause or jump to a checkpoint. Select a cell on either map or use the arrow keys to inspect it on both. The area panel always shows the outcome at eight hours. [Follow the two example fires](TRIALS.md).

## What Fireline is, and what it is not

Fireline shows where a reported fire is likely to go and proposes an order: which unit builds which
stretch of fire line, from where, starting when. It re-makes that order each time the field reports
something new, keeps a record of all of it, and writes the report at the end.

It does not decide. Every area and every time it shows comes from a simulation of fire on real
terrain under the weather you gave it. The simulation has been compared with 393 real fires for
scale and is not fitted to them. What a crew sees on the ground comes first, always.

## Start it

On the desk computer, in the Fireline folder:

```
.\run.bat
```

(on Linux or macOS: `./run.sh`). The first start installs what it needs and takes several minutes
with a connection. Every later start needs no connection. The browser opens the desk at
http://localhost:8000. Closing the black window stops Fireline; the record of incidents stays.

To let crew leaders open their orders on their phones, start it with `.\run.bat --lan` and put the
phones on the same Wi-Fi or on the desk computer's hotspot. The first time, Windows asks whether to
allow it on the network; say yes for private networks.

## The line under the title

Every screen carries one line about the weather forecast: when it was fetched and how old it is.
If there is no connection it says so and uses the copy it last stored. Press **Fetch the forecast**
to try again. A forecast older than six hours is marked: check it against what you see outside.

## Start with the bulletin

Open **Daily bulletin** and check the dates before reading the colours. The model ranks 1 km squares and lists ten priority areas with a location and reasons. Select the next date to compare. The ranks describe relative risk of a satellite detection. They cannot confirm an ignition or supply a reliable individual probability. If no full day is available, the two dated April 2024 screens show a historical exercise. If only one forecast day is complete, only that day is shown.

Under **Plan an incident**, expand **Satellite reports** and select **Check satellite reports**. The desk can read a local VIIRS CSV whose path is set in `FIRELINE_FIRMS_CSV`, or the [NASA FIRMS area service](https://firms.modaps.eosdis.nasa.gov/api/area/) with a server-side `FIRMS_MAP_KEY`. Set these before launch. The local file takes priority and works offline. Keep keys private.

Reports cover the preceding 24 hours. Check the source and refresh time. A check six hours old is flagged. Select a detection to mark a point and confirm the report separately before opening a simulated incident. A heat signature has other possible causes. An empty list never establishes that an area is clear. Manual placement is always available.

## A fire, from the first report to the report afterwards

![The duty desk](img/desk_anywhere.png)

### 1. Mark where the fire is

Open **Plan an incident**. On the left, under *Location* (on a phone, press **Edit scenario** first if it is folded away):

- click the place on the small map of the region, or
- open **Type a position**, enter the latitude and longitude and press **Go**, or
- choose one of the four prepared map sheets under **Map sheet**.

The large map in the middle moves to a sheet 6.4 km across around that point, with roads, villages
and land cover. The fire is placed on the nearest ground that can burn; if there is none within
3 km, the desk says so.

### 2. Say what the weather is

Under **Use**, choose one:

- **Today's forecast**: the hourly forecast for that place. Set **Fire starts** to how many hours
  from now the fire is to be planned for (0 is now).
- **As observed now**: type the **Wind speed**, **Wind from the** and **Fuel dryness** you have been
  told. They are assumed to hold.
- **A recorded day**: replay a day from the weather record, for training.

### 3. Say which units you have

Set **Ground crews**, **Helicopters** and **Set out after** (the minutes until they can leave).
Press **Plan the response**.

### 4. Read the answer

- **The map** shows the fire and the units. Drag the time slider, or press **Play**, to watch the
  fire and the units move.
- **Map options**, under the map, holds the close-up, the larger map, a read-only mode in which a click
  never moves the fire, and **Shade where the fire goes if nobody acts** for 1, 2, 4 or 8 hours ahead.
- A dashed blue edge on the order means it is proposed. Once an incident is open, a solid dark edge
  marks the order in force.
- **The order**, on the right, says in one line what is to be done, then for each unit what it
  builds, how far away and in which direction, and when it can be on task. If the units cannot
  finish the line before the fire reaches it, a marked sentence says so: ask for more units.
  Under a ground crew's task there can be one more line about its way out. **Leave the line by**
  gives the time by which it must leave, when the fire is expected to cut the way it came in behind
  it. In red, with "before it can start", that time comes before the crew can be on task: do not send
  it by that way. **Fire across its way in at** means the fire is expected over its way before the
  crew gets there. No such line means the way is expected to stay open.
- **When it is over** compares three cases: nobody acts, every unit goes to the nearest flame, and
  the order shown.

- When present, the **first order** check tests that assignment at higher spread rates without further re-planning. Expand a proposed alternative to inspect it. The check leaves the original order in force. A line that holds in this model gives no safety guarantee.

Nothing has been recorded yet. You can change the place, the weather or the units and plan again as
often as you like.

### 5. Open the incident

Under the order, **Open an incident** lists the units on the roster with their distance from the
fire. The nearest free ones are ticked for you; change the ticks to the units you are really
sending. A unit already on another fire cannot be ticked. Press **Open the incident with N units**.

From this moment everything is kept on record. The screen changes to **Incidents**.

![An open incident](img/incident.png)

### 6. Send the order

On the right of the **Incidents** screen, under *Briefing for the commander*:

- **One page, PDF** is the order with its map, for the printer.
- **Plain text** and **Copy the order** are for a message or to read out on the radio.
- **KML** and **GeoJSON** are the fire edge and each unit's line, for a map program or a phone.
- **On the crews' phones** shows a code for each unit. The crew leader points the phone's camera at
  it and gets a page with that unit's task, a map, when to be on task, when simulated fire may reach
  a task cell or its neighbour, how long the way back takes and, if the fire is expected to cut that way, the time to
  leave by. Tick **Open the pages in Tamil** before they scan to give them the Tamil page. The
  page stays on the phone when the signal drops, and says when a newer order has been issued.

<p>
<img src="img/phone_en.png" width="250" alt="A crew's order on a phone, in English">
<img src="img/phone_ta.png" width="250" alt="The same order in Tamil">
</p>

### 7. Enter what the field reports

Under **Report from the field**, choose what is reported:

| Reported | You enter | What Fireline does |
|---|---|---|
| The wind has changed | speed and direction | re-plans for the new wind |
| A unit is delayed | which unit, by how long | re-plans without it until then |
| A unit is withdrawn | which unit | re-plans without it |
| Fire seen in a new place | click the place on the map | adds that fire and re-plans |
| A unit joins the incident | choose a free unit | begins travel from its base at the reported time and commits it to this incident |
| A stretch of line is finished | select the ends on the map, or one cell for a short segment | records the line and re-plans with that work complete |
| A note for the record | the note | records it; the order stays as it is |

Set **Minutes after the first report** to when it was reported, not when you typed it. It cannot be
earlier than the last entry. Add who reported it in a few words, and press **Enter the report and
re-plan**.

A new order appears with **What changed** from the last one: who moves, how far, who starts later,
what the expected area now is. Send it as in step 6; phones that have the old order open show that a
newer one exists.

### 8. Close it and print the report

When the fire is contained, press **Close the incident**, then **Close it for good**. A closed
incident takes no more entries and its units are free again.

Under **The record**, press **After-action report**. It is one page: what was expected at the first
order, what the record came to, what nobody acting would have cost, every report with its time,
every order, every unit. Print it from the browser. While the incident is open the same button reads
**Report so far**.

If permitted, **Draft in English** or **Draft in Tamil** requests a closing summary from Adaption. This optional step uses account credits. It sends simulated totals, elapsed times and event categories. A check compares digits against the input. Verify meaning and wording against the local report. If the service fails, keep the original.

Online drafting requires the optional `adaption` Python package and `ADAPTION_API_KEY` in the server environment. For an offline exercise set `FIRELINE_OFFLINE=1` before launch. The local templates, printed order and phone translations work without the package or key.

## The roster

On the left of **Incidents**. The units that come with Fireline are an example, not real stations.
Press **Remove** to take one off, and **Add a unit** to enter your own with the latitude and
longitude of its base.

A unit whose base is off the map sheet arrives late. Fireline assumes a crew drives 1.4 times the
straight distance at 30 km/h and a helicopter flies straight at 150 km/h. These are assumptions; if
you know better, enter the difference as **A unit is delayed**.

## The Blackout exercise

Open **Blackout**, choose **Run from ZIP**, and select the participant archive. After the calculation, save the ZIP with **Download results**. See [the bonus guide](BLACKOUT.md) to repeat or verify it. Choose a scenario and elapsed time, and switch between burning, affected and new spread within 30 or 60 minutes. Click the map or use the arrow keys to inspect a cell. Select a unit to highlight its proposed target. A hold means the planner requests review. These synthetic replay assignments are separate from the desk roster and incident record.

## The other screens

- **Compare three responses**: one fire under the three cases side by side, on one clock.
- **Where fire is likely**: the chance of a fire per square kilometre from weather, terrain and land
  cover, with how well it predicted past years.
- **The evidence**: how the planner did over many simulated fires, with the range of each result,
  and what was done to check the data.

## When something is wrong

| What you see | What it means | What to do |
|---|---|---|
| "No connection to the weather service." | The forecast could not be fetched. | Carry on: the stored forecast is used and its age is shown. If it is old, use **As observed now** and type the wind. |
| **Today's forecast** is missing from **Use** | No stored forecast covers that hour. | Press **Fetch the forecast**, or use **As observed now**. |
| "That point is outside the region we hold…" | The point is outside the 79 by 72 km map Fireline holds; the message gives its limits. | Check the latitude and longitude. |
| "Nothing within 3 km of that point can carry a fire." | The point is in a town, on water or on bare ground. | Mark the fire where the vegetation is. |
| The **Open the incident** button is grey with a sentence under it | The place or the conditions changed after the plan was made. | Press **Plan the response** again, then open. |
| "These units cannot finish the whole line before the fire reaches it." | The plan holds what it can. | Ask for more units; add them to the roster and open or re-plan. |
| "The last entry was at N minutes. A report cannot be entered before it." | Time on a record does not go back. | Enter the report at or after that minute and say in the text when it really happened. |
| "Phones cannot reach this desk as it is running now." | Fireline was started without `--lan`, or the computer is on no network. | Stop it, start with `.\run.bat --lan`, put the phones on the same Wi-Fi or hotspot. |
| A phone shows "This desk shows other devices their order page only." | The phone opened the desk's address, not an order page. | Scan the unit's code again. |
| A phone shows "No signal since …" | The phone has lost the desk. | The order on screen is the last one received. Confirm by radio if a new order has gone out. |
| The black window shows an error about the address or port being in use | Fireline is already running, or another program has port 8000. | Use the window that is already open, or start with `.\run.bat --port 8010`. |

If an installation stops partway through, check the connection and launch again. The installer retries an incomplete setup.

## Where things are kept

- The record of incidents: `data/incidents.sqlite` in the Fireline folder. Copy that file to keep a
  backup. Entries can only be added; Fireline has no way to change or delete one.
- The stored forecast: `data/live/forecast.json`.
- Neither file leaves the computer. Fireline makes two kinds of request to the outside. One is for
  the weather forecast, and nothing about your incidents goes with it. The other happens only if you
  press **Rewrite** or **In Tamil** on the order of the planning screen: those two buttons send that
  order's facts to a hosted language model and need a key and a connection. Nothing else does.

## What to keep in mind

- Areas and times are simulated. They tell you which plan is better and roughly when, not what will
  be measured afterwards.
- The planner assumes the wind it was last given holds. Tell it when the wind changes.
- A ground crew is assumed to walk across country at 1.8 km/h and to drive along the roads on the map
  at 10 km/h on a track, 20 on a minor road and 30 on a main road. The distance in an order is the
  length of that way, not the straight line. If a road on the map is closed, or a crew has no vehicle,
  enter the difference as **A unit is delayed**.
- **Simulated fire nearby** is the earliest simulated arrival at any task cell or a neighbour
  without intervention. **Review required** appears above the proposed task if fire could arrive
  by the planned start, the way in is crossed, or the departure deadline falls at or before
  the start. The phone then hides the navigation link. Return to the duty desk for review.
  Neither the displayed time nor the absence of a warning establishes a safe route.
- "Leave the line by" is the simulator's time with the order carried out and the wind as last given,
  less 10 minutes. It covers only the way the crew came in; it does not look for another way out, and
  it knows nothing of smoke, spotting or a wind change. Leave sooner if the fire comes sooner.
- The Tamil pages have not yet been read by a Tamil speaker. Until they have, treat the English page
  as the order.
