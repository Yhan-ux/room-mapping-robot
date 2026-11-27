/* The map: scans drawn at their poses (spec Section 4.3), as a clean occupancy map.
 *
 *   point of reading i:  X = x + d cos(h + i),  Y = y + d sin(h + i)   (mm, degrees, d = 0 skipped)
 *
 * Layers (bottom to top): grid, explored floor (each scan's outline filled), walls and obstacles,
 * raw points, odometry path, scan poses, robot.
 *
 * The robot is drawn to scale: its outline (front, back and half-width in mm from the lidar axis, the point
 * ODOM tracks; set in config, the SYS-9 limits until group 1 measures the chassis), the lidar's circle and a
 * heading line. Zoomed far out, a small fixed-size marker is drawn instead so it never disappears.
 *
 * Walls: neighbouring readings i and i+1 (1 degree apart) are joined by a line when their points are
 * close (under 60 mm + 6 % of the distance); a bigger jump is a real gap (doorway, edge of an obstacle,
 * missing reading) and stays open. A reading with no close neighbour is drawn as a dot.
 * World x points right and y up, so counterclockwise is positive as in the contract.
 */
"use strict";

class RobotMap {
  constructor(canvas, { onSelect } = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.onSelect = onSelect || (() => {});
    this.geom = { front: 300, back: 200, half: 200, lidar: 50 };   // mm from the lidar axis (setGeometry)
    this.layers = { explored: true, obstacles: true, points: false, path: true, poses: true, robot: true };
    this.scans = [];                // {seq, x, y, h, pts: [[X, Y], ...], walls: [[[X, Y], ...], ...]}
    this.trail = [];
    this.robot = null;              // {x, y, h, stale}
    this.robotStopped = false;
    this.selected = -1;
    this.follow = false;
    this.cx = 0; this.cy = 0; this.k = 0.15;   // view centre (mm) and scale (px per mm)
    this.userMoved = false;
    this.dirty = true;
    this.colors = {};
    this.refreshColors();
    this._bind();
    new ResizeObserver(() => this._resize()).observe(canvas);
    this._resize();
    const loop = () => { if (this.dirty) { this.dirty = false; this.draw(this.ctx, this.w, this.h); } requestAnimationFrame(loop); };
    requestAnimationFrame(loop);
  }

  refreshColors() {
    const cs = getComputedStyle(document.documentElement);
    for (const n of ["map-bg", "grid", "grid-axis", "grid-label", "wall", "free", "point", "path",
                     "pose", "sel", "crit", "text", "text-2"])
      this.colors[n] = cs.getPropertyValue("--" + n).trim();
    this.dirty = true;
  }

  // ---------- data ----------
  static points(s) {
    const pts = [];
    for (let i = 0; i < s.d.length; i++) {
      const d = s.d[i];
      if (!d) continue;
      const a = (s.h + i) * Math.PI / 180;
      pts.push([s.x + d * Math.cos(a), s.y + d * Math.sin(a)]);
    }
    return pts;
  }

  setScans(scans) {
    this.scans = []; this.selected = -1;
    for (const s of scans) this._add(s);
    this.selected = this.scans.length - 1;
    this.dirty = true;
  }

  addScan(s) {
    this._add(s);
    this.selected = this.scans.length - 1;
    if (!this.userMoved) this.fit();
    this.dirty = true;
  }

  static walls(s) {
    // runs of neighbouring readings close enough to be one surface
    const n = s.d.length, P = new Array(n).fill(null);
    for (let i = 0; i < n; i++) {
      if (!s.d[i]) continue;
      const a = (s.h + i) * Math.PI / 180;
      P[i] = [s.x + s.d[i] * Math.cos(a), s.y + s.d[i] * Math.sin(a)];
    }
    const near = (i, j) => P[i] && P[j] &&
      Math.hypot(P[i][0] - P[j][0], P[i][1] - P[j][1]) < 60 + 0.06 * Math.max(s.d[i], s.d[j]);
    let start = P.findIndex((p, i) => p && !near((i + n - 1) % n, i));   // a reading that begins a run
    if (start < 0) start = P.findIndex(p => p);                           // one closed loop (or nothing)
    if (start < 0) return [];
    const runs = [];
    let run = [];
    for (let k = 0; k < n; k++) {
      const i = (start + k) % n;
      if (!P[i]) { if (run.length) runs.push(run); run = []; continue; }
      if (run.length && !near((i + n - 1) % n, i)) { runs.push(run); run = []; }
      run.push(P[i]);
    }
    if (run.length) runs.push(run);
    if (runs.length > 1 && near((start + n - 1) % n, start)) runs[0] = runs.pop().concat(runs[0]);
    return runs;
  }

  _add(s) {
    this.scans.push({ seq: s.seq, x: s.x, y: s.y, h: s.h, pts: RobotMap.points(s), walls: RobotMap.walls(s) });
  }

  setTrail(trail) { this.trail = trail.slice(); this.dirty = true; }

  setGeometry(cfg) {
    const n = (v, d) => (Number(v) > 0 ? Number(v) : d);
    this.geom = { front: n(cfg.robot_front_mm, 300), back: n(cfg.robot_back_mm, 200),
                  half: n(cfg.robot_half_width_mm, 200), lidar: n(cfg.lidar_radius_mm, 50) };
    this.dirty = true;
  }

  setRobot(o, stopped) {
    this.robot = o;
    this.robotStopped = stopped;
    if (o && !o.stale && (this.trail.length === 0 || this.trail[this.trail.length - 1][0] !== o.x ||
        this.trail[this.trail.length - 1][1] !== o.y)) this.trail.push([o.x, o.y]);
    if (this.trail.length > 3000) this.trail.splice(0, this.trail.length - 3000);
    if (this.follow && o) { this.cx = o.x; this.cy = o.y; }
    this.dirty = true;
  }

  select(i) { this.selected = i; this.dirty = true; }

  setLayer(name, on) { this.layers[name] = on; this.dirty = true; }

  isEmpty() { return this.scans.length === 0; }

  // ---------- view ----------
  _resize() {
    const r = this.canvas.getBoundingClientRect();
    this.dpr = window.devicePixelRatio || 1;
    this.w = Math.max(1, r.width); this.h = Math.max(1, r.height);
    this.canvas.width = Math.round(this.w * this.dpr);
    this.canvas.height = Math.round(this.h * this.dpr);
    this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    if (!this.userMoved) this.fit(); else this.dirty = true;
  }

  fit() {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    const take = (x, y) => { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; };
    for (const s of this.scans) { take(s.x, s.y); for (const p of s.pts) take(p[0], p[1]); }
    for (const p of this.trail) take(p[0], p[1]);
    if (this.robot) take(this.robot.x, this.robot.y);
    if (x0 === Infinity) { x0 = -1500; x1 = 1500; y0 = -1000; y1 = 1000; }
    const pad = 250, top = 24, bottom = 40;          // px kept free for the axis labels and the scale bar
    x0 -= pad; x1 += pad; y0 -= pad; y1 += pad;
    // never closer than 3 m x 2 m, so the robot alone does not fill the view
    const grow = (a, b, min) => (b - a >= min ? [a, b] : [(a + b) / 2 - min / 2, (a + b) / 2 + min / 2]);
    [x0, x1] = grow(x0, x1, 3000); [y0, y1] = grow(y0, y1, 2000);
    this.k = Math.min(this.w / (x1 - x0), Math.max(50, this.h - top - bottom) / (y1 - y0));
    this.cx = (x0 + x1) / 2;
    this.cy = (y0 + y1) / 2 - (this.h / 2 - (this.h + top - bottom) / 2) / this.k;
    this.userMoved = false;
    this.dirty = true;
  }

  zoom(f, sx = this.w / 2, sy = this.h / 2) {
    const [wx, wy] = this.toWorld(sx, sy);
    this.k = Math.min(5, Math.max(0.005, this.k * f));
    this.cx = wx - (sx - this.w / 2) / this.k;
    this.cy = wy + (sy - this.h / 2) / this.k;
    this.userMoved = true;
    this.dirty = true;
  }

  toScreen(x, y) { return [this.w / 2 + (x - this.cx) * this.k, this.h / 2 - (y - this.cy) * this.k]; }
  toWorld(sx, sy) { return [this.cx + (sx - this.w / 2) / this.k, this.cy - (sy - this.h / 2) / this.k]; }

  _bind() {
    const c = this.canvas;
    c.addEventListener("wheel", e => {
      e.preventDefault();
      const r = c.getBoundingClientRect();
      this.zoom(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
    }, { passive: false });
    let drag = null;
    c.addEventListener("pointerdown", e => {
      c.setPointerCapture(e.pointerId);
      drag = { x: e.clientX, y: e.clientY, cx: this.cx, cy: this.cy, moved: false };
    });
    c.addEventListener("pointermove", e => {
      const r = c.getBoundingClientRect();
      const [wx, wy] = this.toWorld(e.clientX - r.left, e.clientY - r.top);
      this.cursor = [wx, wy];
      if (this.onCursor) this.onCursor(wx, wy);
      if (!drag) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
      if (drag.moved) {
        this.cx = drag.cx - dx / this.k; this.cy = drag.cy + dy / this.k;
        this.userMoved = true; this.follow = false;
        if (this.onFollowChange) this.onFollowChange(false);
        this.dirty = true;
      }
    });
    c.addEventListener("pointerup", e => {
      if (drag && !drag.moved) this._click(e);
      drag = null;
    });
    c.addEventListener("pointerleave", () => { if (this.onCursor) this.onCursor(null); });
    c.addEventListener("dblclick", () => this.fit());
  }

  _click(e) {
    const r = this.canvas.getBoundingClientRect();
    const sx = e.clientX - r.left, sy = e.clientY - r.top;
    let best = -1, bestD = 14;
    this.scans.forEach((s, i) => {
      const [px, py] = this.toScreen(s.x, s.y);
      const d = Math.hypot(px - sx, py - sy);
      if (d < bestD) { bestD = d; best = i; }
    });
    if (best >= 0) this.onSelect(best);
  }

  // ---------- drawing ----------
  draw(ctx, w, h, caption) {
    const C = this.colors, k = this.k;
    ctx.save();
    ctx.fillStyle = C["map-bg"];
    ctx.fillRect(0, 0, w, h);
    this._grid(ctx, w, h);

    if (this.layers.explored) {
      // all outlines in one path, filled once: overlapping scans do not darken the floor
      ctx.fillStyle = C.free;
      ctx.beginPath();
      for (const s of this.scans) {
        if (s.pts.length < 3) continue;
        s.pts.forEach((p, j) => { const [X, Y] = this.toScreen(p[0], p[1]); j ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); });
        ctx.closePath();
      }
      ctx.fill("nonzero");
    }

    if (this.layers.obstacles) {
      ctx.strokeStyle = C.wall; ctx.fillStyle = C.wall;
      ctx.lineWidth = Math.max(2, Math.min(4, 30 * k)); ctx.lineJoin = "round"; ctx.lineCap = "round";
      for (const s of this.scans) for (const run of s.walls) {
        if (run.length === 1) {
          const [X, Y] = this.toScreen(run[0][0], run[0][1]);
          ctx.fillRect(X - 1.5, Y - 1.5, 3, 3);
          continue;
        }
        ctx.beginPath();
        run.forEach((p, j) => { const [X, Y] = this.toScreen(p[0], p[1]); j ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); });
        ctx.stroke();
      }
    }

    if (this.layers.points) {
      ctx.fillStyle = C.point;
      for (const s of this.scans) for (const p of s.pts) {
        const [X, Y] = this.toScreen(p[0], p[1]);
        ctx.fillRect(X - 1, Y - 1, 2, 2);
      }
    }

    // the selected scan, highlighted
    const sel = this.scans[this.selected];
    if (sel) {
      ctx.fillStyle = C.sel;
      for (const p of sel.pts) {
        const [X, Y] = this.toScreen(p[0], p[1]);
        ctx.fillRect(X - 1.25, Y - 1.25, 2.5, 2.5);
      }
    }

    if (this.layers.path && this.trail.length > 1) {
      ctx.strokeStyle = C.path; ctx.lineWidth = 2; ctx.lineJoin = "round";
      ctx.setLineDash([6, 4]);
      ctx.beginPath();
      this.trail.forEach((p, j) => { const [X, Y] = this.toScreen(p[0], p[1]); j ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); });
      ctx.stroke();
      ctx.setLineDash([]);
    }

    if (this.layers.poses) {
      ctx.font = "600 11px system-ui, 'Segoe UI', sans-serif";
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      this.scans.forEach((s, i) => {
        const [X, Y] = this.toScreen(s.x, s.y);
        const a = s.h * Math.PI / 180;
        const isSel = i === this.selected;
        ctx.strokeStyle = isSel ? C.sel : C.pose; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(X, Y); ctx.lineTo(X + 18 * Math.cos(a), Y - 18 * Math.sin(a)); ctx.stroke();
        ctx.fillStyle = C["map-bg"];
        ctx.beginPath(); ctx.arc(X, Y, 9, 0, 2 * Math.PI); ctx.fill(); ctx.stroke();
        ctx.fillStyle = isSel ? C.sel : C.text;
        ctx.fillText(String(s.seq), X, Y + 0.5);
      });
    }

    if (this.layers.robot && this.robot) this._robot(ctx);
    if (caption) this._caption(ctx, w, h, caption);
    ctx.restore();
  }

  _grid(ctx, w, h) {
    const C = this.colors, k = this.k;
    const steps = [50, 100, 200, 250, 500, 1000, 2000, 5000, 10000];
    const step = steps.find(s => s * k >= 64) || 10000;
    const [x0, y1] = this.toWorld(0, 0), [x1, y0] = this.toWorld(w, h);
    ctx.lineWidth = 1;
    ctx.strokeStyle = C.grid;
    ctx.beginPath();
    for (let x = Math.ceil(x0 / step) * step; x <= x1; x += step) { const [X] = this.toScreen(x, 0); ctx.moveTo(Math.round(X) + 0.5, 0); ctx.lineTo(Math.round(X) + 0.5, h); }
    for (let y = Math.ceil(y0 / step) * step; y <= y1; y += step) { const [, Y] = this.toScreen(0, y); ctx.moveTo(0, Math.round(Y) + 0.5); ctx.lineTo(w, Math.round(Y) + 0.5); }
    ctx.stroke();
    // axes through the start point
    ctx.strokeStyle = C["grid-axis"];
    ctx.beginPath();
    const [ox, oy] = this.toScreen(0, 0);
    ctx.moveTo(Math.round(ox) + 0.5, 0); ctx.lineTo(Math.round(ox) + 0.5, h);
    ctx.moveTo(0, Math.round(oy) + 0.5); ctx.lineTo(w, Math.round(oy) + 0.5);
    ctx.stroke();
    // labels in metres along the bottom and left edges
    ctx.fillStyle = C["grid-label"];
    ctx.font = "11px system-ui, 'Segoe UI', sans-serif";
    const fmt = v => (v / 1000).toFixed(step < 1000 ? (step < 100 ? 2 : 1) : 0);
    ctx.textAlign = "center"; ctx.textBaseline = "top";
    for (let x = Math.ceil(x0 / step) * step; x <= x1; x += step) { const [X] = this.toScreen(x, 0); if (X > 30) ctx.fillText(fmt(x), X, 4); }
    ctx.textAlign = "left"; ctx.textBaseline = "middle";
    for (let y = Math.ceil(y0 / step) * step; y <= y1; y += step) { const [, Y] = this.toScreen(0, y); if (Y > 20) ctx.fillText(fmt(y), 6, Y); }
    // start marker
    ctx.fillStyle = C["grid-label"];
    ctx.textAlign = "left"; ctx.textBaseline = "top";
    ctx.fillText("Start", ox + 12, oy + 6);
    // scale bar
    const px = step * k, bx = w - px - 16, by = h - 16;
    ctx.strokeStyle = C.text; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(bx, by - 4); ctx.lineTo(bx, by); ctx.lineTo(bx + px, by); ctx.lineTo(bx + px, by - 4); ctx.stroke();
    ctx.fillStyle = C.text; ctx.textAlign = "center"; ctx.textBaseline = "bottom";
    ctx.fillText(step >= 1000 ? `${step / 1000} m` : `${step} mm`, bx + px / 2, by - 4);
  }

  _robot(ctx) {
    const C = this.colors, o = this.robot, g = this.geom, k = this.k;
    const [X, Y] = this.toScreen(o.x, o.y);
    const a = o.h * Math.PI / 180;
    const col = o.stale ? C["text-2"] : (this.robotStopped ? C.crit : C.text);
    ctx.save();
    ctx.translate(X, Y);
    ctx.rotate(-a);                                  // +x of the drawing = the robot's front
    ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineJoin = "miter";
    if ((g.front + g.back) * k < 16) {
      // too small to read at this zoom: a fixed-size wedge pointing along the heading
      ctx.beginPath(); ctx.moveTo(9, 0); ctx.lineTo(-6, -6); ctx.lineTo(-3, 0); ctx.lineTo(-6, 6); ctx.closePath(); ctx.fill();
      ctx.restore();
      return;
    }
    const f = g.front * k, b = g.back * k, hw = g.half * k, lr = Math.max(2, g.lidar * k);
    // outline to scale, lightly filled
    ctx.globalAlpha = 0.08;
    ctx.fillRect(-b, -hw, f + b, 2 * hw);
    ctx.globalAlpha = 1;
    ctx.lineWidth = 1.5;
    ctx.strokeRect(-b, -hw, f + b, 2 * hw);
    // front edge drawn heavier, so the heading reads even without the line
    ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(f, -hw); ctx.lineTo(f, hw); ctx.stroke();
    // lidar circle on the axis and the heading line to the front edge
    ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.arc(0, 0, lr, 0, 2 * Math.PI); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(lr, 0); ctx.lineTo(f, 0); ctx.stroke();
    ctx.beginPath(); ctx.arc(0, 0, 1.5, 0, 2 * Math.PI); ctx.fill();
    ctx.restore();
  }

  _caption(ctx, w, h, text) {
    ctx.font = "600 13px system-ui, 'Segoe UI', sans-serif";
    ctx.textAlign = "left"; ctx.textBaseline = "top";
    ctx.fillStyle = this.colors.text;
    ctx.fillText(text, 12, 10);
  }

  toPNG(caption) {
    const c = document.createElement("canvas");
    const dpr = 2;
    c.width = this.w * dpr; c.height = this.h * dpr;
    const ctx = c.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.draw(ctx, this.w, this.h, caption);
    return new Promise(res => c.toBlob(res, "image/png"));
  }
}
