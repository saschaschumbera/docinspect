/**
 * DocInspect WebGL 3D Document & Forensic X-Ray Stage
 * Self-contained OpenGL/WebGL renderer for bright-studio PDF inspection,
 * GPU laser scanline animation, and 3D exploded forensic layers.
 */

const VERT_SRC = `
attribute vec3 aPos;
attribute vec2 aUv;
attribute vec3 aNorm;

uniform mat4 uMvp;
uniform mat3 uNormalMat;

varying vec2 vUv;
varying vec3 vNorm;
varying vec3 vLocalPos;

void main() {
  vUv = aUv;
  vNorm = normalize(uNormalMat * aNorm);
  vLocalPos = aPos;
  gl_Position = uMvp * vec4(aPos, 1.0);
}
`;

const FRAG_DOC_SRC = `
precision highp float;

varying vec2 vUv;
varying vec3 vNorm;
varying vec3 vLocalPos;

uniform sampler2D uTex;
uniform float uAlpha;
uniform float uScanActive;
uniform float uScanPos;
uniform float uXray;
uniform float uTime;
uniform vec3 uEdgeColor;
uniform float uIsEdge;

void main() {
  if (uIsEdge > 0.5) {
    vec3 lightDir = normalize(vec3(0.35, 0.65, 0.85));
    float diff = max(dot(normalize(vNorm), lightDir), 0.35);
    gl_FragColor = vec4(uEdgeColor * (0.78 + 0.22 * diff), uAlpha);
    return;
  }

  vec4 tex = texture2D(uTex, vUv);

  // Subtle architectural studio lighting
  vec3 N = normalize(vNorm);
  vec3 L = normalize(vec3(0.28, 0.48, 0.92));
  vec3 V = vec3(0.0, 0.0, 1.0);
  vec3 H = normalize(L + V);
  float diff = clamp(dot(N, L), 0.0, 1.0);
  float spec = pow(max(dot(N, H), 0.0), 42.0) * 0.08;

  vec3 col = tex.rgb * (0.93 + 0.07 * diff) + vec3(spec);

  // Subtle optical glass tint when X-Ray is engaged
  if (uXray > 0.001) {
    vec3 coolPaper = mix(col, vec3(0.95, 0.97, 1.0) * (0.25 + 0.75 * col), uXray * 0.32);
    // Fine optical reticle grid
    float gx = smoothstep(0.965, 1.0, abs(sin(vUv.x * 3.14159 * 18.0)));
    float gy = smoothstep(0.965, 1.0, abs(sin(vUv.y * 3.14159 * 26.0)));
    float grid = max(gx, gy) * 0.05 * uXray;
    col = mix(coolPaper, vec3(0.15, 0.39, 0.92), grid);
  }

  // GPU laser scanning beam
  if (uScanActive > 0.001) {
    float dist = vUv.y - uScanPos;
    float core = exp(-abs(dist) * 95.0);
    float trail = smoothstep(-0.18, 0.0, dist) * smoothstep(0.025, 0.0, dist);
    float microGrid = (sin(vUv.y * 220.0 - uTime * 8.0) * 0.5 + 0.5) * 0.16;
    vec3 beamColor = vec3(0.145, 0.388, 0.922); // #2563EB
    vec3 brightCore = vec3(0.45, 0.74, 1.0);
    col = mix(col, beamColor, trail * (0.22 + microGrid) * uScanActive);
    col = mix(col, brightCore, core * 0.72 * uScanActive);
  }

  // Crisp subtle paper border frame
  float bx = min(vUv.x, 1.0 - vUv.x);
  float by = min(vUv.y, 1.0 - vUv.y);
  float border = 1.0 - smoothstep(0.0015, 0.004, min(bx, by));
  col = mix(col, vec3(0.76, 0.82, 0.92), border * 0.85);

  // Optical X-Ray acetate effect: ink stays razor-sharp while white paper becomes translucent glass
  float darkness = 1.0 - dot(tex.rgb, vec3(0.299, 0.587, 0.114));
  float xrayAlpha = mix(0.28, 0.96, smoothstep(0.08, 0.40, darkness));
  float finalAlpha = tex.a * mix(uAlpha, uAlpha * xrayAlpha, uXray);
  gl_FragColor = vec4(col, finalAlpha);
}
`;

const FRAG_OVERLAY_SRC = `
precision highp float;

varying vec2 vUv;
uniform sampler2D uTex;
uniform float uAlpha;

void main() {
  vec4 tex = texture2D(uTex, vUv);
  float a = tex.a * uAlpha;
  if (a < 0.005) discard;
  gl_FragColor = vec4(tex.rgb, a);
}
`;

const FRAG_SHADOW_SRC = `
precision highp float;

varying vec2 vUv;
uniform float uAlpha;

void main() {
  vec2 p = (vUv - 0.5) * 2.0;
  vec2 d = max(abs(p) - vec2(0.68, 0.72), 0.0);
  float dist = length(d);
  float soft = exp(-dist * dist * 9.5) * uAlpha;
  gl_FragColor = vec4(0.06, 0.10, 0.19, soft * 0.14);
}
`;

const FRAG_LINE_SRC = `
precision highp float;
uniform vec4 uColor;
void main() {
  gl_FragColor = uColor;
}
`;

// Minimal mat4 helpers (column-major, OpenGL convention)
function mat4Identity() {
  return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
}

function mat4Multiply(a, b) {
  const o = new Float32Array(16);
  for (let c = 0; c < 4; c++) {
    for (let r = 0; r < 4; r++) {
      o[c * 4 + r] =
        a[0 * 4 + r] * b[c * 4 + 0] +
        a[1 * 4 + r] * b[c * 4 + 1] +
        a[2 * 4 + r] * b[c * 4 + 2] +
        a[3 * 4 + r] * b[c * 4 + 3];
    }
  }
  return o;
}

function mat4Perspective(fovRad, aspect, near, far) {
  const f = 1 / Math.tan(fovRad / 2);
  const nf = 1 / (near - far);
  return new Float32Array([
    f / aspect, 0, 0, 0,
    0, f, 0, 0,
    0, 0, (far + near) * nf, -1,
    0, 0, 2 * far * near * nf, 0,
  ]);
}

function mat4Translate(x, y, z) {
  return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]);
}

function mat4Scale(x, y, z) {
  return new Float32Array([x, 0, 0, 0, 0, y, 0, 0, 0, 0, z, 0, 0, 0, 0, 1]);
}

function mat4RotateX(a) {
  const c = Math.cos(a), s = Math.sin(a);
  return new Float32Array([1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1]);
}

function mat4RotateY(a) {
  const c = Math.cos(a), s = Math.sin(a);
  return new Float32Array([c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]);
}

function mat3NormalFromMat4(m) {
  return new Float32Array([
    m[0], m[1], m[2],
    m[4], m[5], m[6],
    m[8], m[9], m[10],
  ]);
}

function compileShader(gl, type, src) {
  const sh = gl.createShader(type);
  gl.shaderSource(sh, src);
  gl.compileShader(sh);
  if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
    console.error("WebGL shader error:", gl.getShaderInfoLog(sh));
    gl.deleteShader(sh);
    return null;
  }
  return sh;
}

function createProgram(gl, vSrc, fSrc) {
  const vs = compileShader(gl, gl.VERTEX_SHADER, vSrc);
  const fs = compileShader(gl, gl.FRAGMENT_SHADER, fSrc);
  if (!vs || !fs) return null;
  const prog = gl.createProgram();
  gl.attachShader(prog, vs);
  gl.attachShader(prog, fs);
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
    console.error("WebGL link error:", gl.getProgramInfoLog(prog));
    return null;
  }
  return prog;
}

function makeQuadGeometry(gl, w, h, z = 0) {
  const hw = w / 2;
  const hh = h / 2;
  const data = new Float32Array([
    // x, y, z, u, v, nx, ny, nz
    -hw,  hh, z, 0, 0, 0, 0, 1,
    -hw, -hh, z, 0, 1, 0, 0, 1,
     hw,  hh, z, 1, 0, 0, 0, 1,
     hw, -hh, z, 1, 1, 0, 0, 1,
  ]);
  const buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
  return { buf, count: 4, mode: gl.TRIANGLE_STRIP };
}

function makeSlabEdges(gl, w, h, d) {
  const hw = w / 2, hh = h / 2, hd = d / 2;
  // 4 thin side faces around the document slab
  const verts = [
    // Right edge
     hw,  hh,  hd, 0, 0,  1, 0, 0,
     hw, -hh,  hd, 0, 1,  1, 0, 0,
     hw,  hh, -hd, 1, 0,  1, 0, 0,
     hw, -hh,  hd, 0, 1,  1, 0, 0,
     hw, -hh, -hd, 1, 1,  1, 0, 0,
     hw,  hh, -hd, 1, 0,  1, 0, 0,
    // Left edge
    -hw,  hh, -hd, 0, 0, -1, 0, 0,
    -hw, -hh, -hd, 0, 1, -1, 0, 0,
    -hw,  hh,  hd, 1, 0, -1, 0, 0,
    -hw, -hh, -hd, 0, 1, -1, 0, 0,
    -hw, -hh,  hd, 1, 1, -1, 0, 0,
    -hw,  hh,  hd, 1, 0, -1, 0, 0,
    // Top edge
    -hw,  hh, -hd, 0, 0, 0,  1, 0,
    -hw,  hh,  hd, 0, 1, 0,  1, 0,
     hw,  hh, -hd, 1, 0, 0,  1, 0,
    -hw,  hh,  hd, 0, 1, 0,  1, 0,
     hw,  hh,  hd, 1, 1, 0,  1, 0,
     hw,  hh, -hd, 1, 0, 0,  1, 0,
    // Bottom edge
    -hw, -hh,  hd, 0, 0, 0, -1, 0,
    -hw, -hh, -hd, 0, 1, 0, -1, 0,
     hw, -hh,  hd, 1, 0, 0, -1, 0,
    -hw, -hh, -hd, 0, 1, 0, -1, 0,
     hw, -hh, -hd, 1, 1, 0, -1, 0,
     hw, -hh,  hd, 1, 0, 0, -1, 0,
  ];
  const buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(verts), gl.STATIC_DRAW);
  return { buf, count: verts.length / 8, mode: gl.TRIANGLES };
}

function drawRoundedRect(ctx, x, y, w, h, r) {
  const rad = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rad, y);
  ctx.arcTo(x + w, y, x + w, y + h, rad);
  ctx.arcTo(x + w, y + h, x, y + h, rad);
  ctx.arcTo(x, y + h, x, y, rad);
  ctx.arcTo(x, y, x + w, y, rad);
  ctx.closePath();
}

function buildIdlePayslipCanvas() {
  const c = document.createElement("canvas");
  c.width = 1024;
  c.height = 1448;
  const ctx = c.getContext("2d");

  // Pure bright paper canvas
  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, c.width, c.height);

  // Subtle top accent hairline
  ctx.fillStyle = "#2563EB";
  ctx.fillRect(68, 64, 888, 6);

  // Header block
  ctx.fillStyle = "#0F172A";
  ctx.font = "700 32px Inter, -apple-system, Segoe UI, sans-serif";
  ctx.fillText("ENTGELTABRECHNUNG", 68, 134);

  ctx.fillStyle = "#64748B";
  ctx.font = "500 18px Inter, -apple-system, Segoe UI, sans-serif";
  ctx.fillText("Mustervorschau · PDF hier ablegen oder Beispiel wählen", 68, 168);

  // Badge on right
  drawRoundedRect(ctx, 738, 102, 218, 42, 21);
  ctx.fillStyle = "#EFF6FF";
  ctx.fill();
  ctx.strokeStyle = "#BFDBFE";
  ctx.lineWidth = 2;
  ctx.stroke();
  ctx.fillStyle = "#1D4ED8";
  ctx.font = "600 16px Inter, -apple-system, Segoe UI, sans-serif";
  ctx.textAlign = "center";
  ctx.fillText("BEREIT ZUR PRÜFUNG", 847, 129);
  ctx.textAlign = "left";

  // Metadata skeleton cards
  const drawBlock = (x, y, w, h, label, lines) => {
    drawRoundedRect(ctx, x, y, w, h, 14);
    ctx.fillStyle = "#F8FAFC";
    ctx.fill();
    ctx.strokeStyle = "#E2E8F0";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = "#64748B";
    ctx.font = "600 14px Inter, -apple-system, Segoe UI, sans-serif";
    ctx.fillText(label, x + 22, y + 32);
    lines.forEach((ln, idx) => {
      ctx.fillStyle = idx === 0 ? "#0F172A" : "#94A3B8";
      ctx.font = `${idx === 0 ? 600 : 500} 18px Inter, -apple-system, Segoe UI, sans-serif`;
      ctx.fillText(ln, x + 22, y + 66 + idx * 30);
    });
  };

  drawBlock(68, 220, 426, 152, "ARBEITGEBER", ["Musterunternehmen GmbH", "Anschrift & Betriebsnummer", "Online-Verifikation optional"]);
  drawBlock(530, 220, 426, 152, "ARBEITNEHMER (PSEUDONYMISIERT)", ["[NAME_1]", "SV-Nr. [SVNR_1] · Steuer-ID [STEUERID_1]", "Lokal geschwärzt vor KI-Extraktion"]);

  // Table header
  ctx.fillStyle = "#F1F5F9";
  drawRoundedRect(ctx, 68, 420, 888, 48, 10);
  ctx.fill();
  ctx.fillStyle = "#475569";
  ctx.font = "600 15px Inter, -apple-system, Segoe UI, sans-serif";
  ctx.fillText("BEZÜGE & ABZÜGE", 92, 450);
  ctx.textAlign = "right";
  ctx.fillText("BETRAG (EUR)", 930, 450);
  ctx.textAlign = "left";

  const rows = [
    ["Monatsgehalt (Brutto)", "4.850,00", true],
    ["Lohnsteuer (BMF-PAP)", "− 762,50", false],
    ["Rentenversicherung (AN)", "− 451,05", false],
    ["Krankenversicherung (AN)", "− 395,28", false],
    ["Arbeitslosenversicherung (AN)", "− 63,05", false],
    ["Pflegeversicherung (AN)", "− 87,30", false],
  ];

  rows.forEach(([label, val, bold], i) => {
    const y = 516 + i * 64;
    ctx.fillStyle = bold ? "#0F172A" : "#334155";
    ctx.font = `${bold ? 700 : 500} 20px Inter, -apple-system, Segoe UI, sans-serif`;
    ctx.fillText(label, 92, y);
    ctx.textAlign = "right";
    ctx.font = `${bold ? 700 : 600} 20px JetBrains Mono, Consolas, monospace`;
    ctx.fillStyle = bold ? "#0F172A" : "#475569";
    ctx.fillText(val, 930, y);
    ctx.textAlign = "left";
    ctx.strokeStyle = "#E2E8F0";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(68, y + 24);
    ctx.lineTo(956, y + 24);
    ctx.stroke();
  });

  // Net highlight card
  drawRoundedRect(ctx, 68, 928, 888, 92, 16);
  ctx.fillStyle = "#EFF6FF";
  ctx.fill();
  ctx.strokeStyle = "#BFDBFE";
  ctx.lineWidth = 2;
  ctx.stroke();
  ctx.fillStyle = "#1E3A8A";
  ctx.font = "700 22px Inter, -apple-system, Segoe UI, sans-serif";
  ctx.fillText("Auszahlungsbetrag (Netto)", 96, 982);
  ctx.textAlign = "right";
  ctx.font = "700 28px JetBrains Mono, Consolas, monospace";
  ctx.fillText("3.090,82 €", 928, 984);
  ctx.textAlign = "left";

  // Bottom forensic capabilities strip
  const pillars = [
    ["PDF-Röntgen", "Findet weiß überklebte Originalbeträge"],
    ["Schrift & Geometrie", "Misst Fremdschriften & 0,2 pt Abweichung"],
    ["Amtliche Regeln", "BMF-Lohnsteuer, SV-Sätze & Prüfziffern"],
  ];
  pillars.forEach(([t, sub], idx) => {
    const x = 68 + idx * 304;
    drawRoundedRect(ctx, x, 1084, 280, 134, 14);
    ctx.fillStyle = "#F8FAFC";
    ctx.fill();
    ctx.strokeStyle = "#E2E8F0";
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.fillStyle = "#2563EB";
    ctx.beginPath();
    ctx.arc(x + 28, 1118, 7, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#0F172A";
    ctx.font = "700 17px Inter, -apple-system, Segoe UI, sans-serif";
    ctx.fillText(t, x + 46, 1124);
    ctx.fillStyle = "#64748B";
    ctx.font = "500 15px Inter, -apple-system, Segoe UI, sans-serif";
    const words = sub.split(" ");
    let line = "";
    let ly = 1158;
    for (const w of words) {
      const test = line ? `${line} ${w}` : w;
      if (ctx.measureText(test).width > 236) {
        ctx.fillText(line, x + 22, ly);
        line = w;
        ly += 22;
      } else {
        line = test;
      }
    }
    if (line) ctx.fillText(line, x + 22, ly);
  });

  // Footer note
  ctx.fillStyle = "#94A3B8";
  ctx.font = "500 14px JetBrains Mono, Consolas, monospace";
  ctx.fillText("DOCINSPECT · FORENSISCHE 3D-PRÜFSTATION · 100% LOKAL", 68, 1372);

  return c;
}

export class ForensicWebGLStage {
  constructor(canvas, opts = {}) {
    this.canvas = canvas;
    this.onReady = opts.onReady || (() => {});
    this.gl =
      canvas.getContext("webgl2", { alpha: true, antialias: true, premultipliedAlpha: true }) ||
      canvas.getContext("webgl", { alpha: true, antialias: true, premultipliedAlpha: true });

    if (!this.gl) {
      this.supported = false;
      return;
    }
    this.supported = true;

    this.aspectDoc = 0.707;
    this.visual = null;
    this.focusedBBox = null;
    this.focusedLabel = "";
    this.mode = "flat"; // 'flat' | 'xray' | 'scan'
    this.scanning = false;
    this.autoOrbit = false;
    this.userExplode = 1.0;

    // Spring camera state
    this.cur = { yaw: -0.14, pitch: 0.06, zoom: 1.0, panX: 0, panY: 0, explode: 0, xray: 0, scanAlpha: 0 };
    this.tgt = { yaw: -0.14, pitch: 0.06, zoom: 1.0, panX: 0, panY: 0, explode: 0, xray: 0, scanAlpha: 0 };
    this.dragging = false;
    this.lastPtr = { x: 0, y: 0 };
    this.startTime = performance.now();
    this.lastTime = this.startTime;
    this.pulsePhase = 0;

    this._initGL();
    this._bindPointer();
    this.setIdleState();
    this._raf = requestAnimationFrame((t) => this._render(t));
    this.onReady(true);
  }

  _initGL() {
    const gl = this.gl;
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

    this.progDoc = createProgram(gl, VERT_SRC, FRAG_DOC_SRC);
    this.progOverlay = createProgram(gl, VERT_SRC, FRAG_OVERLAY_SRC);
    this.progShadow = createProgram(gl, VERT_SRC, FRAG_SHADOW_SRC);
    this.progLine = createProgram(gl, VERT_SRC, FRAG_LINE_SRC);

    this.texDoc = this._createTexture();
    this.texHidden = this._createTexture();
    this.texCovers = this._createTexture();
    this.texTop = this._createTexture();

    this.hasHiddenLayer = false;
    this.hasCoverLayer = false;
    this.hasTopLayer = false;

    this._rebuildGeometry(this.aspectDoc);
  }

  _createTexture() {
    const gl = this.gl;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    const ext = gl.getExtension("EXT_texture_filter_anisotropic");
    if (ext) {
      const max = gl.getParameter(ext.MAX_TEXTURE_MAX_ANISOTROPY_EXT);
      gl.texParameterf(gl.TEXTURE_2D, ext.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, max));
    }
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([255, 255, 255, 0]));
    return tex;
  }

  _uploadTexture(tex, source) {
    const gl = this.gl;
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
  }

  _rebuildGeometry(aspect) {
    const gl = this.gl;
    const h = 1.92;
    const w = h * aspect;
    this.docW = w;
    this.docH = h;
    const thickness = 0.022;

    this.quadFront = makeQuadGeometry(gl, w, h, thickness / 2);
    this.quadBack = makeQuadGeometry(gl, w, h, -thickness / 2);
    this.slabEdges = makeSlabEdges(gl, w, h, thickness);
    this.quadOverlay = makeQuadGeometry(gl, w, h, 0);
    this.quadShadow = makeQuadGeometry(gl, w * 1.38, h * 1.28, 0);

    // 4 corner alignment guide lines connecting Z=-0.26 to Z=+0.32
    const hw = w / 2, hh = h / 2;
    const corners = [
      [-hw, hh], [hw, hh], [-hw, -hh], [hw, -hh],
    ];
    const lineVerts = [];
    for (const [cx, cy] of corners) {
      lineVerts.push(cx, cy, -1.0, 0, 0, 0, 0, 1);
      lineVerts.push(cx, cy,  1.0, 0, 0, 0, 0, 1);
    }
    this.cornerLinesBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, this.cornerLinesBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(lineVerts), gl.STATIC_DRAW);
  }

  _bindPointer() {
    const el = this.canvas;
    el.addEventListener("pointerdown", (e) => {
      this.dragging = true;
      this.autoOrbit = false;
      this.lastPtr = { x: e.clientX, y: e.clientY };
      el.setPointerCapture(e.pointerId);
      el.style.cursor = "grabbing";
    });
    el.addEventListener("pointermove", (e) => {
      if (!this.dragging) return;
      const dx = e.clientX - this.lastPtr.x;
      const dy = e.clientY - this.lastPtr.y;
      this.lastPtr = { x: e.clientX, y: e.clientY };
      this.tgt.yaw = Math.max(-0.95, Math.min(0.95, this.tgt.yaw + dx * 0.0065));
      this.tgt.pitch = Math.max(-0.62, Math.min(0.62, this.tgt.pitch + dy * 0.0055));
    });
    const endDrag = () => {
      this.dragging = false;
      el.style.cursor = "grab";
    };
    el.addEventListener("pointerup", endDrag);
    el.addEventListener("pointercancel", endDrag);
    el.addEventListener("wheel", (e) => {
      e.preventDefault();
      const delta = e.deltaY > 0 ? -0.1 : 0.1;
      this.tgt.zoom = Math.max(0.78, Math.min(2.35, this.tgt.zoom + delta));
    }, { passive: false });
    el.addEventListener("dblclick", () => this.resetCamera());
  }

  setIdleState() {
    if (!this.supported) return;
    this.visual = null;
    this.focusedBBox = null;
    this.aspectDoc = 0.707;
    this._rebuildGeometry(this.aspectDoc);
    this._uploadTexture(this.texDoc, buildIdlePayslipCanvas());
    this.hasHiddenLayer = false;
    this.hasCoverLayer = false;
    this.hasTopLayer = false;
    this.setMode("flat");
    this.tgt.yaw = -0.16;
    this.tgt.pitch = 0.06;
    this.tgt.zoom = 0.98;
    this.tgt.panX = 0;
    this.tgt.panY = 0;
  }

  async setVisual(visual) {
    if (!this.supported || !visual || !visual.page_image) return;
    this.visual = visual;
    this.focusedBBox = null;
    const aspect = visual.aspect || 0.707;
    if (Math.abs(aspect - this.aspectDoc) > 0.01) {
      this.aspectDoc = aspect;
      this._rebuildGeometry(aspect);
    }

    await new Promise((resolve) => {
      const img = new Image();
      img.onload = () => {
        if (this.visual === visual) this._uploadTexture(this.texDoc, img);
        resolve();
      };
      img.onerror = resolve;
      img.src = visual.page_image;
    });

    this._rebuildForensicLayers();
  }

  _rebuildForensicLayers() {
    const v = this.visual;
    if (!v) return;
    const W = 1024;
    const H = Math.round(W / (this.aspectDoc || 0.707));

    // 1) Hidden / Covered original text under-layer (Z < 0)
    const hiddenItems = [
      ...(v.covered || []).map((x) => ({ ...x, kind: "ORIGINAL" })),
      ...(v.invisible || []).map((x) => ({ ...x, kind: "UNSICHTBAR" })),
    ];
    this.hasHiddenLayer = hiddenItems.length > 0;
    if (this.hasHiddenLayer) {
      const c = document.createElement("canvas");
      c.width = W;
      c.height = H;
      const ctx = c.getContext("2d");

      // Translucent ruby optical plate border
      drawRoundedRect(ctx, 10, 10, W - 20, H - 20, 18);
      ctx.fillStyle = "rgba(254, 242, 242, 0.82)";
      ctx.fill();
      ctx.strokeStyle = "rgba(220, 38, 38, 0.65)";
      ctx.lineWidth = 4;
      ctx.stroke();

      const usedLabelYs = [];
      hiddenItems.forEach((item) => {
        const [x0, y0, x1, y1] = item.bbox;
        const px = x0 * W;
        const py = y0 * H;
        const pw = Math.max(24, (x1 - x0) * W);
        const ph = Math.max(18, (y1 - y0) * H);

        // Glowing crimson highlight box
        drawRoundedRect(ctx, px - 10, py - 7, pw + 20, ph + 14, 8);
        ctx.fillStyle = "rgba(220, 38, 38, 0.22)";
        ctx.fill();
        ctx.strokeStyle = "#DC2626";
        ctx.lineWidth = 4;
        ctx.stroke();

        // Avoid overlapping pills when two covered rows sit close vertically
        let pillY = py - 10;
        while (usedLabelYs.some((uy) => Math.abs(uy - pillY) < 44)) {
          pillY += 46;
        }
        usedLabelYs.push(pillY);

        const pillText = `${item.kind}: ${item.text}`;
        ctx.font = "800 24px JetBrains Mono, Consolas, monospace";
        const tw = ctx.measureText(pillText).width + 28;
        const pillX = Math.max(32, px - tw - 28);
        drawRoundedRect(ctx, pillX, pillY, tw, 40, 10);
        ctx.fillStyle = "#DC2626";
        ctx.fill();
        ctx.fillStyle = "#FFFFFF";
        ctx.fillText(pillText, pillX + 14, pillY + 28);

        // Crisp leader line from pill to exact hidden bbox
        ctx.strokeStyle = "#DC2626";
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(pillX + tw, pillY + 20);
        ctx.lineTo(px - 10, py + ph / 2);
        ctx.stroke();
      });

      this._uploadTexture(this.texHidden, c);
    }

    // 2) White cover rectangles layer (Z > 0, middle plane)
    const covers = v.white_covers || [];
    this.hasCoverLayer = covers.length > 0;
    if (this.hasCoverLayer) {
      const c = document.createElement("canvas");
      c.width = W;
      c.height = H;
      const ctx = c.getContext("2d");

      drawRoundedRect(ctx, 10, 10, W - 20, H - 20, 18);
      ctx.fillStyle = "rgba(255, 251, 235, 0.14)";
      ctx.fill();
      ctx.strokeStyle = "rgba(217, 119, 6, 0.45)";
      ctx.lineWidth = 3;
      ctx.setLineDash([12, 8]);
      ctx.stroke();
      ctx.setLineDash([]);

      covers.forEach((box) => {
        const [x0, y0, x1, y1] = box.bbox;
        const px = x0 * W;
        const py = y0 * H;
        const pw = Math.max(24, (x1 - x0) * W);
        const ph = Math.max(18, (y1 - y0) * H);

        drawRoundedRect(ctx, px - 6, py - 5, pw + 12, ph + 10, 6);
        ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
        ctx.fill();
        ctx.strokeStyle = "#D97706";
        ctx.lineWidth = 3.8;
        ctx.setLineDash([7, 5]);
        ctx.stroke();
        ctx.setLineDash([]);
      });

      this._uploadTexture(this.texCovers, c);
    }

    // 3) Top forensic overlay: font/geometry anomalies + focused bbox spotlight
    this._rebuildTopLayer();
  }

  _rebuildTopLayer() {
    const v = this.visual;
    if (!v) return;
    const W = 1024;
    const H = Math.round(W / (this.aspectDoc || 0.707));

    const fontItems = v.font_outliers || [];
    const geomItems = v.geometry_outliers || [];
    const hasFocus = Boolean(this.focusedBBox);
    const hasAny = fontItems.length > 0 || geomItems.length > 0 || hasFocus || (v.covered && v.covered.length > 0);
    this.hasTopLayer = hasAny;
    if (!hasAny) return;

    const c = document.createElement("canvas");
    c.width = W;
    c.height = H;
    const ctx = c.getContext("2d");

    if (this.mode === "xray") {
      drawRoundedRect(ctx, 10, 10, W - 20, H - 20, 18);
      ctx.strokeStyle = "rgba(37, 99, 235, 0.45)";
      ctx.lineWidth = 3;
      ctx.stroke();
    }

    // Draw font & geometry markers
    const drawn = new Set();
    const drawMarker = (bbox, color, bg, badgeText, placeRight) => {
      const [x0, y0, x1, y1] = bbox;
      const key = `${Math.round(x0 * 100)}_${Math.round(y0 * 100)}`;
      if (drawn.has(key)) return;
      drawn.add(key);

      const px = x0 * W;
      const py = y0 * H;
      const pw = Math.max(24, (x1 - x0) * W);
      const ph = Math.max(18, (y1 - y0) * H);

      drawRoundedRect(ctx, px - 8, py - 6, pw + 16, ph + 12, 7);
      ctx.fillStyle = bg;
      ctx.fill();
      ctx.strokeStyle = color;
      ctx.lineWidth = 3.2;
      ctx.stroke();

      if (badgeText) {
        ctx.font = "700 18px Inter, -apple-system, Segoe UI, sans-serif";
        const tw = ctx.measureText(badgeText).width + 20;
        const bx = placeRight ? Math.min(W - tw - 20, px + pw + 16) : Math.max(24, px - tw - 16);
        const by = py - 6;
        drawRoundedRect(ctx, bx, by, tw, 30, 7);
        ctx.fillStyle = color;
        ctx.fill();
        ctx.fillStyle = "#FFFFFF";
        ctx.fillText(badgeText, bx + 10, by + 21);
      }
    };

    fontItems.forEach((f, idx) => {
      drawMarker(
        f.bbox,
        "#2563EB",
        "rgba(37, 99, 235, 0.14)",
        idx === 0 && !(v.covered && v.covered.length) ? `Fremdschrift: ${f.font}` : "",
        false,
      );
    });

    geomItems.forEach((g) => {
      drawMarker(g.bbox, "#D97706", "rgba(217, 119, 6, 0.14)", "", false);
    });

    // If flat mode & there are covered values, show subtle crisp alert outline on top too
    if (this.mode !== "xray" && (v.covered || []).length > 0) {
      v.covered.forEach((cov) => {
        drawMarker(cov.bbox, "#DC2626", "rgba(220, 38, 38, 0.12)", "", false);
      });
    }

    // Active spotlight focus frame (when hovering/clicking a finding or KPI)
    if (this.focusedBBox) {
      const [x0, y0, x1, y1] = this.focusedBBox;
      const px = x0 * W;
      const py = y0 * H;
      const pw = Math.max(28, (x1 - x0) * W);
      const ph = Math.max(20, (y1 - y0) * H);
      const pad = 14;

      drawRoundedRect(ctx, px - pad, py - pad, pw + pad * 2, ph + pad * 2, 10);
      ctx.fillStyle = "rgba(37, 99, 235, 0.16)";
      ctx.fill();
      ctx.strokeStyle = "#1D4ED8";
      ctx.lineWidth = 4.5;
      ctx.stroke();

      if (this.focusedLabel) {
        ctx.font = "700 21px Inter, -apple-system, Segoe UI, sans-serif";
        const tw = ctx.measureText(this.focusedLabel).width + 26;
        const bx = Math.max(24, Math.min(W - tw - 24, px + pw / 2 - tw / 2));
        const by = Math.max(24, py - pad - 44);
        drawRoundedRect(ctx, bx, by, tw, 36, 9);
        ctx.fillStyle = "#0F172A";
        ctx.fill();
        ctx.fillStyle = "#FFFFFF";
        ctx.fillText(this.focusedLabel, bx + 13, by + 25);
      }
    }

    this._uploadTexture(this.texTop, c);
  }

  setMode(mode) {
    this.mode = mode;
    if (mode === "xray") {
      this.tgt.yaw = -0.48;
      this.tgt.pitch = 0.20;
      this.tgt.zoom = 1.06;
      this.tgt.panX = 0;
      this.tgt.panY = 0;
      this.tgt.explode = this.userExplode;
      this.tgt.xray = 1.0;
    } else if (mode === "scan") {
      this.tgt.yaw = -0.22;
      this.tgt.pitch = 0.08;
      this.tgt.zoom = 1.04;
      this.tgt.panX = 0;
      this.tgt.panY = 0;
      this.tgt.explode = 0.0;
      this.tgt.xray = 0.25;
    } else {
      this.tgt.yaw = -0.07;
      this.tgt.pitch = 0.03;
      this.tgt.zoom = 1.03;
      this.tgt.panX = 0;
      this.tgt.panY = 0;
      this.tgt.explode = 0.0;
      this.tgt.xray = 0.0;
    }
    this._rebuildTopLayer();
  }

  setExplode(val) {
    this.userExplode = Math.max(0, Math.min(1.5, val));
    if (this.mode === "xray") {
      this.tgt.explode = this.userExplode;
    }
  }

  setScanning(active) {
    this.scanning = active;
    this.tgt.scanAlpha = active ? 1.0 : 0.0;
    if (active) {
      this.setMode("scan");
    }
  }

  setAutoOrbit(on) {
    this.autoOrbit = Boolean(on);
  }

  focusBBox(bbox, label = "", engageXray = false) {
    this.focusedBBox = bbox || null;
    this.focusedLabel = label;
    if (engageXray) {
      this.setMode("xray");
    } else {
      this._rebuildTopLayer();
    }
    if (!bbox) {
      this.tgt.panX = 0;
      this.tgt.panY = 0;
      this.tgt.zoom = this.mode === "xray" ? 1.06 : 1.03;
      return;
    }
    const cx = (bbox[0] + bbox[2]) / 2 - 0.5;
    const cy = 0.5 - (bbox[1] + bbox[3]) / 2;
    this.tgt.panX = -cx * this.docW * 0.62;
    this.tgt.panY = -cy * this.docH * 0.62;
    this.tgt.zoom = engageXray ? 1.38 : 1.52;
    if (!engageXray) {
      this.tgt.yaw = -0.10;
      this.tgt.pitch = 0.04;
    }
  }

  resetCamera() {
    this.focusedBBox = null;
    this.focusedLabel = "";
    this.setMode(this.mode);
  }

  _resizeIfNeeded() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(this.canvas.clientWidth * dpr));
    const h = Math.max(1, Math.round(this.canvas.clientHeight * dpr));
    if (this.canvas.width !== w || this.canvas.height !== h) {
      this.canvas.width = w;
      this.canvas.height = h;
    }
    this.gl.viewport(0, 0, w, h);
    return w / h;
  }

  _bindGeom(prog, geom) {
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, geom.buf);
    const aPos = gl.getAttribLocation(prog, "aPos");
    const aUv = gl.getAttribLocation(prog, "aUv");
    const aNorm = gl.getAttribLocation(prog, "aNorm");
    if (aPos >= 0) {
      gl.enableVertexAttribArray(aPos);
      gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 32, 0);
    }
    if (aUv >= 0) {
      gl.enableVertexAttribArray(aUv);
      gl.vertexAttribPointer(aUv, 2, gl.FLOAT, false, 32, 12);
    }
    if (aNorm >= 0) {
      gl.enableVertexAttribArray(aNorm);
      gl.vertexAttribPointer(aNorm, 3, gl.FLOAT, false, 32, 20);
    }
  }

  _render(now) {
    this._raf = requestAnimationFrame((t) => this._render(t));
    const gl = this.gl;
    const dt = Math.min(0.05, (now - this.lastTime) / 1000);
    this.lastTime = now;
    const elapsed = (now - this.startTime) / 1000;

    const aspect = this._resizeIfNeeded();

    // Smooth spring damping
    const k = 1 - Math.exp(-8.5 * dt);
    for (const key of Object.keys(this.cur)) {
      this.cur[key] += (this.tgt[key] - this.cur[key]) * k;
    }

    // Gentle ambient float / optional auto-orbit
    const floatY = Math.sin(elapsed * 1.45) * 0.018;
    const orbitYaw = this.autoOrbit
      ? Math.sin(elapsed * 0.65) * 0.48
      : this.cur.yaw + Math.sin(elapsed * 0.7) * 0.015;
    const orbitPitch = this.autoOrbit
      ? 0.14 + Math.cos(elapsed * 0.5) * 0.08
      : this.cur.pitch;

    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

    const proj = mat4Perspective((34 * Math.PI) / 180, aspect, 0.1, 20.0);
    const camZ = 4.15 / this.cur.zoom;
    const view = mat4Multiply(
      mat4Translate(this.cur.panX, this.cur.panY + floatY, -camZ),
      mat4Multiply(mat4RotateX(orbitPitch), mat4RotateY(orbitYaw)),
    );

    const scanPos = (Math.sin(elapsed * 2.1) * 0.5 + 0.5);
    const explode = this.cur.explode;

    // 1. Soft studio drop shadow behind everything
    {
      gl.depthMask(false);
      gl.useProgram(this.progShadow);
      const m = mat4Multiply(view, mat4Translate(0.06, -0.09, -0.45 - 0.12 * explode));
      gl.uniformMatrix4fv(gl.getUniformLocation(this.progShadow, "uMvp"), false, mat4Multiply(proj, m));
      gl.uniform1f(gl.getUniformLocation(this.progShadow, "uAlpha"), 1.0);
      this._bindGeom(this.progShadow, this.quadShadow);
      gl.drawArrays(this.quadShadow.mode, 0, this.quadShadow.count);
      gl.depthMask(true);
    }

    // 2. Corner alignment rays when layers are exploded
    if (explode > 0.05) {
      gl.useProgram(this.progLine);
      const zScale = 0.28 * explode;
      const m = mat4Multiply(view, mat4Multiply(mat4Translate(0, 0, 0.04 * explode), mat4Scale(1, 1, zScale)));
      gl.uniformMatrix4fv(gl.getUniformLocation(this.progLine, "uMvp"), false, mat4Multiply(proj, m));
      gl.uniform4f(gl.getUniformLocation(this.progLine, "uColor"), 0.145, 0.388, 0.922, 0.28 * Math.min(1, explode));
      this._bindGeom(this.progLine, { buf: this.cornerLinesBuf });
      gl.drawArrays(gl.LINES, 0, 8);
    }

    // Helper to draw a textured transparent overlay plane at zOffset
    const drawOverlayPlane = (tex, zOffset, alpha) => {
      if (alpha <= 0.01) return;
      gl.depthMask(false);
      gl.useProgram(this.progOverlay);
      const m = mat4Multiply(view, mat4Translate(0, 0, zOffset));
      gl.uniformMatrix4fv(gl.getUniformLocation(this.progOverlay, "uMvp"), false, mat4Multiply(proj, m));
      gl.uniform1f(gl.getUniformLocation(this.progOverlay, "uAlpha"), alpha);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.uniform1i(gl.getUniformLocation(this.progOverlay, "uTex"), 0);
      this._bindGeom(this.progOverlay, this.quadOverlay);
      gl.drawArrays(this.quadOverlay.mode, 0, this.quadOverlay.count);
      gl.depthMask(true);
    };

    // 3. Layer 1: Hidden original text plane (behind PDF when in X-Ray)
    if (this.hasHiddenLayer && this.cur.xray > 0.03) {
      drawOverlayPlane(this.texHidden, -0.24 * explode - 0.03, Math.min(1, this.cur.xray * 1.15));
    }

    // 4. Main Document Physical Slab (edges + back + front face)
    {
      gl.useProgram(this.progDoc);
      const mvp = mat4Multiply(proj, view);
      gl.uniformMatrix4fv(gl.getUniformLocation(this.progDoc, "uMvp"), false, mvp);
      gl.uniformMatrix3fv(gl.getUniformLocation(this.progDoc, "uNormalMat"), false, mat3NormalFromMat4(view));
      gl.uniform1f(gl.getUniformLocation(this.progDoc, "uAlpha"), 1.0);
      gl.uniform1f(gl.getUniformLocation(this.progDoc, "uScanActive"), this.cur.scanAlpha);
      gl.uniform1f(gl.getUniformLocation(this.progDoc, "uScanPos"), scanPos);
      gl.uniform1f(gl.getUniformLocation(this.progDoc, "uXray"), this.cur.xray);
      gl.uniform1f(gl.getUniformLocation(this.progDoc, "uTime"), elapsed);

      // Slab edges
      gl.uniform1f(gl.getUniformLocation(this.progDoc, "uIsEdge"), 1.0);
      gl.uniform3f(gl.getUniformLocation(this.progDoc, "uEdgeColor"), 0.85, 0.88, 0.93);
      this._bindGeom(this.progDoc, this.slabEdges);
      gl.drawArrays(this.slabEdges.mode, 0, this.slabEdges.count);

      // Front textured PDF sheet
      gl.uniform1f(gl.getUniformLocation(this.progDoc, "uIsEdge"), 0.0);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.texDoc);
      gl.uniform1i(gl.getUniformLocation(this.progDoc, "uTex"), 0);
      this._bindGeom(this.progDoc, this.quadFront);
      gl.drawArrays(this.quadFront.mode, 0, this.quadFront.count);
    }

    // 5. Layer 2: White cover-up boxes hovering above PDF
    if (this.hasCoverLayer && this.cur.xray > 0.03) {
      drawOverlayPlane(this.texCovers, 0.15 * explode + 0.025, Math.min(1, this.cur.xray * 1.1));
    }

    // 6. Layer 3: Font / Geometry / Spotlight overlay floating cleanly in front
    if (this.hasTopLayer) {
      const zTop = this.cur.xray > 0.03 ? 0.30 * explode + 0.04 : 0.024;
      drawOverlayPlane(this.texTop, zTop, 1.0);
    }
  }
}
