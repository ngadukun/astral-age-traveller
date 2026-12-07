#!/usr/bin/env python3
"""Astral Age Sprint: One Minute of Star Magic — pilot episode.

Writes one vertical MP4 (160x288, 8 fps, 30 s) plus a synthesised 80s
New Age synth-pad soundtrack. Stdlib only. Fully deterministic:
two runs produce byte-identical output.

Video is uncompressed RGB24 carried in a hand-built MP4 container
(video sample entry 'raw ', depth 24 — the format players and ffmpeg
read as RGB24, so the file plays with correct colours as-is).

Art direction — "The Hooded Traveller": a hooded traveller silhouetted
against a violet nebula horizon walks toward a chrome pyramid and a
glowing golden sigil gate; the nebula hue slowly shifts, stars drift
and twinkle, the sigil pulses and opens, and the traveller steps
through the gate and is remembered in the last frame.
"""

import math
import os
import random
import struct
import sys
from array import array

# ---------------------------------------------------------------- constants
W, H = 160, 288
FPS = 8
DURATION_S = 30
FRAMES = FPS * DURATION_S
PLANE = W * H
FRAME_BYTES = PLANE * 3  # RGB24
HORIZON = 200
SR = 22050
AUDIO_SAMPLES = SR * DURATION_S
SEED = 1337


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else v


# ---------------------------------------------------------------- background
def build_background():
    """Precompute the static backdrop planes once (sky, nebula, ridge)."""
    r = bytearray(PLANE)
    g = bytearray(PLANE)
    b = bytearray(PLANE)
    rng = random.Random(SEED)
    # Nebula blobs: (cx, cy, radius, dr, dg, db)
    blobs = [
        (40, 60, 70, 52, 8, 42),
        (120, 40, 60, 30, 6, 55),
        (90, 120, 80, 58, 14, 34),
        (20, 150, 55, 34, 6, 26),
        (140, 160, 50, 26, 4, 48),
        (80, 30, 45, 40, 10, 38),
    ]
    for yy in range(H):
        # Vertical sky gradient: deep violet top -> magenta glow at horizon.
        if yy < HORIZON:
            f = yy / HORIZON
            br = int(28 + 118 * f * f + 8 * f)
            bg = int(12 + 30 * f * f)
            bb = int(72 + 58 * f * f)
        else:
            f = (yy - HORIZON) / (H - HORIZON)
            br = int(146 - 128 * f)
            bg = int(42 - 30 * f)
            bb = int(130 - 96 * f)
        row = yy * W
        for xx in range(W):
            vr, vg, vb = br, bg, bb
            for (cx, cy, rad, dr, dg, db) in blobs:
                dx = xx - cx
                dy = yy - cy
                d2 = dx * dx + dy * dy
                if d2 < rad * rad * 4:
                    wgt = math.exp(-d2 / (rad * rad * 0.55))
                    vr += int(dr * wgt)
                    vg += int(dg * wgt)
                    vb += int(db * wgt)
            r[row + xx] = clamp(vr)
            g[row + xx] = clamp(vg)
            b[row + xx] = clamp(vb)
    # Jagged ridge silhouette along the horizon.
    ph1, ph2 = rng.uniform(0, 6.28), rng.uniform(0, 6.28)
    for xx in range(W):
        hgt = 6 + int(7 * abs(math.sin(xx * 0.11 + ph1))
                      + 5 * abs(math.sin(xx * 0.043 + ph2)))
        for yy in range(HORIZON - hgt, HORIZON):
            idx = yy * W + xx
            r[idx] = 12
            g[idx] = 8
            b[idx] = 20
    return r, g, b


def build_stars():
    rng = random.Random(SEED + 7)
    stars = []
    for _ in range(110):
        stars.append((rng.randrange(0, W), rng.randrange(0, HORIZON - 12),
                      rng.randrange(170, 256), rng.uniform(0, 6.28),
                      rng.choice([1, 1, 1, 2])))
    return stars


# ------------------------------------------------------------------- drawing
def put(r, g, b, x, yy, cr, cg, cb):
    if 0 <= x < W and 0 <= yy < H:
        idx = yy * W + x
        r[idx] = cr
        g[idx] = cg
        b[idx] = cb


def draw_pyramid(r, g, b, t):
    """Chrome pyramid: triangle with moving silver column stripes."""
    cx, apex, base, half = 112, 118, HORIZON, 36
    for yy in range(apex, base):
        f = (yy - apex) / (base - apex)
        hw = int(half * f)
        for xx in range(cx - hw, cx + hw + 1):
            stripe = 150 + int(38 * math.sin((xx - cx) * 0.55 + t * 2.2))
            shade = clamp(int(stripe * (0.72 + 0.28 * f)))
            put(r, g, b, xx, yy, shade, shade, clamp(shade + 14))


def draw_sigil(r, g, b, frame, t):
    """Golden sigil ring with five spokes; opens into a door of light."""
    cx, cy = 112, 148
    pulse = 0.5 + 0.5 * math.sin(t * 1.9)
    radius = 15 + int(4 * pulse)
    bright = 200 + int(45 * pulse)
    opening = max(0, frame - 199)  # frames 200..239: the gate opens
    if opening:
        radius += opening // 3
        bright = clamp(bright + opening * 2)
    gold = (clamp(bright), clamp(int(bright * 0.77)), clamp(int(bright * 0.3)))
    # Soft halo rings so the gate glows against the nebula.
    for halo_r, hc in ((radius + 10, (52, 40, 14)),
                       (radius + 5, (96, 74, 26))):
        for i in range(48):
            a = 2 * math.pi * i / 48
            px = int(cx + halo_r * math.cos(a))
            py = int(cy + halo_r * math.sin(a) * 1.25)
            put(r, g, b, px, py, *hc)
    # Ring.
    for i in range(72):
        a = 2 * math.pi * i / 72
        for rr in (radius, radius - 1):
            px = int(cx + rr * math.cos(a))
            py = int(cy + rr * math.sin(a) * 1.25)
            put(r, g, b, px, py, *gold)
            put(r, g, b, px + 1, py, *gold)
    # Five spokes + bright core.
    dim = (clamp(bright - 30), clamp(int((bright - 30) * 0.77)),
           clamp(int((bright - 30) * 0.3)))
    for k in range(5):
        a = -math.pi / 2 + 2 * math.pi * k / 5
        for s in range(2, radius - 1):
            px = int(cx + s * math.cos(a))
            py = int(cy + s * math.sin(a) * 1.25)
            put(r, g, b, px, py, *dim)
    put(r, g, b, cx, cy, 255, 232, 160)
    put(r, g, b, cx + 1, cy, 255, 232, 160)
    # Door of light in the final stretch.
    if opening:
        half_w = int(opening * 0.6)
        for yy in range(118, HORIZON):
            for xx in range(cx - half_w, cx + half_w + 1):
                put(r, g, b, xx, yy, 255, 240, 200)


def draw_traveller(r, g, b, frame, t):
    """Hooded traveller walking toward the gate, then stepping through."""
    walk = min(frame, 200)
    cx = 28 + int((96 - 28) * (walk / 200.0))
    opening = max(0, frame - 199)
    if opening:
        cx = 96 + int(16 * opening / 40.0)
    feet = HORIZON
    height = 44
    top = feet - height
    # Bob while walking.
    bob = int(1.5 * abs(math.sin(t * 5.0))) if frame < 200 else 0
    top += bob
    lit = opening > 0  # inside the gate light: silhouette glows, not black
    body = (12, 8, 18) if not lit else (96, 78, 60)
    rim = (175, 140, 60) if not lit else (235, 210, 150)
    for i in range(height):
        yy = top + i
        if i < 6:      # hood
            wdt = (6, 8, 10, 11, 11, 10)[i]
        elif i < 13:   # head / shoulders
            wdt = (12, 13, 13, 12, 12, 11, 11)[i - 6]
        else:          # cloak widening to the hem
            wdt = 12 + int(8 * (i - 13) / 30.0)
        # Sway the hem as the traveller walks.
        sway = int(2 * math.sin(t * 5.0 + i * 0.3)) if i > 20 else 0
        x0 = cx - wdt // 2 + sway
        for xx in range(x0, x0 + wdt):
            put(r, g, b, xx, yy, *body)
        # Warm rim light on the gate-facing edge.
        put(r, g, b, x0 + wdt - 1, yy, *rim)
    # Two gold eyes in the hood — the traveller is remembered.
    put(r, g, b, cx - 2, top + 4, 255, 210, 90)
    put(r, g, b, cx + 2, top + 4, 255, 210, 90)


def render_frame(base_r, base_g, base_b, stars, frame):
    t = frame / FPS
    # Whole-plane colour shifts: nebula hue slowly breathes.
    r_shift = int(4 * math.sin(2 * math.pi * t / DURATION_S))
    g_shift = int(3 * math.sin(2 * math.pi * t / DURATION_S + 1.3))
    b_shift = int(5 * math.cos(2 * math.pi * t / DURATION_S))
    if frame >= 200:  # gate opening brightens the world
        lift = (frame - 199) // 4
        r_shift += lift
        g_shift += lift
        b_shift += lift
    r_lut = bytes(clamp(i + r_shift) for i in range(256))
    g_lut = bytes(clamp(i + g_shift) for i in range(256))
    b_lut = bytes(clamp(i + b_shift) for i in range(256))
    r = bytearray(base_r.translate(r_lut))
    g = bytearray(base_g.translate(g_lut))
    b = bytearray(base_b.translate(b_lut))
    # Twinkling, slowly drifting stars.
    drift = int(3 * math.sin(t * 0.35))
    for (sx, sy, base_b, phase, size) in stars:
        tw = 0.55 + 0.45 * math.sin(2 * math.pi * 0.7 * t + phase)
        val = clamp(int(base_b * tw))
        x = (sx + drift) % W
        put(r, g, b, x, sy, val, int(val * 0.94), int(val * 0.86))
        if size == 2:
            put(r, g, b, x + 1, sy, val, int(val * 0.94), int(val * 0.86))
            put(r, g, b, x, sy + 1, val, int(val * 0.94), int(val * 0.86))
    draw_pyramid(r, g, b, t)
    draw_sigil(r, g, b, frame, t)
    draw_traveller(r, g, b, frame, t)
    # Golden reflection of the gate on the ground.
    pulse = 0.5 + 0.5 * math.sin(t * 1.9)
    for yy in range(HORIZON + 2, HORIZON + 42):
        fade = 1.0 - (yy - HORIZON) / 44.0
        add = int((30 + 34 * pulse) * fade)
        for xx in range(106, 119):
            idx = yy * W + xx
            r[idx] = clamp(r[idx] + add)
            g[idx] = clamp(g[idx] + int(add * 0.7))
            b[idx] = clamp(b[idx] + int(add * 0.2))
    # Interleave R, G, B planes into one RGB24 frame.
    frame_bytes = bytearray(FRAME_BYTES)
    frame_bytes[0::3] = r
    frame_bytes[1::3] = g
    frame_bytes[2::3] = b
    return bytes(frame_bytes)


# --------------------------------------------------------------------- audio
CHORDS = [
    (110.00, 164.81, 246.94, 261.63),   # Am9
    (87.31, 110.00, 130.81, 164.81),   # Fmaj7
    (130.81, 164.81, 196.00, 246.94),  # Cmaj7
    (98.00, 123.47, 146.83, 164.81),   # G6
]
CHORD_LEN = DURATION_S / len(CHORDS)


def render_audio():
    samples = array("h")
    for n in range(AUDIO_SAMPLES):
        t = n / SR
        ci = min(int(t / CHORD_LEN), len(CHORDS) - 1)
        local = t - ci * CHORD_LEN
        # Per-chord breathing envelope (1 s fade in/out).
        env = min(1.0, local / 1.0) * min(1.0, (CHORD_LEN - local) / 1.0)
        # Global slow fade in / out.
        env *= min(1.0, t / 2.0) * min(1.0, (DURATION_S - t) / 3.0)
        # Slow LFO shimmer.
        env *= 0.85 + 0.15 * math.sin(2 * math.pi * 0.08 * t)
        chord = CHORDS[ci]
        acc = 0.0
        for f in chord:
            acc += math.sin(2 * math.pi * f * t)
        # Soft high shimmer an octave above the chord root.
        acc += 0.25 * math.sin(2 * math.pi * chord[0] * 4 * t + 0.6)
        val = acc * 0.16 * env
        samples.append(int(clamp(val, -0.95, 0.95) * 32767))
    return samples.tobytes()


# ----------------------------------------------------------------------- mp4
def box(typ, payload):
    return struct.pack(">I", 8 + len(payload)) + typ + payload


def mvhd_box():
    matrix = struct.pack(">9I", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)
    payload = struct.pack(">IIIIIIHH", 0, 0, 0, 1000, DURATION_S * 1000,
                          0x10000, 0x100, 0)
    payload += b"\x00" * 8 + matrix + b"\x00" * 24
    payload += struct.pack(">I", 3)
    return box(b"mvhd", payload)


def tkhd_box(track_id, duration, volume, width, height):
    matrix = struct.pack(">9I", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)
    payload = struct.pack(">IIIII", 0x7, 0, 0, track_id, 0)
    payload += struct.pack(">I", duration)
    payload += b"\x00" * 8
    payload += struct.pack(">HHHH", 0, 0, volume, 0)
    payload += matrix
    payload += struct.pack(">II", width << 16, height << 16)
    return box(b"tkhd", payload)


def mdhd_box(timescale, duration):
    return box(b"mdhd", struct.pack(">IIII", 0, 0, 0, timescale)
               + struct.pack(">I", duration) + struct.pack(">HH", 0x55C4, 0))


def hdlr_box(kind, name):
    return box(b"hdlr", struct.pack(">I", 0) + struct.pack(">I", 0) + kind
               + b"\x00" * 12 + name)


def dinf_box():
    url = box(b"url ", struct.pack(">I", 1))
    dref = box(b"dref", struct.pack(">II", 0, 1) + url)
    return box(b"dinf", dref)


def video_stsd():
    entry = b"\x00" * 6 + struct.pack(">H", 1)
    entry += struct.pack(">HH", 0, 0) + b"\x00" * 12
    entry += struct.pack(">HHII", W, H, 0x480000, 0x480000)
    entry += struct.pack(">I", 0) + struct.pack(">H", 1)
    entry += b"\x00" * 32
    entry += struct.pack(">Hh", 0x18, -1)
    return box(b"stsd", struct.pack(">II", 0, 1) + box(b"raw ", entry))


def audio_stsd():
    entry = b"\x00" * 6 + struct.pack(">H", 1)
    entry += struct.pack(">HHIHHH", 0, 0, 0, 1, 16, 0)
    entry += struct.pack(">HI", 0, SR << 16)
    return box(b"stsd", struct.pack(">II", 0, 1) + box(b"sowt", entry))


def stbl_box(stsd, sample_count, sample_delta, sample_size, offsets, sizes):
    stts = box(b"stts", struct.pack(">IIII", 0, 1, sample_count, sample_delta))
    stsc = box(b"stsc", struct.pack(">IIIII", 0, 1, 1, 1, 1))
    if sample_size == 0:
        stsz = box(b"stsz", struct.pack(">III", 0, 0, sample_count)
                   + b"".join(struct.pack(">I", s) for s in sizes))
    else:
        stsz = box(b"stsz", struct.pack(">III", 0, sample_size, sample_count))
    stco = box(b"stco", struct.pack(">II", 0, len(offsets))
               + b"".join(struct.pack(">I", o) for o in offsets))
    return box(b"stbl", stsd + stts + stsc + stsz + stco)


def video_trak(first_video_offset):
    offsets = [first_video_offset + i * FRAME_BYTES for i in range(FRAMES)]
    sizes = [FRAME_BYTES] * FRAMES
    stbl = stbl_box(video_stsd(), FRAMES, 1, 0, offsets, sizes)
    minf = box(b"minf", box(b"vmhd", struct.pack(">IHHHH", 0, 0, 0, 0, 0))
               + dinf_box() + stbl)
    mdia = box(b"mdia", mdhd_box(FPS, FRAMES)
               + hdlr_box(b"vide", b"VideoHandler\x00") + minf)
    return box(b"trak", tkhd_box(1, DURATION_S * 1000, 0, W, H) + mdia)


def audio_trak(first_audio_offset, audio_len):
    stbl = stbl_box(audio_stsd(), 1, AUDIO_SAMPLES, 0,
                    [first_audio_offset], [audio_len])
    minf = box(b"minf", box(b"smhd", struct.pack(">II", 0, 0))
               + dinf_box() + stbl)
    mdia = box(b"mdia", mdhd_box(SR, AUDIO_SAMPLES)
               + hdlr_box(b"soun", b"SoundHandler\x00") + minf)
    return box(b"trak", tkhd_box(2, DURATION_S * 1000, 0x100, 0, 0) + mdia)


def write_mp4(path, frames, audio):
    ftyp = box(b"ftyp", b"isom" + struct.pack(">I", 0) + b"isomiso2mp41")
    mdat_header = struct.pack(">I", 8 + FRAMES * FRAME_BYTES + len(audio)) \
        + b"mdat"
    first_video = len(ftyp) + len(mdat_header)
    first_audio = first_video + FRAMES * FRAME_BYTES
    moov = box(b"moov", mvhd_box() + video_trak(first_video)
               + audio_trak(first_audio, len(audio)))
    with open(path, "wb") as f:
        f.write(ftyp)
        f.write(mdat_header)
        for frame in frames:
            f.write(frame)
        f.write(audio)
        f.write(moov)
    os.chmod(path, 0o644)


# ---------------------------------------------------------------------- main
def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or \
        os.path.dirname(os.path.abspath(__file__))
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "astral-age.mp4")

    base_r, base_g, base_b = build_background()
    stars = build_stars()
    frames = [render_frame(base_r, base_g, base_b, stars, i)
              for i in range(FRAMES)]
    audio = render_audio()
    write_mp4(out_path, frames, audio)
    print(out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
