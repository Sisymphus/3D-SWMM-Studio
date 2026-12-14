# Third-party components

| Component | Use | License |
|---|---|---|
| EPA SWMM 5.2.4 (`lib/swmm5.dll`, `help/*.chm`) | hydraulic/hydrologic solver and help files, © U.S. EPA | Public domain (U.S. government work). Source: https://github.com/USEPA/Stormwater-Management-Model |
| Microsoft Visual C++ OpenMP runtime (`lib/vcomp140.dll`) | required by swmm5.dll | Microsoft redistributable |
| PySide6 (Qt for Python) | GUI | LGPLv3 |
| ezdxf | DXF/DWG reading and writing | MIT |
| shapely | geometry operations | BSD-3-Clause |
| networkx | graph routines | BSD-3-Clause |
| numpy | numerics | BSD-3-Clause |
| ifcopenshell | IFC export/import | LGPLv3 |
| mcp | Model Context Protocol server | MIT |
| Pillow | image loading, GIF export | HPND (PIL license) |
| pypdfium2 / PDFium | PDF rendering for backdrops | Apache-2.0 / BSD-3-Clause |

Optional, not bundled: **ffmpeg** (user-installed, for MP4 export) — its own license applies.

SWMM Studio is an independent project and is not affiliated with or endorsed by the U.S. EPA, Autodesk or buildingSMART.
"Revit" is a trademark of Autodesk, Inc.; "IFC" is a buildingSMART standard.
