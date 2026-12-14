# Drawing module — command reference

Type a command (or its alias) in the command line at the bottom of the **Drawing** tab and press `Enter` or `Space`; or click the same command in the ribbon **Draw** tab. `Enter`/`Space` on an empty line repeats the last command, `Esc` cancels, right-click = shortcut menu.

Point input: click, `x,y`, `@dx,dy`, `@dist<angle`, or a plain distance (direct distance entry toward the cursor). Osnap overrides can be typed at a point prompt: `END MID CEN INT PER TAN NEA QUA NOD INS`.


## Draw

| Command | Aliases |
|---|---|
| `ARC` | `A` |
| `BLOCK` | `B` |
| `BOUNDARY` | `BO` |
| `CIRCLE` | `C` |
| `DIVIDE` | `DIV` |
| `DONUT` | `DO` |
| `ELLIPSE` | `EL` |
| `HATCH` | `BHATCH`, `GRADIENT`, `H` |
| `INSERT` | `DDINSERT`, `I` |
| `LINE` | `L` |
| `MEASURE` | `ME` |
| `PLINE` | `PL` |
| `POINT` | `PO` |
| `POLYGON` | `POL` |
| `RAY` | — |
| `RECTANG` | `REC`, `RECTANGLE` |
| `SPLINE` | `SPL` |
| `XLINE` | `XL` |

## Modify

| Command | Aliases |
|---|---|
| `ALIGN` | `AL` |
| `ARRAY` | `AR`, `ARRAYPOLAR`, `ARRAYRECT` |
| `BREAK` | `BR` |
| `BREAKATPOINT` | — |
| `CHAMFER` | `CHA` |
| `COPY` | `CO`, `CP` |
| `ERASE` | `DEL`, `E` |
| `EXPLODE` | `X` |
| `EXTEND` | `EX` |
| `FILLET` | `F` |
| `JOIN` | `J` |
| `LENGTHEN` | `LEN` |
| `MATCHPROP` | `MA` |
| `MIRROR` | `MI` |
| `MOVE` | `M` |
| `OFFSET` | `O` |
| `OVERKILL` | — |
| `PEDIT` | `PE` |
| `ROTATE` | `RO` |
| `SCALE` | `SC` |
| `STRETCH` | `S` |
| `TRIM` | `TR` |

## Annotation

| Command | Aliases |
|---|---|
| `DIMALIGNED` | `DAL`, `DIMALI` |
| `DIMANGULAR` | `DAN`, `DIMANG` |
| `DIMBASELINE` | `DBA` |
| `DIMCONTINUE` | `DCO` |
| `DIMDIAMETER` | `DDI`, `DIMDIA` |
| `DIMLINEAR` | `DIMLIN`, `DLI` |
| `DIMRADIUS` | `DIMRAD`, `DRA` |
| `DIMSTYLE` | `D`, `DDIM` |
| `LEADER` | `LE`, `MLD`, `MLEADER`, `QLEADER` |
| `MTEXT` | `MT`, `T` |
| `TEXT` | `DT`, `DTEXT` |
| `TEXTEDIT` | `DDEDIT`, `ED` |

## Layer

| Command | Aliases |
|---|---|
| `LAYDEL` | — |
| `LAYER` | `LA`, `LAYERP` |
| `LAYFRZ` | — |
| `LAYISO` | — |
| `LAYLCK` | — |
| `LAYMCUR` | `LAYCUR` |
| `LAYOFF` | — |
| `LAYON` | — |
| `LAYTHW` | — |
| `LAYULK` | — |
| `LAYUNISO` | — |

## Properties

| Command | Aliases |
|---|---|
| `COLOR` | `COL` |
| `LINETYPE` | `LT` |
| `LTSCALE` | `LTS` |
| `LWEIGHT` | `LW` |
| `PROPERTIES` | `CH`, `MO`, `PR`, `PROPS` |

## Inquiry

| Command | Aliases |
|---|---|
| `AREA` | `AA` |
| `DIST` | `DI` |
| `ID` | — |
| `LIST` | `LI`, `LS` |

## View

| Command | Aliases |
|---|---|
| `PAN` | `P` |
| `REGEN` | `R`, `RE`, `REDRAW` |
| `ZOOM` | `Z` |

## Select

| Command | Aliases |
|---|---|
| `SELECTALL` | — |

## Utility

| Command | Aliases |
|---|---|
| `COPYCLIP` | — |
| `CUTCLIP` | — |
| `PASTECLIP` | — |
| `PURGE` | `PU` |
| `REDO` | — |
| `UNDO` | `U` |

## File

| Command | Aliases |
|---|---|
| `NEW` | `QNEW` |
| `OPEN` | — |
| `PLOT` | `EXP`, `EXPORT`, `PRINT` |
| `QSAVE` | `SAVE` |
| `SAVEAS` | — |

## Settings

| Command | Aliases |
|---|---|
| `DSETTINGS` | `DDOSNAP`, `DS`, `OSETTINGS`, `SE` |
| `DYN` | — |
| `GRID` | `GR` |
| `HELP` | `?` |
| `LWDISPLAY` | `LWT` |
| `ORTHO` | — |
| `OSNAP` | `OS` |
| `POLAR` | — |
| `SNAP` | `SN` |

## SWMM

| Command | Aliases |
|---|---|
| `BACKDROP` | `SWMMBACKDROP` |
| `FROMMODEL` | — |
| `TOMODEL` | — |

## Function keys

| Key | Action |
|---|---|
| F1 | command list |
| F3 | Object snap on/off |
| F7 | Grid |
| F8 | Ortho |
| F9 | Snap to grid |
| F10 | Polar tracking |
| F12 | Dynamic input |
| Ctrl+Z / Ctrl+Y | Undo / Redo |
| Ctrl+C / Ctrl+X / Ctrl+V | COPYCLIP / CUTCLIP / PASTECLIP |
| Ctrl+A | Select all |
| Ctrl+S / Ctrl+O / Ctrl+N | Save / Open / New drawing |
| Ctrl+P | Plot (PDF / PNG) |
| Delete | ERASE selection |
| Middle mouse drag / wheel / double-click | Pan / zoom / zoom extents |

Selection: click, window (drag left→right = fully inside), crossing (drag right→left = touching), `Shift` to remove. Select first, then run a command (noun-verb) is supported. Grips: select an object, click a blue grip, move, click again.

## Not (yet) implemented — be aware

3D modelling/UCS/viewports/layouts/paper space, xrefs, dynamic blocks and attributes editing, tables, MLINE/MLEDIT, SPLINEDIT, REVCLOUD/WIPEOUT, hatch gradients and associative hatch/dimensions, object-snap tracking (OTRACK), fence/lasso selection, TRIM/EXTEND "Edge/Project" modes, FILLET/CHAMFER between non-line objects, ARRAY along a path, and CTB/plot styles. DWG files are opened via the same reader as the CAD import (needs the ODA File Converter); saving is DXF only.

