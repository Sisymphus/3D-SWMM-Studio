"""Renderer 3D OpenGL (GLSL 1.20, jalan di OpenGL 2.1+ / driver software Mesa / opengl32sw bawaan Qt).

Fitur: smooth shading (normal dirata-ratakan di bidang landai, tajam di sudut), bayangan matahari (shadow map + PCF), cahaya hemisfer,
depth buffer sungguhan (tanpa artefak painter's algorithm), MSAA, air/dinding transparan terurut + highlight spekuler, fog atmosfer, langit gradasi,
garis tepi fitur (feature edges), backdrop raster sebagai tekstur di bidang tanah, garis backdrop DXF.
`GLRenderer` tidak bergantung widget: dipakai oleh QOpenGLWidget (live) dan oleh QOffscreenSurface+FBO (tes / ekspor).
"""
from __future__ import annotations
import math
import numpy as np
from PySide6.QtCore import Qt, Signal, QPointF, QRectF, QSize
from PySide6.QtGui import (QPainter, QColor, QFont, QMatrix4x4, QVector3D, QVector4D, QVector2D, QOpenGLContext, QOffscreenSurface, QSurfaceFormat, QImage)
from PySide6.QtOpenGL import QOpenGLShaderProgram, QOpenGLShader, QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat, QOpenGLTexture
from PySide6.QtOpenGLWidgets import QOpenGLWidget

GL_TRIANGLES, GL_LINES, GL_FLOAT = 0x0004, 0x0001, 0x1406
GL_DEPTH_TEST, GL_BLEND, GL_CULL_FACE, GL_POLYGON_OFFSET_FILL = 0x0B71, 0x0BE2, 0x0B44, 0x8037
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT = 0x4000, 0x0100
GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA = 0x0302, 0x0303
GL_LEQUAL, GL_LESS = 0x0203, 0x0201
GL_TEXTURE_2D, GL_TEXTURE0, GL_TEXTURE1 = 0x0DE1, 0x84C0, 0x84C1
GL_FRAMEBUFFER = 0x8D40
SUN = np.array([0.45, -0.55, 0.70]); SUN /= np.linalg.norm(SUN)

VS = """
attribute vec3 a_pos; attribute vec3 a_nrm; attribute vec4 a_col;
uniform mat4 u_vp; uniform mat4 u_lvp; uniform float u_vex;
varying vec3 v_pos; varying vec3 v_nrm; varying vec4 v_col; varying vec4 v_ls;
void main(){
  vec3 p = vec3(a_pos.xy, a_pos.z * u_vex); v_pos = p;
  v_nrm = normalize(vec3(a_nrm.xy, a_nrm.z / u_vex)); v_col = a_col;
  v_ls = u_lvp * vec4(p, 1.0); gl_Position = u_vp * vec4(p, 1.0);
}
"""
FS = """
uniform vec3 u_cam; uniform vec3 u_sun; uniform sampler2D u_shadow; uniform float u_shadow_on; uniform float u_trans; uniform vec3 u_fog; uniform float u_fog_k;
uniform float u_texel;
varying vec3 v_pos; varying vec3 v_nrm; varying vec4 v_col; varying vec4 v_ls;
float unpackd(vec4 c){ return dot(c, vec4(1.0, 1.0/255.0, 1.0/65025.0, 1.0/16581375.0)); }
float hash(vec3 p){ p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float shadow(vec3 n){
  if (u_shadow_on < 0.5) return 1.0;
  vec3 s = v_ls.xyz / v_ls.w * 0.5 + 0.5;
  if (s.x < 0.0 || s.x > 1.0 || s.y < 0.0 || s.y > 1.0 || s.z > 1.0) return 1.0;
  float bias = 0.0025 + 0.004 * (1.0 - clamp(dot(n, u_sun), 0.0, 1.0));
  float sum = 0.0;
  for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++) {
    float d = unpackd(texture2D(u_shadow, s.xy + vec2(float(i), float(j)) * u_texel));
    sum += (s.z - bias > d) ? 0.0 : 1.0;
  }
  return sum / 9.0;
}
void main(){
  vec3 n = normalize(v_nrm); vec3 V = normalize(u_cam - v_pos);
  if (dot(n, V) < 0.0) n = -n;
  float sh = shadow(n);
  float diff = max(dot(n, u_sun), 0.0);
  vec3 sky = vec3(0.62, 0.72, 0.86), grd = vec3(0.42, 0.40, 0.38);
  vec3 amb = mix(grd, sky, n.z * 0.5 + 0.5) * 0.46;
  vec3 fillDir = normalize(vec3(-u_sun.x, -u_sun.y, 0.35));
  float fill = max(dot(n, fillDir), 0.0) * 0.10;
  vec3 base = v_col.rgb;
  float g = hash(floor(v_pos * 18.0)); base *= 0.97 + 0.05 * g;      // butiran halus (beton)
  vec3 H = normalize(u_sun + V);
  float spec = pow(max(dot(n, H), 0.0), u_trans > 0.5 ? 90.0 : 28.0) * (u_trans > 0.5 ? 0.9 : 0.12);
  vec3 col = base * (amb + vec3(1.0, 0.96, 0.90) * diff * sh * 0.62 + fill) + vec3(spec) * sh;
  float a = v_col.a;
  if (u_trans > 0.5) { float fr = pow(1.0 - clamp(dot(n, V), 0.0, 1.0), 3.0); a = clamp(a + fr * 0.35, 0.0, 0.95); col = mix(col, sky, fr * 0.35); }
  col = col / (1.0 + 0.12 * col);
  float dist = length(u_cam - v_pos); float f = clamp(1.0 - exp(-dist * u_fog_k), 0.0, 0.65);
  col = mix(col, u_fog, f);
  gl_FragColor = vec4(col, a);
}
"""
VS_SH = """
attribute vec3 a_pos; uniform mat4 u_lvp; uniform float u_vex; varying float v_d;
void main(){ vec4 c = u_lvp * vec4(a_pos.xy, a_pos.z * u_vex, 1.0); v_d = c.z / c.w * 0.5 + 0.5; gl_Position = c; }
"""
FS_SH = """
varying float v_d;
vec4 packd(float d){ vec4 enc = vec4(1.0, 255.0, 65025.0, 16581375.0) * clamp(d, 0.0, 0.99999); enc = fract(enc); enc -= enc.yzww * vec4(1.0/255.0, 1.0/255.0, 1.0/255.0, 0.0); return enc; }
void main(){ gl_FragColor = packd(v_d); }
"""
VS_L = """
attribute vec3 a_pos; attribute vec4 a_col; uniform mat4 u_vp; uniform float u_vex; varying vec4 v_col;
void main(){ v_col = a_col; gl_Position = u_vp * vec4(a_pos.xy, a_pos.z * u_vex, 1.0); }
"""
FS_L = "varying vec4 v_col; void main(){ gl_FragColor = v_col; }"
VS_T = """
attribute vec3 a_pos; attribute vec2 a_uv; uniform mat4 u_vp; uniform float u_vex; varying vec2 v_uv;
void main(){ v_uv = a_uv; gl_Position = u_vp * vec4(a_pos.xy, a_pos.z * u_vex, 1.0); }
"""
FS_T = "uniform sampler2D u_tex; uniform float u_op; varying vec2 v_uv; void main(){ vec4 c = texture2D(u_tex, v_uv); gl_FragColor = vec4(c.rgb, c.a * u_op); }"
VS_SKY = "attribute vec2 a_pos; varying float v_y; void main(){ v_y = a_pos.y * 0.5 + 0.5; gl_Position = vec4(a_pos, 0.9999, 1.0); }"
FS_SKY = "uniform vec3 u_top; uniform vec3 u_hor; uniform vec3 u_low; uniform float u_h; varying float v_y; void main(){ float t = clamp((v_y - u_h) / (1.0 - u_h), 0.0, 1.0); vec3 c = v_y > u_h ? mix(u_hor, u_top, pow(t, 0.6)) : mix(u_hor, u_low, clamp((u_h - v_y) * 3.0, 0.0, 1.0)); gl_FragColor = vec4(c, 1.0); }"


def _u(p, name, v):
    loc = p.uniformLocation(name)
    if isinstance(v, bool): p.setUniformValue1i(loc, int(v))
    elif isinstance(v, int): p.setUniformValue1i(loc, v)
    elif isinstance(v, float): p.setUniformValue1f(loc, v)
    else: p.setUniformValue(loc, v)


def _mat(a):
    return QMatrix4x4(*[float(x) for x in np.asarray(a, float).reshape(16)])


def perspective(fovy, aspect, n, f):
    t = 1.0 / math.tan(fovy / 2); M = np.zeros((4, 4)); M[0, 0] = t / aspect; M[1, 1] = t; M[2, 2] = (f + n) / (n - f); M[2, 3] = 2 * f * n / (n - f); M[3, 2] = -1; return M


def ortho(l, r, b, t, n, f):
    M = np.eye(4); M[0, 0] = 2 / (r - l); M[1, 1] = 2 / (t - b); M[2, 2] = -2 / (f - n); M[0, 3] = -(r + l) / (r - l); M[1, 3] = -(t + b) / (t - b); M[2, 3] = -(f + n) / (f - n); return M


def look_at(pos, r, u, f):
    M = np.eye(4); M[0, :3], M[1, :3], M[2, :3] = r, u, -f
    M[0, 3], M[1, 3], M[2, 3] = -r @ pos, -u @ pos, f @ pos; return M


# ------------------------------------------------------------------ mesh
def smooth_mesh(tris: np.ndarray, cols: np.ndarray, crease_deg=38.0):
    """tris (T,3,3), cols (T,4) -> (pos (3T,3), nrm (3T,3), col (3T,4)) dengan normal dirata-ratakan antar-bidang landai."""
    T = len(tris)
    if T == 0: return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.float32), np.zeros((0, 4), np.float32)
    fn = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]); ln = np.linalg.norm(fn, axis=1); ln[ln < 1e-12] = 1e-12; fnu = fn; fn = fn / ln[:, None]
    P = tris.reshape(-1, 3); scale = max(float(np.ptp(P, axis=0).max()), 1.0); q = np.round(P / (scale * 1e-6)).astype(np.int64)
    key = (q[:, 0] * 73856093) ^ (q[:, 1] * 19349663) ^ (q[:, 2] * 83492791); _u, ids = np.unique(key, return_inverse=True)
    fnr = np.repeat(fn, 3, axis=0); ref = np.zeros((len(_u), 3)); ref[ids] = fnr               # referensi arah per titik (konsistensi winding)
    sgn = np.sign((fnr * ref[ids]).sum(1)); sgn[sgn == 0] = 1
    acc = np.zeros((len(_u), 3)); np.add.at(acc, ids, np.repeat(fnu, 3, axis=0) * sgn[:, None])
    vn = acc[ids]; l2 = np.linalg.norm(vn, axis=1); l2[l2 < 1e-12] = 1e-12; vn = vn / l2[:, None]
    vn = vn * np.sign((vn * fnr).sum(1) + 1e-12)[:, None]
    use = np.abs((vn * fnr).sum(1)) > math.cos(math.radians(crease_deg))
    nrm = np.where(use[:, None], vn, fnr)
    return P.astype(np.float32), nrm.astype(np.float32), np.repeat(cols, 3, axis=0).astype(np.float32)


def feature_edges(tris: np.ndarray, angle_deg=34.0, include_boundary=True):
    """-> ndarray (E,2,3): sisi tajam (sudut > angle) dan sisi batas."""
    T = len(tris)
    if T == 0: return np.zeros((0, 2, 3))
    fn = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]); ln = np.linalg.norm(fn, axis=1); ok = ln > 1e-12; fn[ok] /= ln[ok, None]
    P = tris.reshape(-1, 3); scale = max(float(np.ptp(P, axis=0).max()), 1.0); q = np.round(P / (scale * 1e-6)).astype(np.int64)
    key = (q[:, 0] * 73856093) ^ (q[:, 1] * 19349663) ^ (q[:, 2] * 83492791); _u, vid = np.unique(key, return_inverse=True); vid = vid.reshape(T, 3)
    a = np.concatenate([vid[:, 0], vid[:, 1], vid[:, 2]]); b = np.concatenate([vid[:, 1], vid[:, 2], vid[:, 0]]); face = np.concatenate([np.arange(T)] * 3); k = np.where(a < b, a, b).astype(np.int64) * (len(_u) + 1) + np.where(a < b, b, a)
    order = np.argsort(k, kind="stable"); ks = k[order]; fs = face[order]; idx = np.arange(len(ks)); first = np.r_[True, ks[1:] != ks[:-1]]; starts = idx[first]; counts = np.diff(np.r_[starts, len(ks)])
    sel = []; cosA = math.cos(math.radians(angle_deg))
    for st, cn in zip(starts.tolist(), counts.tolist()) if False else []: pass
    f0 = fs[starts]; sel_b = counts == 1
    two = counts == 2; f1 = np.where(two, fs[np.minimum(starts + 1, len(fs) - 1)], f0)
    sharp = two & (np.abs((fn[f0] * fn[f1]).sum(1)) < cosA)
    keep = sharp | (sel_b if include_boundary else np.zeros_like(sel_b))
    eo = order[starts[keep]]; A = P[(eo % (3 * T))];
    # titik ujung: sisi i dari segitiga f: (tri[f][i], tri[f][(i+1)%3]); i = eo // T
    which = eo // T; fidx = eo % T; p0 = tris[fidx, which]; p1 = tris[fidx, (which + 1) % 3]
    return np.stack([p0, p1], axis=1)


class GLRenderer:
    def __init__(self):
        self.ok = False; self.err = ""; self.sig = None; self.nopaque = 0; self.shadow_size = 2048

    # ---- init (konteks harus current)
    def init(self):
        ctx = QOpenGLContext.currentContext(); self.gl = ctx.functions()
        def prog(vs, fs):
            p = QOpenGLShaderProgram(); ok1 = p.addShaderFromSourceCode(QOpenGLShader.Vertex, vs); ok2 = p.addShaderFromSourceCode(QOpenGLShader.Fragment, fs)
            if not (ok1 and ok2 and p.link()): raise RuntimeError("shader: " + p.log())
            return p
        self.pm = prog(VS, FS); self.ps = prog(VS_SH, FS_SH); self.pl = prog(VS_L, FS_L); self.pt = prog(VS_T, FS_T); self.psky = prog(VS_SKY, FS_SKY)
        self.buf = {k: QOpenGLBuffer(QOpenGLBuffer.VertexBuffer) for k in ("opq", "trn", "edge", "line", "ground", "dxf", "sky", "tex")}
        for b in self.buf.values(): b.create()
        self.counts = {k: 0 for k in self.buf}; self.textures = []; self.shadow_fbo = None; self.ok = True

    # ---- upload
    def _fill(self, key, arr):
        b = self.buf[key]; b.bind(); data = np.ascontiguousarray(arr, dtype=np.float32); b.allocate(data.tobytes(), data.nbytes); b.release()

    def set_scene(self, scene, owner):
        """Bangun buffer statis dari Scene (quad bernilai warna RGBA 0-255)."""
        Q = np.array(scene.quads, float) if scene.quads else np.zeros((0, 4, 3)); C = np.array(scene.base, float) if scene.base else np.zeros((0, 4))
        tris = np.concatenate([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]]) if len(Q) else np.zeros((0, 3, 3)); cols = np.concatenate([C, C]) if len(Q) else np.zeros((0, 4))
        # buang segitiga degenerat (kipas dari poligon)
        if len(tris):
            ar = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1); k = ar > 1e-10; tris, cols = tris[k], cols[k]
        # warna dasar bebas efek shading lama: _shade sudah mengalikan; kembalikan ke terang rata dengan membagi? -> pakai warna apa adanya tetapi dinaikkan
        opq = cols[:, 3] >= 250
        t_o, c_o = tris[opq], cols[opq] / 255.0; self.t_trn, c_trn = tris[~opq], cols[~opq] / 255.0
        P, N, Cc = smooth_mesh(t_o, c_o); self._opq_tris = t_o
        self._fill("opq", np.hstack([P, N, Cc])); self.counts["opq"] = len(P)
        self.c_trn = c_trn; self.trn_static = (self.t_trn, c_trn)
        E = feature_edges(t_o); self._fill("edge", np.hstack([E.reshape(-1, 3), np.tile([0.16, 0.18, 0.22, 0.85], (len(E) * 2, 1))]) if len(E) else np.zeros((0, 7))); self.counts["edge"] = len(E) * 2
        # garis dari scene.lines (list pts, rgba, width) digabung per segmen
        segs = []
        for pts, rgba, w in scene.lines:
            pts = np.asarray(pts, float); col = np.array(rgba, float) / 255.0
            for i in range(len(pts) - 1): segs.append(np.hstack([pts[i], col])); segs.append(np.hstack([pts[i + 1], col]))
        self._fill("line", np.array(segs) if segs else np.zeros((0, 7))); self.counts["line"] = len(segs)
        allv = np.concatenate([t_o.reshape(-1, 3), self.t_trn.reshape(-1, 3)]) if (len(t_o) + len(self.t_trn)) else np.zeros((1, 3))
        self.bmin, self.bmax = allv.min(axis=0), allv.max(axis=0)
        x0, y0, x1, y1 = owner.extent; zg = owner.ground_z; ext = max(x1 - x0, y1 - y0) * 0.9 + 1.0; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        gq = np.array([[cx - ext, cy - ext, zg], [cx + ext, cy - ext, zg], [cx + ext, cy + ext, zg], [cx - ext, cy + ext, zg]]); self.ground_q = gq
        step = owner.grid_step; gx = np.arange(math.floor((cx - ext) / step) * step, cx + ext + step, step); gy = np.arange(math.floor((cy - ext) / step) * step, cy + ext + step, step)
        gl = []; gc = np.array([0.62, 0.66, 0.72, 0.55])
        for x in gx: gl += [np.hstack([[x, gy[0], zg], gc]), np.hstack([[x, gy[-1], zg], gc])]
        for y in gy: gl += [np.hstack([[gx[0], y, zg], gc]), np.hstack([[gx[-1], y, zg], gc])]
        self._fill("ground", np.array(gl)); self.counts["ground"] = len(gl)
        self.sig = id(scene); self._bd_sig = None

    def set_backdrops(self, owner):
        """Tekstur raster + garis DXF di bidang tanah."""
        for t in self.textures: t[0].destroy()
        self.textures = []; dx = []
        cx, cy, z0 = owner.c0; zg = owner.ground_z + 0.01
        if not owner.show_backdrop: self._fill("dxf", np.zeros((0, 7))); self.counts["dxf"] = 0; return
        for bd in owner.win.backdrops:
            if not bd.visible: continue
            try:
                if bd.kind != "dxf":
                    from .backdrops import qimages
                    if bd.img is None: continue
                    full, small = qimages(bd); img = full
                    if max(img.width(), img.height()) > 4096: img = img.scaled(4096, 4096, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    tex = QOpenGLTexture(img.mirrored(False, False).convertToFormat(QImage.Format_RGBA8888)); tex.setMinificationFilter(QOpenGLTexture.LinearMipMapLinear); tex.setMagnificationFilter(QOpenGLTexture.Linear); tex.generateMipMaps()
                    cs = bd.raster_corners(); P = np.array([[c.real - cx, c.imag - cy, zg] for c in cs], float)
                    self.textures.append((tex, P, bd.opacity))
                else:
                    if bd.xy is None or len(bd.xy) == 0: continue
                    Wd = bd.world_xy(); bb = bd.world_bbox(); diag = np.hypot(bb[:, 2] - bb[:, 0], bb[:, 3] - bb[:, 1]); idx = np.argsort(-diag)[:6000]
                    for i in idx.tolist():
                        if bd.pl_layer[i] in bd.layers_off: continue
                        seg = Wd[bd.offs[i]:bd.offs[i + 1]]
                        if len(seg) < 2: continue
                        r, g, b = bd.pl_rgb[i]; lum = 0.3 * r + 0.59 * g + 0.11 * b; col = np.array([90, 90, 90] if lum > 215 else [r, g, b], float) / 255.0; col = np.append(col, bd.opacity)
                        A = np.column_stack([seg[:, 0] - cx, seg[:, 1] - cy, np.full(len(seg), zg)])
                        for k in range(len(A) - 1): dx.append(np.hstack([A[k], col])); dx.append(np.hstack([A[k + 1], col]))
            except Exception: continue
        self._fill("dxf", np.array(dx) if dx else np.zeros((0, 7))); self.counts["dxf"] = len(dx)

    # ---- util gambar
    def _attr(self, prog, buf, specs, stride):
        buf.bind()
        for name, off, n in specs:
            loc = prog.attributeLocation(name)
            if loc >= 0: prog.enableAttributeArray(loc); prog.setAttributeBuffer(loc, GL_FLOAT, off * 4, n, stride * 4)
        return [prog.attributeLocation(s[0]) for s in specs]

    def _unattr(self, prog, buf, specs):
        for name, _o, _n in specs:
            loc = prog.attributeLocation(name)
            if loc >= 0: prog.disableAttributeArray(loc)
        buf.release()

    def _draw_mesh(self, prog, key, mode=GL_TRIANGLES, layout="mesh"):
        n = self.counts.get(key, 0)
        if n == 0: return
        spec = {"mesh": ([("a_pos", 0, 3), ("a_nrm", 3, 3), ("a_col", 6, 4)], 10), "line": ([("a_pos", 0, 3), ("a_col", 3, 4)], 7), "pos": ([("a_pos", 0, 3)], 3)}[layout]
        self._attr(prog, self.buf[key], *spec); self.gl.glDrawArrays(mode, 0, n); self._unattr(prog, self.buf[key], spec[0])

    def set_transparent(self, water_tris, water_cols, cam_pos, vex):
        """Gabungkan segitiga transparan statis + air dinamis, urut jauh -> dekat."""
        tr, cl = [self.t_trn], [self.c_trn]
        if water_tris is not None and len(water_tris):
            Q = np.asarray(water_tris, float); C = np.asarray(water_cols, float) / 255.0
            tr.append(np.concatenate([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]])); cl.append(np.concatenate([C, C]))
        T = np.concatenate([t for t in tr if len(t)]) if any(len(t) for t in tr) else np.zeros((0, 3, 3)); Cc = np.concatenate([c for c in cl if len(c)]) if any(len(c) for c in cl) else np.zeros((0, 4))
        if len(T):
            ar = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1); k = ar > 1e-10; T, Cc = T[k], Cc[k]
        if len(T):
            ctr = T.mean(axis=1) * np.array([1, 1, vex]); d = np.linalg.norm(ctr - cam_pos, axis=1); o = np.argsort(-d); T, Cc = T[o], Cc[o]
            fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); l = np.linalg.norm(fn, axis=1); l[l < 1e-12] = 1; fn = fn / l[:, None]
            P = T.reshape(-1, 3).astype(np.float32); N = np.repeat(fn, 3, axis=0).astype(np.float32); Cl = np.repeat(Cc, 3, axis=0).astype(np.float32)
            self._fill("trn", np.hstack([P, N, Cl])); self.counts["trn"] = len(P)
        else: self.counts["trn"] = 0

    # ---- gambar frame
    def draw(self, W, H, cam, opt, target_fbo):
        """cam: dict(pos,r,u,f,dist,ortho,vex) di ruang skala vertikal; opt: dict(shadow, edges, wire, ground, bg_dark)."""
        gl = self.gl; vex = cam["vex"]; pos, r, u, f = cam["pos"], cam["r"], cam["u"], cam["f"]
        lo = self.bmin * np.array([1, 1, vex]); hi = self.bmax * np.array([1, 1, vex]); ctr = (lo + hi) / 2; rad = float(np.linalg.norm(hi - lo)) / 2 + 1e-6
        view = look_at(pos, r, u, f); aspect = W / max(H, 1); dist = cam["dist"]; far = max(dist + rad * 4, 100.0); near = max(dist * 0.01, far * 1e-5, 0.02)
        proj = ortho(-dist * math.tan(math.radians(20)) * aspect, dist * math.tan(math.radians(20)) * aspect, -dist * math.tan(math.radians(20)), dist * math.tan(math.radians(20)), -far, far) if cam["ortho"] else perspective(math.radians(40), aspect, near, far)
        vp = proj @ view
        # matriks cahaya (ortho mengelilingi scene)
        sun = SUN; lu = np.cross(sun, [0, 0, 1.0]); lu /= np.linalg.norm(lu); lv = np.cross(lu, sun)
        lview = look_at(ctr + sun * rad * 2, lu, lv, -sun); lproj = ortho(-rad, rad, -rad, rad, rad * 0.5, rad * 4); lvp = lproj @ lview
        shadow_on = bool(opt.get("shadow", True)) and self.counts["opq"] > 0
        if shadow_on:
            if self.shadow_fbo is None: self.shadow_fbo = QOpenGLFramebufferObject(self.shadow_size, self.shadow_size, QOpenGLFramebufferObject.CombinedDepthStencil)
            self.shadow_fbo.bind(); gl.glViewport(0, 0, self.shadow_size, self.shadow_size); gl.glClearColor(1, 1, 1, 1); gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
            gl.glEnable(GL_DEPTH_TEST); gl.glDisable(GL_BLEND); gl.glDisable(GL_CULL_FACE)
            self.ps.bind(); _u(self.ps, "u_lvp", _mat(lvp)); _u(self.ps, "u_vex", float(vex)); self._draw_mesh_pos(self.ps); self.ps.release()
        gl.glBindFramebuffer(GL_FRAMEBUFFER, target_fbo); gl.glViewport(0, 0, W, H)
        hor = opt.get("horizon", (0.93, 0.95, 0.98)); gl.glClearColor(*hor, 1.0); gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        gl.glDisable(GL_DEPTH_TEST); gl.glDisable(GL_CULL_FACE)
        # langit
        pitch_h = 0.5 + (0.5 * f[2] / math.tan(math.radians(20)) if not cam["ortho"] else 0.0) * 0.0
        hy = float(np.clip(0.5 + math.tan(math.asin(np.clip(f[2], -1, 1))) / (2 * math.tan(math.radians(20))), -0.2, 1.2)) if not cam["ortho"] else -0.5
        self.psky.bind(); _u(self.psky, "u_top", QVector3D(0.55, 0.72, 0.93)); _u(self.psky, "u_hor", QVector3D(*hor)); _u(self.psky, "u_low", QVector3D(*hor)); _u(self.psky, "u_h", float(np.clip(hy, -0.3, 1.0)))
        q = np.array([-1, -1, 1, -1, 1, 1, -1, -1, 1, 1, -1, 1], np.float32); self.buf["sky"].bind(); self.buf["sky"].allocate(q.tobytes(), q.nbytes)
        loc = self.psky.attributeLocation("a_pos"); self.psky.enableAttributeArray(loc); self.psky.setAttributeBuffer(loc, GL_FLOAT, 0, 2, 8); gl.glDrawArrays(GL_TRIANGLES, 0, 6); self.psky.disableAttributeArray(loc); self.buf["sky"].release(); self.psky.release()
        gl.glEnable(GL_BLEND); gl.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        # alas tanah: kertas tanah + grid + backdrop (tanpa depth write)
        gl.glEnable(GL_DEPTH_TEST); gl.glDepthMask(False)
        if opt.get("ground", True):
            gq = self.ground_q; tris = np.array([gq[0], gq[1], gq[2], gq[0], gq[2], gq[3]], np.float32); c = np.tile([0.90, 0.92, 0.935, 1.0], (6, 1))
            self.buf["tex"].bind(); data = np.hstack([tris, c]).astype(np.float32); self.buf["tex"].allocate(data.tobytes(), data.nbytes); self.buf["tex"].release()
            self.counts["tex"] = 6; self.pl.bind(); _u(self.pl, "u_vp", _mat(vp)); _u(self.pl, "u_vex", float(vex)); self._draw_mesh(self.pl, "tex", GL_TRIANGLES, "line"); self.pl.release()
        self.pl.bind(); _u(self.pl, "u_vp", _mat(vp)); _u(self.pl, "u_vex", float(vex)); self._draw_mesh(self.pl, "ground", GL_LINES, "line"); self._draw_mesh(self.pl, "dxf", GL_LINES, "line"); self.pl.release()
        for tex, P, op in self.textures:
            self.pt.bind(); _u(self.pt, "u_vp", _mat(vp)); _u(self.pt, "u_vex", float(vex)); _u(self.pt, "u_tex", 0); _u(self.pt, "u_op", float(op))
            uv = np.array([[0, 1], [1, 1], [1, 0], [0, 0]], np.float32); idx = [0, 1, 2, 0, 2, 3]; data = np.hstack([P[idx], uv[idx]]).astype(np.float32)
            gl.glActiveTexture(GL_TEXTURE0); tex.bind(); self.buf["tex"].bind(); self.buf["tex"].allocate(data.tobytes(), data.nbytes)
            for nm, off, nn in (("a_pos", 0, 3), ("a_uv", 3, 2)):
                loc = self.pt.attributeLocation(nm); self.pt.enableAttributeArray(loc); self.pt.setAttributeBuffer(loc, GL_FLOAT, off * 4, nn, 5 * 4)
            gl.glDrawArrays(GL_TRIANGLES, 0, 6)
            for nm in ("a_pos", "a_uv"): self.pt.disableAttributeArray(self.pt.attributeLocation(nm))
            self.buf["tex"].release(); tex.release(); self.pt.release()
        gl.glDepthMask(True); gl.glClear(GL_DEPTH_BUFFER_BIT); gl.glEnable(GL_DEPTH_TEST); gl.glDepthFunc(GL_LEQUAL)
        # geometri opak
        if opt.get("wire"):
            self.pl.bind(); _u(self.pl, "u_vp", _mat(vp)); _u(self.pl, "u_vex", float(vex)); self._wire(); self.pl.release()
        else:
            if shadow_on: gl.glActiveTexture(GL_TEXTURE1); gl.glBindTexture(GL_TEXTURE_2D, self.shadow_fbo.texture()); gl.glActiveTexture(GL_TEXTURE0)
            gl.glEnable(GL_POLYGON_OFFSET_FILL); gl.glPolygonOffset(1.0, 1.0)
            self._setup_main(vp, lvp, cam, vex, 0.0, hor, shadow_on); self._draw_mesh(self.pm, "opq"); self.pm.release(); gl.glDisable(GL_POLYGON_OFFSET_FILL)
            if opt.get("edges", True):
                self.pl.bind(); _u(self.pl, "u_vp", _mat(vp)); _u(self.pl, "u_vex", float(vex)); self._draw_mesh(self.pl, "edge", GL_LINES, "line"); self.pl.release()
        self.pl.bind(); _u(self.pl, "u_vp", _mat(vp)); _u(self.pl, "u_vex", float(vex)); self._draw_mesh(self.pl, "line", GL_LINES, "line"); self.pl.release()
        # transparan (dinding translucent, air)
        if self.counts.get("trn", 0) and not opt.get("wire"):
            gl.glDepthMask(False); self._setup_main(vp, lvp, cam, vex, 1.0, hor, shadow_on); self._draw_mesh(self.pm, "trn"); self.pm.release(); gl.glDepthMask(True)
        gl.glDisable(GL_BLEND); gl.glDisable(GL_DEPTH_TEST)

    def _setup_main(self, vp, lvp, cam, vex, trans, hor, shadow_on):
        p = self.pm; p.bind(); _u(p, "u_vp", _mat(vp)); _u(p, "u_lvp", _mat(lvp)); _u(p, "u_vex", float(vex))
        _u(p, "u_cam", QVector3D(*[float(x) for x in cam["pos"]])); _u(p, "u_sun", QVector3D(*[float(x) for x in SUN])); _u(p, "u_shadow", 1)
        _u(p, "u_shadow_on", 1.0 if shadow_on else 0.0); _u(p, "u_trans", float(trans)); _u(p, "u_fog", QVector3D(*hor))
        _u(p, "u_fog_k", float(0.6 / max(cam["dist"] * 4, 1.0))); _u(p, "u_texel", float(1.0 / self.shadow_size))

    def _draw_mesh_pos(self, prog):
        n = self.counts.get("opq", 0)
        if n == 0: return
        b = self.buf["opq"]; b.bind(); loc = prog.attributeLocation("a_pos"); prog.enableAttributeArray(loc); prog.setAttributeBuffer(loc, GL_FLOAT, 0, 3, 40); self.gl.glDrawArrays(GL_TRIANGLES, 0, n); prog.disableAttributeArray(loc); b.release()

    def _wire(self):
        # semua sisi segitiga opak sebagai garis (dibangun sekali)
        if not hasattr(self, "_wire_n") or self._wire_sig != self.sig:
            T = self._opq_tris
            if len(T):
                E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); col = np.tile([0.2, 0.25, 0.35, 1.0], (len(E) * 2, 1)); self._fill("tex", np.hstack([E.reshape(-1, 3), col])); self._wire_n = len(E) * 2
            else: self._wire_n = 0
            self._wire_sig = self.sig
        if self._wire_n:
            spec = ([("a_pos", 0, 3), ("a_col", 3, 4)], 7); self._attr(self.pl, self.buf["tex"], *spec); self.gl.glDrawArrays(GL_LINES, 0, self._wire_n); self._unattr(self.pl, self.buf["tex"], spec[0])


# ------------------------------------------------------------------ widget
class GLCanvas(QOpenGLWidget):
    """Kanvas 3D OpenGL; kamera/mouse/overlay memakai kode yang sama dengan Canvas perangkat lunak."""
    pick = Signal(str, str)
    failed = Signal(str)

    def __init__(self, owner):
        super().__init__(); from .view3d import Canvas
        fmt = QSurfaceFormat(); fmt.setDepthBufferSize(24); fmt.setSamples(4); fmt.setVersion(2, 1); self.setFormat(fmt)
        self.o = owner; self.setMinimumSize(240, 180); self.setFocusPolicy(Qt.StrongFocus)
        self.yaw, self.pitch, self.dist = math.radians(-55), math.radians(32), 300.0; self.target = np.zeros(3)
        self._press = None; self._last = None; self._btn = None; self._moved = False; self.r = GLRenderer(); self._water_sig = None; self._fail = False
        for nm in ("basis", "project", "V", "mousePressEvent", "mouseMoveEvent", "mouseReleaseEvent", "mouseDoubleClickEvent", "wheelEvent", "_click", "_overlay"):
            setattr(GLCanvas, nm, getattr(Canvas, nm))

    def initializeGL(self):
        try: self.r.init()
        except Exception as ex: self._fail = True; self.failed.emit(f"{type(ex).__name__}: {ex}")

    def paintGL(self):
        if self._fail or not self.r.ok: return
        o = self.o; sc = o.scene; dpr = self.devicePixelRatioF(); W, H = int(self.width() * dpr), int(self.height() * dpr)
        if sc is None or not (sc.quads or sc.lines):
            p = QPainter(self); p.fillRect(self.rect(), QColor(244, 246, 249)); p.setPen(QColor(110, 110, 110)); p.drawText(self.rect(), Qt.AlignCenter, "3D view: open a model (File → Open) — it is built from the 2D network"); return
        try:
            if self.r.sig != id(sc): self.r.set_scene(sc, o); self.r.set_backdrops(o); self._water_sig = None
            if getattr(o, "_bd_dirty", False): self.r.set_backdrops(o); o._bd_dirty = False
            pos, r, u, f = self.basis(); W_ = o.water_faces()
            cam = dict(pos=pos, r=r, u=u, f=f, dist=self.dist, ortho=o.ortho, vex=o.vexag)
            self.r.set_transparent(W_[0], W_[1], pos, o.vexag)
            self.r.draw(W, H, cam, dict(shadow=o.gl_shadow, edges=o.gl_edges, wire=o.wire, ground=True), self.defaultFramebufferObject())
        except Exception as ex:
            import traceback; traceback.print_exc(); self._fail = True; self.failed.emit(f"{type(ex).__name__}: {ex}"); return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing, True)
        if self.o.labels:
            p.setFont(QFont("Sans", 8, QFont.Bold)); p.setPen(QColor(20, 40, 90))
            for xyz, txt in sc.labels:
                sx, sy, zc = self.project(self.V(np.asarray(xyz)[None, :]))
                if zc[0] > 0.05: p.drawText(QPointF(sx[0] + 5, sy[0] - 5), txt)
        self._overlay(p); p.end()


def gl_available() -> bool:
    """Cek cepat apakah konteks OpenGL >= 2.1 bisa dibuat."""
    try:
        from PySide6.QtGui import QGuiApplication
        if QGuiApplication.platformName() in ("offscreen", "minimal", "vnc"): return False
        ctx = QOpenGLContext(); fmt = QSurfaceFormat(); fmt.setVersion(2, 1); ctx.setFormat(fmt)
        if not ctx.create(): return False
        s = QOffscreenSurface(); s.setFormat(ctx.format()); s.create()
        if not ctx.makeCurrent(s): return False
        ok = (ctx.format().majorVersion(), ctx.format().minorVersion()) >= (2, 0); ctx.doneCurrent(); return ok
    except Exception: return False


def render_offscreen(owner, W=1200, H=800, shadow=True, edges=True, samples=4):
    """Render satu frame ke QImage tanpa widget (tes/ekspor)."""
    ctx = QOpenGLContext(); fmt = QSurfaceFormat(); fmt.setVersion(2, 1); fmt.setDepthBufferSize(24); ctx.setFormat(fmt)
    if not ctx.create(): raise RuntimeError("no GL context")
    s = QOffscreenSurface(); s.setFormat(ctx.format()); s.create(); ctx.makeCurrent(s)
    r = GLRenderer(); r.init(); sc = owner.scene; r.set_scene(sc, owner); r.set_backdrops(owner)
    cv = owner.canvas; pos, rr, u, f = cv.basis(); W_ = owner.water_faces(); r.set_transparent(W_[0], W_[1], pos, owner.vexag)
    ff = QOpenGLFramebufferObjectFormat(); ff.setAttachment(QOpenGLFramebufferObject.CombinedDepthStencil); ff.setSamples(samples); fbo = QOpenGLFramebufferObject(W, H, ff); fbo.bind()
    cam = dict(pos=pos, r=rr, u=u, f=f, dist=cv.dist, ortho=owner.ortho, vex=owner.vexag)
    r.draw(W, H, cam, dict(shadow=shadow, edges=edges, wire=owner.wire, ground=True), fbo.handle())
    img = fbo.toImage(); fbo.release(); ctx.doneCurrent(); return img
