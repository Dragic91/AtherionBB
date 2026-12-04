"""GI's trace, the CPU's march (GxGiTrace.h), by values on fields of known answer (docs/ledger/LR48.md, stream lit3).

  python -I pipeline/tools/gi_trace_check.py          exit 0 when every case holds and every mutation is caught

The client compares the device's program against this march on the same inputs (GiTrace.cpp, ATHERION_DEV_GITRACE), so this march is held here to answers
worked by hand: GxGiTrace.h compiled as it stands, every ray of a frame traced over
  1. flat ground at 0: a ray going down from height h at slope dz hits at h / -dz (within a step's linear error, which is none on a plane), one going up reaches nothing;
  2. the same ground with one box over the camera's cell: a ray that meets the box before the ground stops at the box's face (the slab's distance, by hand);
  3. no ground loaded anywhere (kNoGround): nothing is hit;
and the probes' places: the camera's cell snapped, eight cells either side across, four down and up. lit4, the probes' store and update (GI to light):
  4. octahedral there and back, 4,096 directions, within 1e-5;
  5. a texel's update by hand: all rays missing (sight 1, no light), all hitting one light (that light, sight 0), a ray along it and one 60 degrees off
     ((a + b / 2) / 1.5), a lone ray behind it (nothing);
  6. the store: a cascade's 2048 probes in 2048 places wherever the camera stands, each the cell its rays start from.
  7. a ray from inside a box passes out of it unmet: rays from probes inside a box over flat ground never meet it.
  8. a cell's weight, 1 + the share of rays starting inside the ground kept over updates, by hand.
Each mutation of the header must fail a case.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shader_zero_fail as z  # noqa: E402

HEADER = os.path.join(z.ROOT, "client", "Engine", "Source", "Gx", "GxGiTrace.h") if hasattr(z, "ROOT") else os.path.join(os.path.dirname(os.path.dirname(HERE)), "client", "Engine", "Source", "Gx", "GxGiTrace.h")

TEST = r'''
#include "GxGiTrace.h"
#include <cstdio>
#include <cstring>
#include <vector>
using namespace GxGiTrace;
static void PlainBox(float* b, float x0, float y0, float z0, float x1, float y1, float z1) {
    const uint32_t none = kNoBlas;
    b[0] = x0; b[1] = y0; b[2] = z0; std::memcpy(b + 3, &none, 4);
    b[4] = x1; b[5] = y1; b[6] = z1; b[7] = 0.0f;
}
// lit5: a reference written apart from the header: every triangle of a soup in world space, by its own test (the plane's distance and the barycentric inside test)
static bool Brute(const std::vector<float>& world, const float* o, const float* d, float best, float* t, bool* back) {
    bool met = false;
    for (size_t i = 0; i + 9 <= world.size(); i += 9) {
        const float* a = &world[i]; const float* b = a + 3; const float* c = a + 6;
        const float u[3] = { b[0] - a[0], b[1] - a[1], b[2] - a[2] }, v[3] = { c[0] - a[0], c[1] - a[1], c[2] - a[2] };
        const float n[3] = { u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0] };
        const float dn = n[0] * d[0] + n[1] * d[1] + n[2] * d[2];
        if (std::fabs(dn) < 1e-9f) continue;
        const float h = ((a[0] - o[0]) * n[0] + (a[1] - o[1]) * n[1] + (a[2] - o[2]) * n[2]) / dn;
        if (!(h > 1e-3f && h < best)) continue;
        const float p[3] = { o[0] + d[0] * h - a[0], o[1] + d[1] * h - a[1], o[2] + d[2] * h - a[2] };
        const double uu = u[0] * u[0] + u[1] * u[1] + u[2] * u[2], uv = u[0] * v[0] + u[1] * v[1] + u[2] * v[2], vv = v[0] * v[0] + v[1] * v[1] + v[2] * v[2];
        const double pu = p[0] * u[0] + p[1] * u[1] + p[2] * u[2], pv = p[0] * v[0] + p[1] * v[1] + p[2] * v[2];
        const double den = uu * vv - uv * uv;
        const double s1 = (vv * pu - uv * pv) / den, s2 = (uu * pv - uv * pu) / den;
        if (s1 < -1e-5 || s2 < -1e-5 || s1 + s2 > 1.0 + 1e-5) continue;
        best = h; *t = h; *back = dn > 0.0f; met = true;
    }
    return met;
}
// a world point to the group's space by a turn of a quarter about z, a scale of 2 and a shift: local = 2 R (p - shift)
static void ToLocal(const float* p, float* q) {
    const float x = p[0] - 100.0f, y = p[1] - 50.0f, z = p[2] - 5.0f;
    q[0] = 2.0f * y; q[1] = -2.0f * x; q[2] = 2.0f * z;
}
static void Instance(float* b, float x0, float y0, float z0, float x1, float y1, float z1) {
    b[0] = x0; b[1] = y0; b[2] = z0; uint32_t zero = 0; std::memcpy(b + 3, &zero, 4);
    b[4] = x1; b[5] = y1; b[6] = z1; std::memcpy(b + 7, &zero, 4);
    const float rows[12] = { 0.0f, 2.0f, 0.0f, -100.0f, -2.0f, 0.0f, 0.0f, 200.0f, 0.0f, 0.0f, 2.0f, -10.0f };
    std::memcpy(b + 8, rows, sizeof(rows));
}
static uint32_t s_rng = 12345u;
static float Rand() { s_rng = s_rng * 1664525u + 1013904223u; return float(s_rng >> 8) / 16777216.0f; }
int main() {
    std::vector<float> flat(kField * kField, 0.0f), none(kField * kField, kNoGround);
    std::vector<uint32_t> cells(kCells * kCells * (1 + kCellCap), 0u), boxed = cells;
    // a box over the camera's cell: x 250..262, y 250..262, z 3..6, the camera at 256, 256, 20 in a field from 0, 0
    float box[kBoxFloats] = {};
    PlainBox(box, 250.0f, 250.0f, 3.0f, 262.0f, 262.0f, 6.0f);
    // the box spans cells 7 and 8 both ways (32 yards a cell): in all four, as GiTrace.cpp's AddBox puts it
    for (uint32_t cy = 7; cy <= 8; cy++) {
        for (uint32_t cx = 7; cx <= 8; cx++) {
            boxed[(cy * kCells + cx) * (1 + kCellCap)] = 1;
            boxed[(cy * kCells + cx) * (1 + kCellCap) + 1] = 0;
        }
    }
    Input in = {};
    in.corner[0] = 0.0f; in.corner[1] = 0.0f;
    in.camera[0] = 256.0f; in.camera[1] = 256.0f; in.camera[2] = 20.0f;
    in.boxes = box;
    in.turn = 1;
    int bad[4] = {};
    int counts[4] = {};
    for (uint32_t frame = 1; frame <= 8; frame++) {
        in.frame = frame;
        for (uint32_t ray = 0; ray < kRaysFrame; ray++) {
            // 1. flat ground
            in.heights = flat.data(); in.cells = cells.data(); in.boxCount = 0;
            Hit h = Trace(in, ray);
            float o[3], d[3], reach;
            Ray(ray, in.camera, frame, o, d, &reach);
            const bool inside = o[0] - in.corner[0] > kTexel && o[1] - in.corner[1] > kTexel && o[0] < kTexel * (kField - 1) && o[1] < kTexel * (kField - 1);
            if (o[2] > 0.0f && inside) {
                const float t = d[2] < 0.0f ? o[2] / -d[2] : 1e30f;
                // the march finds the ground at the first step past it: that step must be on the field too (a ray that leaves the field between steps escapes)
                const float past = (floorf(t / (reach / kSteps) + 1e-4f) + 1.0f) * (reach / kSteps);   // a crossing on a step exactly is found the step after
                const float ex = o[0] + d[0] * past, ey = o[1] + d[1] * past;
                const bool reachable = t <= reach && ex >= kTexel * 0.5f && ey >= kTexel * 0.5f && ex <= kTexel * (kField - 0.5f) && ey <= kTexel * (kField - 0.5f);   // Ground's own bounds
                const bool ok = reachable ? (h.kind == 1.0f && fabsf(h.distance - t) < 1e-3f * reach + 1e-3f) : (h.kind == 0.0f || (h.kind == 1.0f && t > reach * 0.97f));
                if (!ok && bad[0] < 4) printf("flat ray %u: o %.2f %.2f %.2f d %.3f %.3f %.3f reach %.1f want %.3f got kind %.0f %.3f\n", ray, o[0], o[1], o[2], d[0], d[1], d[2], reach, t, h.kind, h.distance);
                bad[0] += ok ? 0 : 1; counts[0]++;
            }
            // 2. the box
            in.cells = boxed.data(); in.boxCount = 1;
            Hit b = Trace(in, ray);
            float tb;
            const bool meets = Slab(o, d, box, 1e30f, &tb) && tb <= reach && (d[2] >= 0.0f || tb < o[2] / -d[2]) && o[0] > 0.0f && o[1] > 0.0f;
            if (meets && fabsf(o[0] - 256.0f) < 40.0f && fabsf(o[1] - 256.0f) < 40.0f && o[2] > 6.0f) {
                bad[1] += (b.kind == 2.0f && fabsf(b.distance - tb) < 1e-3f) ? 0 : 1; counts[1]++;
            }
            // 3. nothing loaded
            in.heights = none.data(); in.cells = cells.data(); in.boxCount = 0;
            Hit n = Trace(in, ray);
            bad[2] += n.kind == 0.0f ? 0 : 1; counts[2]++;
            // the probes' places
            const uint32_t perCascade = (kProbes / kSlices) * kRays;
            const float spacing = kSpacing[ray / perCascade];
            const float lx = (o[0] / spacing - 0.5f) - floorf(256.0f / spacing), lz = (o[2] / spacing - 0.5f) - floorf(20.0f / spacing);
            bad[3] += (lx >= -8.001f && lx <= 7.001f && lz >= -4.001f && lz <= 3.001f && fabsf(lx - roundf(lx)) < 1e-3f) ? 0 : 1; counts[3]++;
        }
    }
    printf("flat %d of %d bad\nbox %d of %d bad\nnone %d of %d bad\nplaces %d of %d bad\n", bad[0], counts[0], bad[1], counts[1], bad[2], counts[2], bad[3], counts[3]);
    // lit4. 4: octahedral there and back, 4,096 directions on a Fibonacci sphere
    int ob = 0, oc = 0;
    for (int i = 0; i < 4096; i++) {
        const float zz = 1.0f - (2.0f * i + 1.0f) / 4096.0f, ring = sqrtf(1.0f - zz * zz), phi = i * 2.39996323f;
        const float dd[3] = { ring * cosf(phi), ring * sinf(phi), zz };
        float pp[2], back[3];
        OctEncode(dd, pp);
        OctDecode(pp[0], pp[1], back);
        ob += (fabsf(back[0] - dd[0]) < 1e-5f && fabsf(back[1] - dd[1]) < 1e-5f && fabsf(back[2] - dd[2]) < 1e-5f && fabsf(pp[0]) <= 1.0f && fabsf(pp[1]) <= 1.0f) ? 0 : 1; oc++;
    }
    // 5. the update by hand: every ray missing gives sight 1 and no light; every ray hitting with one light gives that light and sight 0; a ray along the texel
    // (weight 1) and one 60 degrees off it (weight 1/2) give (1 a + 1/2 b) / 1.5; a texel facing away from a lone ray gives nothing
    int ub = 0, uc = 0;
    float dirs[kRays][3], kinds[kRays], light[kRays][3], out[4];
    for (uint32_t r = 0; r < kRays; r++) {
        float o3[3], reach;
        Ray(r, in.camera, 1, o3, dirs[r], &reach);
        light[r][0] = 0.2f; light[r][1] = 0.3f; light[r][2] = 0.4f;
    }
    for (uint32_t t = 0; t < kTexels; t++) {
        float td[3];
        TexelDirection(t, td);
        for (uint32_t r = 0; r < kRays; r++) kinds[r] = 0.0f;
        float none3[kRays][3] = {};
        UpdateTexel(td, dirs, kinds, none3, kRays, out);
        ub += (fabsf(out[3] - 1.0f) < 1e-5f && out[0] == 0.0f) ? 0 : 1; uc++;
        for (uint32_t r = 0; r < kRays; r++) kinds[r] = 1.0f;
        UpdateTexel(td, dirs, kinds, light, kRays, out);
        ub += (fabsf(out[0] - 0.2f) < 1e-5f && fabsf(out[2] - 0.4f) < 1e-5f && out[3] == 0.0f) ? 0 : 1; uc++;
        float side[3] = { -td[1], td[0], 0.0f };
        float sl = sqrtf(side[0] * side[0] + side[1] * side[1]);
        if (sl < 1e-3f) { side[0] = 1.0f; side[1] = 0.0f; sl = 1.0f; }
        const float two[2][3] = { { td[0], td[1], td[2] }, { 0.5f * td[0] + 0.8660254f * side[0] / sl, 0.5f * td[1] + 0.8660254f * side[1] / sl, 0.5f * td[2] } };
        const float twoKind[2] = { 1.0f, 0.0f };
        const float twoLight[2][3] = { { 0.9f, 0.0f, 0.0f }, { 0.3f, 0.6f, 0.0f } };
        UpdateTexel(td, two, twoKind, twoLight, 2, out);
        ub += (fabsf(out[0] - (0.9f + 0.15f) / 1.5f) < 1e-5f && fabsf(out[1] - 0.3f / 1.5f) < 1e-5f && fabsf(out[3] - 0.5f / 1.5f) < 1e-5f) ? 0 : 1; uc++;
        const float away[1][3] = { { -td[0], -td[1], -td[2] } };
        UpdateTexel(td, away, twoKind, twoLight, 1, out);
        ub += (out[0] == 0.0f && out[3] == 0.0f) ? 0 : 1; uc++;
    }
    // 6. the store: each cascade's 2048 probes take 2048 different places, wherever the camera stands (negative cells too), each the cell its rays start from
    int sb = 0, sc = 0;
    const float cams[4][3] = { { 256.0f, 256.0f, 20.0f }, { -8833.0f, 628.0f, 94.0f }, { 3866.0f, -2960.0f, 300.0f }, { -1.0f, -1.0f, -1.0f } };
    for (int c = 0; c < 4; c++) {
        for (uint32_t cascade = 0; cascade < kCascades; cascade++) {
            std::vector<int> seen(kProbes, 0);
            for (uint32_t p = 0; p < kProbes; p++) {
                int32_t cell[3];
                ProbeCell(cascade, p, cams[c], cell);
                const uint32_t slot = ProbeSlot(cell);
                sb += slot < kProbes && !seen[slot] ? 0 : 1; sc++;
                if (slot < kProbes) seen[slot] = 1;
                float o3[3], d3[3], reach;
                Ray(cascade * (kProbes / kSlices) * kRays + (p % (kProbes / kSlices)) * kRays, cams[c], p / (kProbes / kSlices), o3, d3, &reach);
                sb += (fabsf(o3[0] - (cell[0] + 0.5f) * kSpacing[cascade]) < 1e-2f && fabsf(o3[1] - (cell[1] + 0.5f) * kSpacing[cascade]) < 1e-2f && fabsf(o3[2] - (cell[2] + 0.5f) * kSpacing[cascade]) < 1e-2f) ? 0 : 1; sc++;
            }
        }
    }
    // 8. the cell's weight by hand: 8 of 32 inside with no history is 1.25; with a history of 1.5 kept at 0.97, 1 + 0.25 + (0.5 - 0.25) 0.97 = 1.4925
    int cb = 0, cc = 0;
    cb += fabsf(CellWeight(8, false, 0.0f, 0.97f) - 1.25f) < 1e-6f ? 0 : 1; cc++;
    cb += fabsf(CellWeight(8, true, 1.5f, 0.97f) - 1.4925f) < 1e-6f ? 0 : 1; cc++;
    cb += fabsf(CellWeight(0, true, 2.0f, 0.97f) - 1.97f) < 1e-6f ? 0 : 1; cc++;
    printf("weight %d of %d bad\n", cb, cc);
    // 7. a ray starting inside a box passes out of it unmet (a map object group's bounds hold open streets): a box from 200 to 312 across, -10 to 60 up, over
    // flat ground; every ray from a probe inside it must find the ground or nothing, never the box
    int wb = 0, wc = 0;
    {
        float big[kBoxFloats] = {};
        PlainBox(big, 200.0f, 200.0f, -10.0f, 312.0f, 312.0f, 60.0f);
        std::vector<uint32_t> held(kCells * kCells * (1 + kCellCap), 0u);
        for (uint32_t cy = 6; cy <= 9; cy++) {
            for (uint32_t cx = 6; cx <= 9; cx++) {
                held[(cy * kCells + cx) * (1 + kCellCap)] = 1;
            }
        }
        Input inner = in;
        inner.heights = flat.data(); inner.cells = held.data(); inner.boxes = big; inner.boxCount = 1;
        for (uint32_t ray = 0; ray < kRaysFrame; ray++) {
            float o3[3], d3[3], reach;
            Ray(ray, inner.camera, 1, o3, d3, &reach);
            if (o3[0] > big[0] && o3[0] < big[4] && o3[1] > big[1] && o3[1] < big[5] && o3[2] > 0.0f && o3[2] < big[6]) {
                inner.frame = 1;
                Hit h = Trace(inner, ray);
                wb += h.kind == 2.0f ? 1 : 0; wc++;
            }
        }
    }
    printf("oct %d of %d bad\nupdate %d of %d bad\nstore %d of %d bad\nwithin %d of %d bad\n", ob, oc, ub, uc, sb, sc, wb, wc);
    // lit5. 9: a group's floor by its triangles: a square at z 10 (world) from 200 to 312, its two triangles given in the group's space (a quarter turn, a scale of 2, a
    // shift), its instance's bounds the whole of a box -10 to 60 up (as a group's bounds hold a street). Over flat ground at 0: a probe above the floor going down meets it
    // at (z - 10) / -dz where it crosses the square; a probe below it going up meets it from behind (a negative distance: inside); others go through the box unmet.
    int tb = 0, tc = 0;
    {
        const float corners[4][3] = { { 200.0f, 200.0f, 10.0f }, { 312.0f, 200.0f, 10.0f }, { 312.0f, 312.0f, 10.0f }, { 200.0f, 312.0f, 10.0f } };
        float local[4][3];
        for (int i = 0; i < 4; i++) ToLocal(corners[i], local[i]);
        // the vertex normals face up: the winding given so cross(e1, e2) is up in the world (the turn keeps handedness)
        const uint32_t idx[6] = { 0, 1, 2, 0, 2, 3 };
        std::vector<Node> nodes;
        std::vector<float> tris;
        BuildBlas(&local[0][0], idx, 2, nodes, tris);
        float inst[kBoxFloats] = {};
        Instance(inst, 200.0f, 200.0f, -10.0f, 312.0f, 312.0f, 60.0f);
        std::vector<uint32_t> held(kCells * kCells * (1 + kCellCap), 0u);
        for (uint32_t cy = 6; cy <= 9; cy++) for (uint32_t cx = 6; cx <= 9; cx++) held[(cy * kCells + cx) * (1 + kCellCap)] = 1;
        Input fl = in;
        fl.heights = flat.data(); fl.cells = held.data(); fl.boxes = inst; fl.boxCount = 1;
        fl.nodes = nodes.data(); fl.nodeCount = uint32_t(nodes.size()); fl.tris = tris.data(); fl.triCount = uint32_t(tris.size() / 12);
        fl.frame = 3; fl.turn = 1;
        for (uint32_t ray = 0; ray < kRaysFrame; ray++) {
            float o3[3], d3[3], reach;
            Ray(ray, fl.camera, fl.frame, o3, d3, &reach, true);
            if (!(o3[0] > 200.0f && o3[0] < 312.0f && o3[1] > 200.0f && o3[1] < 312.0f && o3[2] > 0.0f && o3[2] < 60.0f) || std::fabs(o3[2] - 10.0f) < 0.5f) continue;
            const float t = std::fabs(d3[2]) > 1e-4f ? (10.0f - o3[2]) / d3[2] : -1.0f;
            const float hx = o3[0] + d3[0] * t, hy = o3[1] + d3[1] * t;
            const bool crosses = t > 1e-3f && t < reach && hx > 200.01f && hx < 311.99f && hy > 200.01f && hy < 311.99f;
            const bool edge = t > 0.0f && (std::fabs(hx - 200.0f) < 0.02f || std::fabs(hx - 312.0f) < 0.02f || std::fabs(hy - 200.0f) < 0.02f || std::fabs(hy - 312.0f) < 0.02f);
            if (edge) continue;
            Hit h = Trace(fl, ray);
            bool ok;
            if (crosses) {
                const float want = o3[2] > 10.0f ? t : -t;
                ok = h.kind == 2.0f && std::fabs(h.distance - want) < 1e-3f * reach;
            } else {
                ok = h.kind != 2.0f;
            }
            if (!ok && tb < 4) printf("tris ray %u: o %.2f %.2f %.2f d %.3f %.3f %.3f crosses %d t %.3f got kind %.0f %.3f\n", ray, o3[0], o3[1], o3[2], d3[0], d3[1], d3[2], crosses, t, h.kind, h.distance);
            tb += ok ? 0 : 1; tc++;
        }
    }
    // 10. the BVH against every triangle: a soup of 3,000 in a 100 yard cube about 256, 256, 30 (world), given in the group's space, 8,192 rays from points about it;
    // the nearest met and its side by the BVH must be the brute force's
    int bb = 0, bc = 0;
    {
        std::vector<float> world, local;
        std::vector<uint32_t> idx;
        for (uint32_t t = 0; t < 3000; t++) {
            const float cx = 206.0f + 100.0f * Rand(), cy = 206.0f + 100.0f * Rand(), cz = -20.0f + 100.0f * Rand();
            for (int v = 0; v < 3; v++) {
                const float p[3] = { cx + 8.0f * (Rand() - 0.5f), cy + 8.0f * (Rand() - 0.5f), cz + 8.0f * (Rand() - 0.5f) };
                float q[3];
                ToLocal(p, q);
                world.insert(world.end(), p, p + 3);
                local.insert(local.end(), q, q + 3);
                idx.push_back(t * 3 + v);
            }
        }
        std::vector<Node> nodes;
        std::vector<float> tris;
        nodes.push_back(Node{});    // something before it: its bases must count from where it starts
        tris.resize(12, 0.0f);
        const uint32_t nodeBase = uint32_t(nodes.size()), triBase = uint32_t(tris.size() / 12);
        BuildBlas(local.data(), idx.data(), 3000, nodes, tris);
        float inst[kBoxFloats] = {};
        Instance(inst, 196.0f, 196.0f, -30.0f, 316.0f, 316.0f, 90.0f);
        std::memcpy(inst + 3, &nodeBase, 4);
        std::memcpy(inst + 7, &triBase, 4);
        Input bv = in;
        bv.nodes = nodes.data(); bv.nodeCount = uint32_t(nodes.size()); bv.tris = tris.data(); bv.triCount = uint32_t(tris.size() / 12);
        for (int r = 0; r < 8192; r++) {
            const float o3[3] = { 180.0f + 150.0f * Rand(), 180.0f + 150.0f * Rand(), -40.0f + 140.0f * Rand() };
            const float zz = 2.0f * Rand() - 1.0f, ph = 6.2831853f * Rand(), ring = std::sqrt((std::max)(1.0f - zz * zz, 0.0f));
            const float d3[3] = { ring * std::cos(ph), ring * std::sin(ph), zz };
            float best = 200.0f, t = 0.0f, want = 0.0f;
            bool back = false, wantBack = false;
            const bool got = TraceInstance(bv, inst, o3, d3, &best, &back);
            const bool met = Brute(world, o3, d3, 200.0f, &want, &wantBack);
            t = best;
            const bool ok = got == met && (!met || (std::fabs(t - want) < 2e-3f * (std::max)(1.0f, want) && back == wantBack));
            if (!ok && bb < 4) printf("bvh ray %d: got %d %.4f %d want %d %.4f %d\n", r, got, t, back, met, want, wantBack);
            bb += ok ? 0 : 1; bc++;
        }
    }
    printf("tris %d of %d bad\nbvh %d of %d bad\n", tb, tc, bb, bc);
    return 0;
}
'''

MUTATIONS = [
    ("hit.distance = before < 0.0f ? 0.0f : t - step * above / (above - before);", "hit.distance = before < 0.0f ? 0.0f : t;"),
    ("if (found >= 0.0f) {", "if (found >= 1e9f) {"),
    ("return kNoGround;", "return 0.0f;"),
    ("float(pz - 4) + 0.5f) * spacing;", "float(pz - 4)) * spacing;"),
    # lit4: the probes' store and update
    ("const float s = std::fabs(d[0]) + std::fabs(d[1]) + std::fabs(d[2]);", "const float s = std::fabs(d[0]) + std::fabs(d[1]);"),
    ("sum[3] += w * (kind[r] == 0.0f ? 1.0f : 0.0f);", "sum[3] += w * (kind[r] == 1.0f ? 1.0f : 0.0f);"),
    ("        weight += w;\n    }\n    const float inv", "        weight += w * w;\n    }\n    const float inv"),
    ("z = ((cell[2] % 8) + 8) % 8;", "z = ((cell[2] % 4) + 4) % 4;"),
    ("return tNear > 0.0f && tNear <= tFar;", "return tNear <= tFar;"),
    ("return 1.0f + (kept ? share + ((before - 1.0f) - share) * hysteresis : share);", "return 1.0f + share;"),
    # lit5: the groups' triangles, their BVH and the instance
    ("                stack[sp++] = index + 1;", "                stack[sp++] = index + 2;"),
    ("            node.b = to - from;", "            node.b = to - from > 1 ? to - from - 1 : 1;"),
    ("                *back = det < 0.0f;", "                *back = det > 0.0f;"),
    ("    if (!(tFar >= (std::max)(tNear, 0.0f))) {\n        return false;\n    }\n    uint32_t nodeBase", "    if (!(tNear > 0.0f && tNear <= tFar)) {\n        return false;\n    }\n    uint32_t nodeBase"),
    ("        lo[k] = m[k * 4] * o[0] + m[k * 4 + 1] * o[1] + m[k * 4 + 2] * o[2] + m[k * 4 + 3];", "        lo[k] = m[k * 4] * o[0] + m[k * 4 + 1] * o[1] + m[k * 4 + 2] * o[2];"),
    ("        hit.distance = behind ? -found : found;", "        hit.distance = found;"),
]


def run(folder, header):
    with open(os.path.join(folder, "GxGiTrace.h"), "w", newline="\n") as f:
        f.write(header)
    main = os.path.join(folder, "t.cpp")
    with open(main, "w", newline="\n") as f:
        f.write(TEST)
    exe = os.path.join(folder, "t.exe")
    if os.path.exists(exe):
        os.remove(exe)
    script = os.path.join(folder, "t.bat")
    with open(script, "w") as f:
        f.write('@call "%s" >nul\n@cl /nologo /EHsc /std:c++17 /O2 /Fe"%s" /Fo"%s\\\\" "%s"\n' % (z.vcvars(), exe, folder, main))
    done = subprocess.run(["cmd", "/c", script], capture_output=True, text=True, cwd=folder)
    if not os.path.exists(exe):
        raise SystemExit("FAULT the test did not build: " + (done.stdout + done.stderr)[-800:])
    out = subprocess.run([exe], capture_output=True, text=True).stdout
    for text in out.splitlines():
        if " ray " in text and os.environ.get("GI_TRACE_SHOW"):
            print(text)
    return dict((m.group(1), (int(m.group(2)), int(m.group(3)))) for m in re.finditer(r"(\w+) (\d+) of (\d+) bad", out))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    header = open(HEADER, encoding="utf-8").read()
    faults = []
    with tempfile.TemporaryDirectory() as folder:
        got = run(folder, header)
        for case, (bad, count) in got.items():
            print("%-7s %d of %d rays wrong" % (case, bad, count))
            if bad or count == 0:
                faults.append(case)
        for old, new in MUTATIONS:
            if old not in header:
                faults.append("a mutation's line is gone: " + old)
                continue
            seen = run(folder, header.replace(old, new, 1))
            caught = [c for c, (bad, _) in seen.items() if bad]
            print("mutation %r caught by %s" % (old[:60], caught))
            if not caught:
                faults.append("a mutation went unseen: " + old)
    for fault in faults:
        print("FAULT " + fault)
    print("gi trace: %s" % ("PASS" if not faults else "FAIL"))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
