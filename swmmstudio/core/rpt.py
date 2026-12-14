"""Pembaca .rpt SWMM: ambil tabel ringkasan utama sebagai list baris (token)."""
import re

TABLES = {
    "Node Depth Summary": ["Node", "Type", "Avg Depth", "Max Depth", "Max HGL", "Day", "Time", "Reported Max Depth"],
    "Node Flooding Summary": ["Node", "Hrs Flooded", "Max Rate", "Day", "Time", "Total Flood Vol", "Max Ponded Vol"],
    "Link Flow Summary": ["Link", "Type", "Max Flow", "Day", "Time", "Max Velocity", "Max/Full Flow", "Max/Full Depth"],
    "Conduit Surcharge Summary": ["Conduit", "Hrs Both Ends Full", "Hrs Upstream Full", "Hrs Dnstream Full",
                                  "Hrs Above Normal Flow", "Hrs Capacity Limited"],
}


def read_rpt(path: str) -> dict[str, list[list[str]]]:
    lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    out: dict[str, list[list[str]]] = {}
    for title in TABLES:
        for i, ln in enumerate(lines):
            if ln.strip() == title:
                j = i + 1
                while j < len(lines) and not lines[j].strip().startswith("---"):
                    j += 1
                # header dua baris -> data dimulai setelah garis putus-putus ke-2
                j += 1
                while j < len(lines) and not lines[j].strip().startswith("---"):
                    j += 1
                rows, j = [], j + 1
                while j < len(lines) and lines[j].strip() and not lines[j].strip().startswith("***"):
                    rows.append(lines[j].split())
                    j += 1
                out[title] = rows
                break
    return out


def errors_and_warnings(path: str) -> list[str]:
    return [l.strip() for l in open(path, encoding="utf-8", errors="replace")
            if re.search(r"\bERROR\b|WARNING", l)]
