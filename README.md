# SWMM Studio

A desktop drainage-design front-end for the **EPA SWMM 5.2.4** solver. Draw or import a channel network, run the simulation,
check the results, and send the network to BIM (IFC) — in a Revit-style interface.

![SWMM Studio main window](docs/screenshot-main.png)

> **Disclaimer.** SWMM Studio is a design *aid*. Results depend on the data you enter; a qualified engineer must verify every
> model and drawing before it is used for design or construction. No warranty (see [LICENSE](LICENSE)).

## Features

- **Draw without CAD** – junctions, outfalls, reservoirs, channels, catchments; move, delete, group edit, undo/redo, new model.
- **Properties palette & Project Browser** – click any element and edit it in place: invert/bed, depth, section, Manning *n*, offsets.
  Change a node's **type** (junction ⇄ outfall ⇄ reservoir), the **outfall profile** (free / normal / fixed stage, flap gate),
  **junction profile** (initial depth, surcharge, ponded area) and **external inflow** (constant or time series).
- **Reservoirs** with *bed elevation*, *design top water level (TWL)*, area → depth and volume computed automatically.
- **Backdrops** – AutoCAD (DXF, DWG via ODA) drawn at **true scale**, PDF and images (PNG/JPG/TIF) under the network. Raster backdrops are
  placed by plot scale, world file, or **2-point calibration** against known coordinates / nodes. Layers on/off, opacity, lock, several at once; saved with the model (`<model>.backdrops.json`).
- **CAD import** (DXF, DWG via ODA) – channels, nodes, catchments, road centerlines, elevations from text or Z. See [CAD input guide](docs/PANDUAN_CAD_INPUT.md).
- **Top of ditch (Revit-style constraint) & quantities** – select a channel and set its wall top as *reference + offset* (road surface from the road placement, node rim, or an absolute elevation);
  the section height follows and the 3D view updates. **Analyze → Volumes** gives concrete, lean concrete, excavation, backfill and formwork per channel + totals (CSV export), and can apply one top rule to all channels. Preliminary quantities (vertical trench walls, fixed working space).
- **Simulation** with the official SWMM 5.2.4 engine; map colouring by Q/Qfull, velocity, depth, overflow.
- **Animation** – play/pause/step/loop/speed, scrubber, smooth interpolation, nodes and channels coloured per time step, moving flow dots,
  reservoir water level, live hydrograph with time cursor, export to **GIF** (and **MP4** if ffmpeg is installed).
- **Design components (manual + automatic)** – Drainage → *Structures*: control box (bak kontrol, on a node or on a channel at a station), drop (terjunan), stepped channel (tangga saluran), culvert (gorong-gorong, with headwalls) and street inlet with grating. Drops, steps and culverts write their effect into the SWMM model; boxes/inlets are design data. They show in 3D, in a schedule with preliminary quantities (also added to *Analyze → Volumes*), are saved in `<model>.road.json`, and are fully undoable. The automatic functions stay: *Auto-build from CAD* and *Auto-design* (dead ends, slopes, sizing, drops/steps, boxes) — the auto result becomes normal components you can edit or delete.
- **3D view** – real OpenGL renderer (smooth shading, sun shadows, depth buffer, 4x MSAA, sky/fog, transparent water with highlights, crisp feature edges); falls back to the software renderer automatically (toolbar combo: *Realistic (OpenGL)* / *Fast (software)*; set `SWMMSTUDIO_SOFT3D=1` to force software). Channels with true 3D invert, chambers, reservoirs (bed → TWL), catchments, backdrop on the ground plane, animated water,
  orbit/pan/zoom, vertical exaggeration, perspective/orthographic, click to select, image export. *(First stage: no section clipping yet.)*
- **Drawing tab (AutoCAD-style 2D drafting)** – command line with AutoCAD aliases (`L`, `PL`, `C`, `A`, `REC`, `H`, `M`, `CO`, `RO`, `MI`, `O`, `TR`, `EX`, `F`, `S`, `AR` …),
  F-keys (F3 osnap · F7 grid · F8 ortho · F9 snap · F10 polar · F12 dynamic input), object snaps (END MID CEN INT PER TAN QUA NEA NOD INS), grips, window/crossing selection,
  layers, hatch, dimensions, blocks, undo/redo, copy/paste, DXF open/save, PDF/PNG plot. Bridges to the model: **Network → drawing**, **Drawing → SWMM input**, **Drawing as backdrop**.
  ~100 commands, see the [command reference](docs/DRAWING.md) (including what is *not* implemented).
- **EPA-SWMM-style menus & reports** – time series, scatter, profile, tables, statistics, run status, print.
- **Automatic design tools** – channel sizing, slope/step design, inlet sizing, model audit (`Analyze → Check model`).
- **2D map** with AutoCAD-like scale, coordinates, snap (node / endpoint / midpoint / intersection / nearest), measure.
- **Scaled DXF export** – channels drawn at true section width, labels, typical sections.
- **BIM (IFC4)** – export to Revit / Navisworks, read edited parameters back, IFC footprints as backdrop, JSON and CSV for Dynamo/Excel.
- **MCP server** so an AI assistant can drive the same operations (`python -m swmmstudio.mcp_server`).

![Animation and backdrop](docs/screenshot-main.png)

![3D view](docs/screenshot-3d.png)

![BIM tab](docs/screenshot-bim.png)

![Drawing tab](docs/screenshot-drawing.png)

## Install

### Windows (no Python needed)
Download `SWMMStudio-windows.zip` from the latest **Actions** run (artifact) or **Releases**, extract, run `SWMMStudio.exe`.
See [Building the Windows exe](#building-the-windows-exe) to produce it yourself.

### From source
```bash
pip install -r requirements.txt
python -m swmmstudio            # or: python run_swmmstudio.py
```
`lib/` must contain the SWMM engine for your OS (`swmm5.dll` for Windows is included; on Linux/macOS build
`libswmm5.so` / `libswmm5.dylib` from the [EPA source](https://github.com/USEPA/Stormwater-Management-Model)).
Python 3.10+ is recommended.

## Quick start

1. **File → New** (Ctrl+N), then on the *2D Network* tab pick **+ Channel** and click points; **+ Outfall** at the downstream end.
2. Click a node or channel (or double-click) and edit it in the Properties palette; press **Apply**.
3. **Project → Design Rainfall** (e.g. 200 mm/h for 60 min), then **Run Simulation** (F5).
4. **Analyze → Check model** for problems; **Report → Graph → Profile / Time Series** for results.
5. **Animate** tab (or F6): play the simulation on the map and in **3D View**; export a GIF.
6. **BIM → IFC4 model** to export for Revit.

### Drawing tab (AutoCAD-style)
- Open the **Drawing** tab (or ribbon **Draw**). Type a command at the bottom (`L` Enter, click points or type `10,5` / `@10<45`), `Enter`/`Space` repeats the last command, `Esc` cancels.
- Select first or run first — both work. Drag left→right = window, right→left = crossing. Click an object, then a blue grip, to stretch it.
- **Draw → Drawing → SWMM** sends the drawing through the usual CAD-import layer-role dialog; **Network → drawing** copies the open network into layers `SWMM_NODE/LINK/TEXT/CATCH` for detailing.
- Everything is a real DXF document (via ezdxf), so layers, linetypes, hatches and dimensions round-trip with AutoCAD. It is a 2D drafting module, not a full AutoCAD clone: see the limits in [docs/DRAWING.md](docs/DRAWING.md).

### Backdrop from a picture, PDF or AutoCAD drawing
- **Insert → Add backdrop** and choose a `.dxf/.dwg`, `.pdf`, `.png/.jpg/.tif`.
  A DXF keeps its coordinates and is scaled by its drawing units (auto from `$INSUNITS`, or choose mm/cm/m/ft) — if it came from the same AutoCAD file as the model it lines up exactly.
- A PDF or image has no coordinates. Enter the **plot scale** (e.g. 1:1000 for a PDF) or use a **world file** (`.pgw/.jgw/.tfw`), then **Calibrate (2 points)**:
  click two points on the picture, then type their real X,Y (or pick existing nodes). Scale, rotation and position are solved from the two points.
  Un-calibrated backdrops are outlined in red with a warning.
- **Manage** lets you hide, reorder, lock, change opacity, switch DXF layers, and zoom to each backdrop.
- Limits: PDF/image backdrops are raster (no snapping to their lines); DWG needs the [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) installed.

Shortcuts: F5 run · F6 play/pause animation · Ctrl+Z/Y undo/redo · F3 snap · Ctrl+K check model · Ctrl+I import CAD · Ctrl+E export DXF.
The classic menu bar is hidden in the Revit-style layout; turn it on with **View → Classic menus**.

## BIM / Revit workflow

| Step | Where |
|---|---|
| Export the network as IFC4 (chambers, tanks, pipe segments with true 3D slope; property sets `SWMMStudio_*`) | BIM → IFC4 model |
| Open in Revit: *Insert → Link IFC* (or *File → Open → IFC*) | Revit |
| Edit `SWMMStudio_*` values in the BIM tool, export IFC again | Revit / other |
| Apply the edited values back (undoable) | BIM → Read IFC parameters |
| Use an architectural/structural IFC as a 2D backdrop | Insert/BIM → IFC footprints |
| Data for Dynamo scripts or Excel | BIM → JSON / Schedules (CSV) |

This is file exchange (IFC), not a live link to the Revit API. Coordinates are shifted close to the origin on export
and the shift is stored in `IfcMapConversion`. Requires `ifcopenshell`.

## Building the Windows exe

1. Push this repository to GitHub.
2. **Actions → Build Windows (SWMM Studio) → Run workflow** (or push a tag like `v0.1` to also create a Release).
3. Download the `SWMMStudio-windows` artifact.

The workflow uses the bundled official `swmm5.dll`, installs `requirements.txt`, and packages with PyInstaller.

## Repository layout

```
swmmstudio/core/   solver wrapper, .inp model, editing, CAD import, design tools, audit, BIM/IFC, DXF export
swmmstudio/ui/     Qt interface (ribbon, browser, palette, map, backdrops, animation, 3D view, dialogs, reports)
swmmstudio/mcp_server.py   MCP tools
lib/  help/        SWMM engine DLLs and EPA help files
docs/              guides (Indonesian guide, CAD input rules, screenshots)
contoh_kawasan.*   small sample model and DXF
```

## Documentation

- [Panduan lengkap semua tool dan fungsi (Bahasa Indonesia, PDF)](docs/PANDUAN_LENGKAP_ID.pdf) · [Markdown](docs/PANDUAN_LENGKAP_ID.md)
- [Panduan lengkap (Bahasa Indonesia)](docs/PANDUAN_ID.md)
- [CAD input rules](docs/PANDUAN_CAD_INPUT.md)
- EPA SWMM manuals: *Help → Help Topics* (bundled `UserGuide.chm`)

## Contributing

Issues and pull requests are welcome. Please keep new UI text in English and include a small sample (`.inp` or `.dxf`)
that reproduces a bug. Do not commit real client or project data.

## License

[MIT](LICENSE). Third-party components are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
The EPA SWMM engine and help files are public domain (U.S. EPA).

---

### Ringkasan (Bahasa Indonesia)
SWMM Studio adalah aplikasi desktop desain drainase di atas solver EPA SWMM 5.2.4 dengan tampilan ala Revit: gambar/impor
jaringan saluran, simulasi, cek model, laporan, dan ekspor ke BIM (IFC). Panduan lengkap: [docs/PANDUAN_ID.md](docs/PANDUAN_ID.md).
Cara build `.exe`: tab **Actions → Build Windows → Run workflow**.

## Catchment outlets, reservoir and undo

- **Catchment outlets (no extra pipes).** `Drainage → Outlets & reservoir → Catchment outlets` (or the CAD import, on by default)
  inserts a junction named `CO_<catchment>` **on the nearest channel** (the channel is split in two) and points the catchment at it.
  The junction simply collects the whole discharge of that catchment. A catchment that drains straight into a reservoir keeps the
  reservoir as its outlet.
- **Node types are told apart** (stored in `[TAGS]` as `ROLE_*`, so they survive in the .inp): green diamond = catchment outlet,
  cyan triangle = *outlet to reservoir* (inflow point), purple triangle = reservoir release point, red square = *ordinary outlet* (outfall),
  blue square = reservoir. Mark a node by hand with the ribbon buttons or `Project` menu.
- **Reservoir water balance.** `Reservoir report` (after a run) shows Qin, Qout, stored volume and depth over time for each reservoir.
  Qin is derived from mass balance (Qin = Qout + dV/dt), so it includes catchments draining directly into the reservoir.
- **Undo / Redo.** Ctrl+Z, Ctrl+Y or Ctrl+Shift+Z; every action is labelled in the status bar; `Edit → Undo history…` (or the ribbon *History*
  button) rolls back to any earlier step. Covers edits, components, auto-design, catchment outlets and a CAD import that replaces the model.
  The Drawing (2D CAD) tab has its own separate undo.

## Results on the map, shortcuts and catchment entry points

- **Capacity / flooding map** (`Analyze → Capacity / flooding`, switched on automatically after a run): channels are green (< 80 % of full flow),
  yellow (80-100 %), orange (Q > Qfull) or red (an end node floods); flooded nodes get a red circle with "!". The **Problems** panel lists flooded
  nodes (peak flooding rate) and the channels over/near capacity; double-click a row to zoom to it.
- **Catchment entry points.** Every catchment has a green dot at its centroid with arrows to the node(s) where its water enters the network.
  Double-click the dot (or `Drainage → Connect catchment`) to choose the node, or a point on a channel, and to **split the discharge** into up to
  four directions by percentage. Each share becomes its own sub-catchment (`<name>`, `<name>_B`, …) with the same parameters; area and flow width are
  divided by the share.
- **Keyboard.** Ctrl+Z / Ctrl+Y (also Ctrl+Shift+Z), **Esc** = back to Select (press again to clear the selection), every ribbon button has a key shown in
  its tooltip (S select, M move, J junction, L channel, C catchment, K connect catchment, W problems map, Shift/Ctrl+Shift combos for the rest),
  and **Ctrl+Shift+P** (or Ctrl+/) opens the searchable list of all commands and shortcuts. Letters work on the 2D Network tab only, never while typing in a field.


## Link catchment (click to connect)
Choose the **Link catchment** tool (Drainage tab, or Edit bar). Click a catchment (inside it or its green dot), then click the node or a point on a channel where its water enters. Shift+click adds another direction (equal split). Esc / right-click cancels. For custom percentages use **Split flow…**.


## Divide catchments, reservoir surface rain, inflow breakdown
- **Split catchment** (Drainage tab, Shift+S): click point A then B; the line A-B (extended) cuts the catchment under it in two. **Divide into N…** (Shift+D) makes N equal-area parts. Each part becomes its own catchment (`<name>`, `<name>_P2`, …), area from its polygon, width proportional to area. Link each part with **Link catchment**. Concave polygons are cut simply; check the result on the map.
- **Rain on the reservoir surface.** SWMM does NOT count rain falling on a storage node by itself; the model counts it with a subcatchment `S_<reservoir>` (area = surface area, 100% impervious, outlet = reservoir). **Reservoir rain** (Shift+R) adds it where missing.
- The reservoir report shows the inflow breakdown from the SWMM report: total, from channels, and direct runoff per subcatchment. Evaporation and bed exfiltration are not modelled.


## Click a catchment, flow in channels
Click a catchment (inside it or on its green dot): the Properties palette shows area, impervious %, where it drains, and after a run the rainfall, runoff depth/coefficient, **peak discharge** and volume, plus the peak flow of the channels at its entry point. After a run every channel is labelled with its peak flow (View → Objects → Peak flow labels); clicking a channel shows peak flow, Q/Qfull and velocity in the status bar.

## Precast channels, inverts and junction numbers

**Design inverts** (Drainage → Automatic design): redesigns every junction invert from the outfalls upstream. Outfalls are locked (default +3.1 m), channel slopes stay inside 0.2-0.3 % and follow the ground as far as the range allows, stairs (`C<n>T<m>` nodes) keep the ground drop, and a reservoir bed is raised if its outlet would otherwise run uphill. The channel bed always equals the junction invert (offset 0), so slope = invert difference / length. Ground elevation per node is stored in the project (`.road.json`, field *Ground (top reference)* in the node properties); without it the node rim is used.

**Precast fit** (Analyze → Quantities) and the *Precast* group in the channel properties: catalogue U80 (0.8x1.0 m), U100 (1.0x1.5), U150 (1.5x1.5), U200 (2.0x2.0), U250 (2.5x2.0), U300 (3.0x2.0). Required height = top elevation (ground / road + 0.15 m) minus the bed. **ADD** = required height above the unit height (cast-in-place wall on top); **CUT** = unit taller than required, trimmed (never below 1.0 m); **Proud** = the bed is already at / above the ground, so the wall stands above the ground-plus-margin level. *Precast auto-size* (Drainage) picks the fewest units (parallel units up to 4) from the last run so that Q/Qfull <= 0.99. In SWMM a channel of n parallel units is one conduit with `barrels = n`; the section height is the built precast height.

**Renumber junctions** (Drainage): J1, J2, ... ordered from the outfalls upstream, RI_n / RO_n for reservoir inlets / outlets. Outfalls, reservoirs, CO_ catchment nodes and stair nodes keep their names.

## Reservoir inlets without a drawn channel
A channel only has to end at the reservoir edge: give that node the role *Outlet to reservoir* (RES_IN, `RI_*`). The app creates a 1 m connector `CIN_<node>` to the nearest reservoir automatically (also before each run). The connector is not drawn and is excluded from the Problems panel, the precast tables and the quantities. The reservoir outlet is NOT automatic, because it is the hydraulic control of the reservoir.

## Width limit near roads
Precast dialog: *Max channel width* (e.g. 3 m), *Max channels per road* (2 = one each side) and *Max wall height*. With a width limit the extra capacity comes from wall height (shown as ADD), never from width; the wall is not raised above ground + top margin unless the channel already stands proud. If one or two channels per road are still not enough, the flow must be diverted to an additional route (new outfall) - see `core/precast.choose_limited`.

## More room for the canvas
- **F11** = focus mode (hides side panels, ribbon and toolbars; press again to restore). View tab: *Focus canvas*, *Collapse ribbon*, *Edit toolbar*.
- Double-click a ribbon tab to collapse/pin the ribbon. On screens shorter than 900 px it starts auto-hidden: click a tab to open it, it closes again when the mouse leaves.
- On laptop screens (< 1700 px wide) Project Browser and Properties share one column as tabs.

## App icon
`assets/swmmstudio.ico` (exe icon) and `assets/swmmstudio.png` (window icon) are drawn by `assets/make_icon.py` (original design: water drop, open channel, node line). The Windows workflow passes the .ico to PyInstaller with `--icon`.

## 3D solids, IFC, profile sheet, take-off

- **STEP solids** (BIM tab): colored OpenCASCADE solids per channel segment, chamber, outfall and reservoir (`cadquery-ocp`, optional).
- **IFC4**: one IfcPipeSegment per parallel unit, with Pset `SWMMStudio_Precast` (type, units, wall height, ADD / CUT).
- **Profile sheet**: longitudinal profile PDF + DXF + CSV from a chosen node downstream (ground, top, invert, max HGL).
- **3D view**: "Capacity colors" shows channels by Q/Qfull (green / orange / red).
- **Channel profile editor** (select a channel > Properties > *Edit profile*): drag the handles for width and height, edit length, wall thickness (tapered), base, haunch, cast extension, sand bedding, rebar, unit length and joint. Choose **precast** or **conventional cast-in-place**.
- **Node elevations**: select a node to edit the bed and top EL of every connected channel, match tops (highest / lowest / same as a channel), match bed to another node, or set the bed by slope.
- **Concrete take-off** (BIM tab): concrete (precast / cast in place), joints (count, sealant, grout), formwork, rebar, sand bedding, chambers. Thickness, rebar and joint defaults are assumptions; replace them with manufacturer or structural design data.

## Road design, PDF / CAD import, fast DXF

- **Insert > Road design**: edit the road cross-section (ROW) strip by strip (median, asphalt, kerb, paving, garden, channel strip, ...), see the channel drawn in its strip (red = it does not fit), and apply to a road: pavement width, cross slope, shoulder and the channel offset from the centreline.
- Build your own: edit the table, or **New road...** from typed XY points or from a centreline layer in a DXF.
- **From CAD (DXF) / From PDF**: reads the row of horizontal dimension numbers of a cross-section drawing (PDF text must be real text, not outlines). Strip kinds are only a guess from the current template; check them.
- **Channel profile editor > Read dimensions from PDF / DXF**: guesses width, height, wall (top and base), slab and bedding from the dimension numbers of a precast detail. It is a guess to check against the drawing.
- **Rust extension (optional)** in `rust/`: streams huge DXF files and drops the blocks / objects the importer never reads. On a 134 MB masterplan: layer scan 0.2 s (was ~18 s) and CAD import 11 s (was 85 s), with identical results. Without it the app uses ezdxf as before.


## Scenarios, calibration, DEM terrain, package, rain/flow animation
![Scenario manager](docs/screenshot-scenarios.png)

- **Analyze > Studies > Scenario manager**: save the current model as a named scenario, run all, compare outfall peak/volume, flooding, over/near-capacity channels, max Q/Qfull, length, concrete and joints side by side (deltas vs the first scenario, green = better). Restore a scenario or export the comparison to CSV. Stored in `<model>.scenarios/`.
![Calibration](docs/screenshot-calibration.png)

- **Analyze > Studies > Calibration**: load observed CSV (time as hours or date-time, value), pick a channel flow or node depth, scale subcatchment width / imperviousness / slope, Manning n, depression storage, infiltration, conduit n and rainfall with multipliers, Run, and read NSE, RMSE, PBIAS, R2, KGE, peak error and peak timing. "Apply to model" writes the multipliers (undoable). Rainfall is scaled through the TIMESERIES values (the gage SCF only corrects snow in SWMM). No automatic optimiser.
![Ground from DEM](docs/screenshot-dem.png)

- **Insert > Terrain > Ground from DEM**: GeoTIFF, ASCII grid, XYZ or DXF points; sets node ground elevations and feeds the 3D terrain (colour by elevation + hillshade). The DEM path is saved in the .road.json. Watershed delineation from a DEM is not included.
- **Manage > Package project / Open package**: zip of model, road data, scenarios sidecars, backdrops (and optionally results).
![3D view with terrain, rain and flow particles](docs/screenshot-3d-rain.png)

- **3D view**: Terrain, Rain and Flow particles checkboxes; rain intensity follows the model rain series during the animation; beads move along channels with the simulated velocity and flow direction.


![Road design](docs/screenshot-road.png)

Screenshots use the bundled sample (`contoh_kawasan.inp`) with a made-up design storm and terrain.

## Families (Road / Channel / Raise)

**Insert → Family Manager.** A *type* is edited once and every instance follows (Revit style).
- **Road**: ROW cross-section (median, asphalt, kerb, paving, garden, channel strip, utility slope), left and right can differ, width 0 = strip absent. Drawn to scale in the 2D view; channels that clash with the sidewalk or the utility strip are painted red.
- **Channel**: section parameters (wall, base, rebar, joint, precast or cast-in-place).
- **Raise**: wall-top rule (road / ground / absolute + extra height).

## Revit-style views (Manage tab)
- **Family schedule**: all channels with family types, phase, size, ROW class and clashes; sort, filter, save CSV.
- **Color by parameter**: color channels by type, phase, size, ROW class or clash; tick values to filter; set Phase (New / Existing / Demolished).
- **Section callout**: true-scale ROW cross-section with the channels cut at a road station.
- **Type Selector**: Properties panel, "Family types" group.
- **Warning list**: ROW clashes tab in the Problems panel. Design options = Scenario manager.

## Roads: draw, edit, delete
- **+ Road** tool (2D map, or Drainage tab > Road): click the centreline, Enter / right-click to finish, then fill the width form (median, road, kerb, sidewalk, landscape, drain strip, utility; left and right can differ, 0 = absent).
- **Edit road widths** and **Delete road** are in the Drainage tab; the **Delete** tool also removes a road (click on its strip) and a catchment.
- CAD import keeps arcs (polyline bulges) as smooth curves; junction corners of the ROW strips are rounded like CAD fillets (`row_sections.FILLET_R`).
