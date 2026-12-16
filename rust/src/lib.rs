//! swmm_rs: streaming DXF slimmer for SWMM Studio.
//! Huge CAD files are mostly BLOCKS and OBJECTS that the importer never reads. `slim_dxf` copies the raw bytes of everything the importer needs
//! (HEADER, CLASSES, TABLES, every ENTITIES record, the blocks that are really referenced) and drops the rest, so ezdxf only parses a small file.
use pyo3::exceptions::PyIOError;
use pyo3::prelude::*;
use pyo3::types::PyDict;
use std::collections::{HashMap, HashSet};
use std::fs;
use std::io::Write;

/// One DXF group (code line + value line) as byte ranges into the file buffer.
struct Pair<'a> {
    code: &'a [u8],
    val: &'a [u8],
    start: usize,
    end: usize,
}

fn trim(b: &[u8]) -> &[u8] {
    let mut s = 0;
    let mut e = b.len();
    while s < e && (b[s] == b' ' || b[s] == b'\t' || b[s] == b'\r') { s += 1; }
    while e > s && (b[e - 1] == b' ' || b[e - 1] == b'\t' || b[e - 1] == b'\r') { e -= 1; }
    &b[s..e]
}

fn next_line(buf: &[u8], pos: usize) -> Option<(&[u8], usize)> {
    if pos >= buf.len() { return None; }
    let rest = &buf[pos..];
    match rest.iter().position(|&c| c == b'\n') {
        Some(i) => Some((&rest[..i], pos + i + 1)),
        None => Some((rest, buf.len())),
    }
}

fn next_pair(buf: &[u8], pos: usize) -> Option<Pair<'_>> {
    let (c, p1) = next_line(buf, pos)?;
    let (v, p2) = next_line(buf, p1)?;
    Some(Pair { code: trim(c), val: trim(v), start: pos, end: p2 })
}

fn dec(b: &[u8]) -> String {
    match std::str::from_utf8(b) {
        Ok(s) => s.to_string(),
        Err(_) => b.iter().map(|&c| c as char).collect(), // cp1252 ~ latin1 for layer names
    }
}

/// A record starts at a group code 0 and runs to the next code 0.
struct Rec {
    start: usize,
    end: usize,
    ty: Vec<u8>,
    layer: Vec<u8>,
    name: Vec<u8>, // code 2 (INSERT / DIMENSION block name, BLOCK name)
    attribs: bool, // INSERT with code 66 = 1
}

struct Unit { // parent record plus the VERTEX / ATTRIB / SEQEND records that belong to it
    start: usize,
    end: usize,
    ty: Vec<u8>,
    layer: Vec<u8>,
    refs: Option<Vec<u8>>,
}

struct Block { name: Vec<u8>, head: (usize, usize), tail: (usize, usize), units: Vec<Unit> }

/// Splits [from, to) into records.
fn records(buf: &[u8], from: usize, to: usize) -> Vec<Rec> {
    let mut out: Vec<Rec> = Vec::new();
    let mut pos = from;
    while pos < to {
        let p = match next_pair(buf, pos) { Some(p) => p, None => break };
        if p.code == b"0" {
            out.push(Rec { start: p.start, end: p.end, ty: p.val.to_vec(), layer: Vec::new(), name: Vec::new(), attribs: false });
        } else if let Some(r) = out.last_mut() {
            r.end = p.end;
            if p.code == b"8" && r.layer.is_empty() { r.layer = p.val.to_vec(); }
            else if p.code == b"2" && r.name.is_empty() { r.name = p.val.to_vec(); }
            else if p.code == b"66" && p.val == b"1" { r.attribs = true; }
        }
        pos = p.end;
    }
    out
}

fn units(recs: Vec<Rec>) -> Vec<Unit> {
    let mut out: Vec<Unit> = Vec::new();
    for r in recs {
        let child = matches!(r.ty.as_slice(), b"VERTEX" | b"ATTRIB" | b"SEQEND");
        if child && !out.is_empty() {
            out.last_mut().unwrap().end = r.end;
            continue;
        }
        let refs = if matches!(r.ty.as_slice(), b"INSERT" | b"DIMENSION") && !r.name.is_empty() { Some(r.name.clone()) } else { None };
        let _ = r.attribs;
        out.push(Unit { start: r.start, end: r.end, ty: r.ty, layer: r.layer, refs });
    }
    out
}

struct Dxf { sections: Vec<(Vec<u8>, usize, usize, usize, usize)>, eol: &'static [u8] } // name, whole start, whole end, body start, body end

fn parse_sections(buf: &[u8]) -> Dxf {
    let eol: &'static [u8] = if buf.iter().take(200).any(|&c| c == b'\r') { b"\r\n" } else { b"\n" };
    let mut secs = Vec::new();
    let mut pos = 0;
    while let Some(p) = next_pair(buf, pos) {
        if p.code == b"0" && p.val == b"SECTION" {
            if let Some(n) = next_pair(buf, p.end) {
                let name = n.val.to_vec();
                let body_start = n.end;
                let mut q = body_start;
                let mut body_end = buf.len();
                let mut whole_end = buf.len();
                while let Some(x) = next_pair(buf, q) {
                    if x.code == b"0" && x.val == b"ENDSEC" { body_end = x.start; whole_end = x.end; break; }
                    q = x.end;
                }
                secs.push((name, p.start, whole_end, body_start, body_end));
                pos = whole_end;
                continue;
            }
        }
        pos = p.end;
    }
    Dxf { sections: secs, eol }
}

fn parse_blocks(buf: &[u8], from: usize, to: usize) -> Vec<Block> {
    let mut blocks: Vec<Block> = Vec::new();
    let recs = records(buf, from, to);
    let mut cur: Option<Block> = None;
    let mut pending: Vec<Rec> = Vec::new();
    let flush = |pending: &mut Vec<Rec>, cur: &mut Option<Block>| {
        if let Some(b) = cur.as_mut() { b.units = units(std::mem::take(pending)); }
    };
    for r in recs {
        match r.ty.as_slice() {
            b"BLOCK" => { cur = Some(Block { name: r.name.clone(), head: (r.start, r.end), tail: (0, 0), units: Vec::new() }); pending.clear(); }
            b"ENDBLK" => {
                flush(&mut pending, &mut cur);
                if let Some(mut b) = cur.take() { b.tail = (r.start, r.end); blocks.push(b); }
            }
            _ => pending.push(r),
        }
    }
    blocks
}

fn find<'a>(d: &'a Dxf, name: &[u8]) -> Option<&'a (Vec<u8>, usize, usize, usize, usize)> { d.sections.iter().find(|s| s.0 == name) }

/// Entity counts per layer and type in the ENTITIES section: [(layer, type, count)].
#[pyfunction]
fn scan_layers(path: &str) -> PyResult<Vec<(String, String, usize)>> {
    let buf = fs::read(path).map_err(|e| PyIOError::new_err(e.to_string()))?;
    let d = parse_sections(&buf);
    let mut cnt: HashMap<(Vec<u8>, Vec<u8>), usize> = HashMap::new();
    if let Some(s) = find(&d, b"ENTITIES") {
        for u in units(records(&buf, s.3, s.4)) { *cnt.entry((u.layer, u.ty)).or_insert(0) += 1; }
    }
    let mut v: Vec<_> = cnt.into_iter().map(|((l, t), n)| (dec(&l), dec(&t), n)).collect();
    v.sort();
    Ok(v)
}

/// Writes a reduced DXF: all ENTITIES (or only `layers`), only the blocks they reference (transitively), no OBJECTS unless keep_objects.
#[pyfunction]
#[pyo3(signature = (src, dst, layers=None, keep_objects=false))]
fn slim_dxf<'py>(py: Python<'py>, src: &str, dst: &str, layers: Option<Vec<String>>, keep_objects: bool) -> PyResult<Bound<'py, PyDict>> {
    let buf = fs::read(src).map_err(|e| PyIOError::new_err(e.to_string()))?;
    let d = parse_sections(&buf);
    let eol = d.eol;
    let want: Option<HashSet<String>> = layers.map(|l| l.into_iter().collect());
    let ents = find(&d, b"ENTITIES").ok_or_else(|| PyIOError::new_err("no ENTITIES section (not an ASCII DXF?)"))?;
    let all = units(records(&buf, ents.3, ents.4));
    let total = all.len();
    let blocks = match find(&d, b"BLOCKS") { Some(s) => parse_blocks(&buf, s.3, s.4), None => Vec::new() };
    let idx: HashMap<&[u8], usize> = blocks.iter().enumerate().map(|(i, b)| (b.name.as_slice(), i)).collect();
    let is_wanted = |u: &Unit| want.as_ref().map_or(true, |w| w.contains(&dec(&u.layer)));
    // a block "matters" if it holds an entity on a wanted layer, directly or through nested INSERTs: ezdxf-based importers explode such INSERTs
    let mut matters: Vec<bool> = blocks.iter().map(|b| b.units.iter().any(|u| is_wanted(u))).collect();
    loop {
        let mut changed = false;
        for (i, b) in blocks.iter().enumerate() {
            if matters[i] { continue; }
            if b.units.iter().any(|u| u.refs.as_ref().and_then(|r| idx.get(r.as_slice())).map_or(false, |&j| matters[j])) { matters[i] = true; changed = true; }
        }
        if !changed { break; }
    }
    let kept: Vec<&Unit> = all.iter().filter(|u| is_wanted(u) || u.refs.as_ref().and_then(|r| idx.get(r.as_slice())).map_or(false, |&j| matters[j])).collect();

    let mut need: HashSet<usize> = HashSet::new();
    let mut stack: Vec<usize> = Vec::new();
    for u in &kept { if let Some(r) = &u.refs { if let Some(&i) = idx.get(r.as_slice()) { if need.insert(i) { stack.push(i); } } } }
    while let Some(i) = stack.pop() {
        for u in &blocks[i].units { if let Some(r) = &u.refs { if let Some(&j) = idx.get(r.as_slice()) { if need.insert(j) { stack.push(j); } } } }
    }

    let mut out: Vec<u8> = Vec::with_capacity(8 << 20);
    for name in [&b"HEADER"[..], b"CLASSES", b"TABLES"] {
        if let Some(s) = find(&d, name) { out.extend_from_slice(&buf[s.1..s.2]); if !out.ends_with(b"\n") { out.extend_from_slice(eol); } }
    }
    let w = |out: &mut Vec<u8>, s: &str| { out.extend_from_slice(s.as_bytes()); out.extend_from_slice(eol); };
    for l in ["  0", "SECTION", "  2", "BLOCKS"] { w(&mut out, l); }
    for (i, b) in blocks.iter().enumerate() {
        out.extend_from_slice(&buf[b.head.0..b.head.1]);
        if need.contains(&i) { for u in &b.units { out.extend_from_slice(&buf[u.start..u.end]); } }
        out.extend_from_slice(&buf[b.tail.0..b.tail.1]);
    }
    w(&mut out, "  0"); w(&mut out, "ENDSEC");
    for l in ["  0", "SECTION", "  2", "ENTITIES"] { w(&mut out, l); }
    for u in &kept { out.extend_from_slice(&buf[u.start..u.end]); }
    w(&mut out, "  0"); w(&mut out, "ENDSEC");
    if keep_objects { if let Some(s) = find(&d, b"OBJECTS") { out.extend_from_slice(&buf[s.1..s.2]); if !out.ends_with(b"\n") { out.extend_from_slice(eol); } } }
    w(&mut out, "  0"); w(&mut out, "EOF");
    fs::File::create(dst).and_then(|mut f| f.write_all(&out)).map_err(|e| PyIOError::new_err(e.to_string()))?;

    let r = PyDict::new(py);
    r.set_item("entities_total", total)?;
    r.set_item("entities_kept", kept.len())?;
    r.set_item("blocks_total", blocks.len())?;
    r.set_item("blocks_kept", need.len())?;
    r.set_item("bytes_in", buf.len())?;
    r.set_item("bytes_out", out.len())?;
    Ok(r)
}

#[pymodule]
fn swmm_rs(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(scan_layers, m)?)?;
    m.add_function(wrap_pyfunction!(slim_dxf, m)?)?;
    Ok(())
}
