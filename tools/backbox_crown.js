#!/usr/bin/env node
/*
 * backbox_crown.js - Cyborgirl's crown for tools/backbox_art.py, made the
 * codixel way (https://github.com/mankidev/codixel, MIT): not drawn, but her
 * own curls taken as the reference and laid over her head.
 *
 *     node tools/backbox_crown.js DIR     (writes DIR/layer.png and DIR/preview.png)
 *
 * DIR holds what backbox_art.py writes, at the page's scale with (20,140) of
 * the page at the corner: ref.png (her without a crown), crown.png (where the
 * crown goes) and hair.png (only her hair beside her brow). Solid pieces of
 * that hair are turned by quarters, which keeps every pixel, and laid along
 * the crown's edge by sliding their columns (or rows) whole pixels, so each
 * curl stays as the table's artist drew it: nothing is resampled. Their
 * head ends go to her parting, so the curls lie from there down each side.
 * Needs the codixel skill's core: CODIXEL=/path/to/codixel, or
 * ~/.claude/skills/codixel.
 */
const path = require("path"), os = require("os");
const P = require(path.join(process.env.CODIXEL || path.join(os.homedir(), ".claude", "skills", "codixel"), "core", "pixel.js"));

const dir = process.argv[2];
if (!dir) { console.error("usage: backbox_crown.js DIR"); process.exit(2); }
const OX = 20, OY = 140;                              // the pictures' corner on the page
const ref = P.load(path.join(dir, "ref.png")), hair = P.load(path.join(dir, "hair.png")), room = P.load(path.join(dir, "crown.png"));
const lum = (c) => 0.3 * (c & 255) + 0.59 * ((c >>> 8) & 255) + 0.11 * ((c >>> 16) & 255);
const taken = [];

/* A lock of her own hair: the w x h piece of a part of it (page x0, x1, y0,
 * y1) that is all hair, has the most of it lit (not her hair's black
 * depths) and is not one taken before. Its edges are cut back to its curls'
 * own outlines (up to 5 pixels in, where a black line has a lit curl behind
 * it), so it ends where curls end and lies over what is under it as a lock
 * does. */
function lock(x0, x1, y0, y1, w, h) {
  let best = -Infinity, x = x0, y = y0;
  for (let j = y0; j + h <= y1; j++)
    for (let i = x0; i + w <= x1; i++) {
      let n = 0, lit = 0, all = 0;
      for (let v = 0; v < h; v += 2)
        for (let u = 0; u < w; u += 2) {
          const c = hair.px[(j - OY + v) * hair.w + i - OX + u];
          all++;
          if (c >>> 24) n++, (lit += lum(c) > 40 ? 1 : 0);
        }
      let over = 0;
      for (const t of taken) over += Math.max(0, Math.min(i + w, t[0] + t[2]) - Math.max(i, t[0])) * Math.max(0, Math.min(j + h, t[1] + t[3]) - Math.max(j, t[1]));
      const score = (n >= 0.97 * all ? all + lit : n) - over;
      if (score > best) (best = score), (x = i), (y = j);
    }
  taken.push([x, y, w, h]);
  const b = P.crop(hair, x - OX, y - OY, w, h), keep = new Uint8Array(w * h).fill(1);
  const at = (i, j) => b.px[j * w + i];
  const edge = (len, drop, px) => {
    for (let k = 0; k < len; k++) {
      let cut = 0;
      for (let d = 0; d < 5; d++) if (lum(px(k, d)) < 30 && lum(px(k, d + 1)) > 60) { cut = d; break; }
      for (let d = 0; d < cut; d++) drop(k, d);
    }
  };
  edge(w, (i, d) => (keep[d * w + i] = 0), (i, d) => at(i, d));                              // top
  edge(w, (i, d) => (keep[(h - 1 - d) * w + i] = 0), (i, d) => at(i, h - 1 - d));            // bottom
  edge(h, (j, d) => (keep[j * w + d] = 0), (j, d) => at(d, j));                              // left
  edge(h, (j, d) => (keep[j * w + w - 1 - d] = 0), (j, d) => at(w - 1 - d, j));              // right
  for (let k = 0; k < w * h; k++) if (!keep[k]) b.px[k] = 0;
  return b;
}

/* A quarter turn: clockwise (its top goes to the right) or the other way. */
function turned(b, clockwise) {
  const o = new P.Buf(b.h, b.w);
  for (let y = 0; y < b.h; y++)
    for (let x = 0; x < b.w; x++) o.px[(clockwise ? x : b.w - 1 - x) * o.w + (clockwise ? b.h - 1 - y : y)] = b.px[y * b.w + x];
  return o;
}

/* the crown's edge: its top in each column, its right side in each row */
const top = new Int32Array(room.w).fill(-1), right = new Int32Array(room.h).fill(-1);
for (let y = room.h - 1; y >= 0; y--)
  for (let x = 0; x < room.w; x++) if (room.px[y * room.w + x] >>> 24) (top[x] = y), (right[y] = Math.max(right[y], x));

const layer = new P.Buf(ref.w, ref.h);
const put = (x, y, c) => { if (c >>> 24 && x >= 0 && y >= 0 && x < layer.w && y < layer.h) layer.px[y * layer.w + x] = c; };
/* a band along the crown's top: each column of b under the edge, from page x on */
const along = (b, x, down = 0) => {
  for (let i = 0; i < b.w; i++) {
    const X = x - OX + i;
    if (X < 0 || X >= room.w || top[X] < 0) continue;
    for (let j = 0; j < b.h; j++) put(X, top[X] + down + j, b.px[j * b.w + i]);
  }
};
/* a band down its right side: each row of b in from the edge, from page y on */
const down = (b, y) => {
  for (let j = 0; j < b.h; j++) {
    const Y = y - OY + j;
    if (Y < 0 || Y >= room.h || right[Y] < 0) continue;
    for (let i = 0; i < b.w; i++) put(right[Y] - b.w + 1 + i, Y, b.px[j * b.w + i]);
  }
};
const flat = (b, x, y) => { for (let j = 0; j < b.h; j++) for (let i = 0; i < b.w; i++) put(x - OX + i, y - OY + j, b.px[j * b.w + i]); };

const LEFT = [100, 143, 183, 300], RIGHT = [206, 250, 196, 296];   // her hair beside her brow, each side (page x0, x1, y0, y1)
const PART = 178;                                                  // her parting (page x)
/* the later lie over the earlier */
flat(turned(lock(...LEFT, 18, 64), true), 139, 186);               // across her brow, behind her goggles' strap
along(turned(lock(...LEFT, 34, PART - 98), true), 98);             // her left: from her parting over and down, its head end at the parting
along(turned(lock(...RIGHT, 34, 26), false), PART - 3);            // her right: from her parting out
down(lock(...RIGHT, 26, 48), 158);                                 // and down her right side, its curls hanging as they do
P.save(layer, path.join(dir, "layer.png"));

/* the preview: the reference and the result */
const head = (b) => P.crop(b, 70, 0, 160, 110);
const both = new P.Buf(ref.w, ref.h);
for (let i = 0; i < both.px.length; i++) both.px[i] = room.px[i] >>> 24 && layer.px[i] >>> 24 ? layer.px[i] : ref.px[i];
P.save(P.sheet([
  { buf: head(ref), label: "REFERENCE: HER OWN CURLS", scale: 4 },
  { buf: head(both), label: "LAID OVER HER HEAD", scale: 4 },
  { buf: head(both), label: "AT 1X", scale: 1 },
], { cols: 2 }), path.join(dir, "preview.png"));
console.log(`layer ${layer.w}x${layer.h}`, P.colorCount(layer).length, "colours", JSON.stringify(taken));
