/* track_plugin.c -- Doc's TRAXX track units for Expeditions: A MudRunner Game, as a hid.dll proxy.
 * Built step by step: A probe, B anti-spin test wheel, C anti-spin draw, then mud footprint, pitch, belt.
 *
 * STEP C (this build): ANTI-SPIN DRAW only. A track unit is a wheel whose drawn mesh must not tumble with the wheel's
 * spin. Each frame TRUCK_WHEEL_MODEL's update (sub_140CDC1A0) takes the wheel's physics-body transform (spin included)
 * and passes it as a 4x4 (rows = local X, Y, Z axes in world, row 3 = position) to sub_140E827D0 at 0x140CDC787,
 * which places the wheel's model. That one call (E8 rel32, 5 bytes) is pointed at track_place(): it keeps the axle row
 * and the position, rebuilds the other two rows from the truck body's up vector (so steering and suspension still move
 * the wheel, spin does not), then calls the original sub_140E827D0.
 *
 * Loading: Expeditions.exe imports HID.DLL (not a KnownDLL), so a hid.dll next to the exe loads first; all 47 exports
 * jump to System32 hid.dll (hidstubs.asm). version.dll is the skid plugin's; this DLL does not touch it.
 * Step C VERIFIED in game 12-17 17:57 (owner: "Wheels stopped spinning"); the wheel model's axle is local Z (measured).
 *
 * STEP 3 (mud footprint, 12-17): a track spreads the truck over a long footprint (a real 65-class track unit: 2.3-3.4 psi vs
 * ~15-35 psi for a tire). The game's mud support per wheel (sub_140D091E0, PATCH_LOG 11-18) is
 *     support = clamp((depth - thickness*0.5) / FullPushDepth, 0, 1) * 2*max(w,0.2)*r * PushResistance, cap 128.
 * Hook 0x140D09720 (flot_tramp.asm): for TRACK wheels in mud (not water) the plugin recomputes it as
 *     clamp((depth - thickness*0.5*SinkOffset) / FullPushDepth, 0, 1) * 2*max(w,0.2)*r * PushResistance * Flotation
 * and scales the horizontal mud drag by Drag. Other wheels: untouched (the RC drone patch in the same function acts
 * only on r < 0.33 m and ends before this site).
 *
 * TRACK WHEELS are tires with WheelSoftness SoftForceScale = 0.117 (TrackMarker in the ini; no stock tire uses it:
 * stock templates 0.12-0.32). Read from the wheel object at +0x78 (the dig formula's SoftForceScale, PATCH_LOG 11-19);
 * the log lists the values seen so the offset is checked in game. Track wheels always get the anti-spin draw.
 * PITCH (12-18, owner: "they stay firmly horizontal ... need to lift up on the front end over rocks and ledges"): a
 * track unit pivots on its axle and lies along the ground under it. The plugin keeps each track wheel's recent hub path
 * (a sample every 2 cm of travel) and tilts the unit to the slope from the point HalfLength back along that path to
 * the hub now, measured in the truck's own frame: climbing a rock or ledge lifts the leading end and it stays lifted
 * until the unit is past it; over a crest the nose drops; reversing works the same way (the trailing end leads).
 * Clamped to +-PitchMax degrees, smoothed (PitchTau s). F8 pitch on/off. Measured on the unit: 44.3 in long, half
 * 0.56 m.
 * Keys (game window in front): F7 anti-spin on EVERY wheel (test, starts off), F4 flotation on/off,
 * F5 flotation x1.5, F6 flotation /1.5. Settings: TrackPlugin.ini next to the DLL. Log: TrackPlugin.log.
 */
#include <windows.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

#define RVA_SITE     0xCDC787u                   /* call sub_140E827D0 inside sub_140CDC1A0 */
#define RVA_PLACE    0xE827D0u                   /* sub_140E827D0(model, mat4x4, name) */
#define RVA_BODYXF   0xEA0CC0u                   /* sub_140EA0CC0(out, body): body transform (Havok form) */
#define RVA_TOMAT    0x193EE10u                  /* sub_14193EE10(havok xf, out 4x4) */
#define RVA_NODE     0x1214390u
#define RVA_SETBONE  0xE7D0C0u                   /* sub_140E7D0C0(bone, mat4) : writes bone+80.., marks it changed */                  /* sub_141214390(skeleton, name) -> node; node+96 = u16 bone index */
#define RVA_FLOT     0xD09720u                   /* mulss xmm1,[rsp+70h] ; mulss xmm1,[rsi+34h] in sub_140D091E0 */
#define RVA_FLOT_RET 0xD0972Bu
static const unsigned char SITE_BYTES[5] = {0xE8, 0x44, 0x60, 0x1A, 0x00};
static const unsigned char FLOT_BYTES[11] = {0xF3,0x0F,0x59,0x4C,0x24,0x70, 0xF3,0x0F,0x59,0x4E,0x34};
extern void flot_tramp(void);
extern unsigned long long g_flot_return;

typedef long long (__fastcall *PLACE_FN)(char *model, float *m, char *name);
typedef void *(__fastcall *BODYXF_FN)(void *out, char *body);
typedef void *(__fastcall *TOMAT_FN)(void *xf, float *out);
static PLACE_FN g_place;
typedef char *(__fastcall *NODE_FN)(char *skel, const char *name);
static NODE_FN g_node;
typedef long long (__fastcall *SETBONE_FN)(char *bone, float *m);
static SETBONE_FN g_setbone;
static volatile LONG g_belt_on = 1;              /* F9: belt links placed by the plugin */
static volatile LONG g_belt_frames, g_belt_kept, g_belt_lost, g_belt_models;
static volatile float g_belt_scale, g_belt_crawl, g_belt_sign;
static volatile LONG g_probe_lines;              /* 12-18 PROBE (PLAN.md 9 step A): read-only, capped */
static BODYXF_FN g_bodyxf;
static TOMAT_FN g_tomat;

static char g_dir[MAX_PATH];
static volatile LONG g_on = 0;                  /* F7: anti-spin on EVERY wheel (test); track wheels always */
static volatile LONG g_flot_on = 1;             /* F4 */
static float g_mark = 0.117f, g_flot = 4.0f, g_offk = 0.25f, g_drag = 1.0f;
static volatile LONG g_pitch_on = 1;            /* F8 */
static float g_half = 0.56f, g_pmax = 25.0f, g_tau = 0.10f;
static volatile float g_pitch_peak;
static volatile LONG g_jumps;                   /* path resets after the truck was moved (garage, recover, teleport) */             /* largest |pitch| (deg) since the last stat line */

static float dot3(const float *a, const float *b);
/* per track wheel: recent hub path, keyed by the wheel model object */
#define NPATH 16
#define NHIST 64
typedef struct { char *model; LONGLONG t; int n, head; float pitch; float h[NHIST][3]; } PATH;
static PATH g_path[NPATH];
static LARGE_INTEGER g_qpf;

static PATH *path_for(char *model, LONGLONG now)
{
    int i, old = 0;
    for (i = 0; i < NPATH; i++) if (g_path[i].model == model) return &g_path[i];
    for (i = 1; i < NPATH; i++) if (g_path[i].t < g_path[old].t) old = i;
    memset(&g_path[old], 0, sizeof g_path[old]);
    g_path[old].model = model; g_path[old].t = now;
    return &g_path[old];
}

/* slope of the hub path over the last g_half m, in the (fwd, up) plane, radians; returns 0 if not enough path yet */
static int path_pitch(PATH *p, const float *pos, const float *up, const float *fwd, float *out)
{
    int i, k;
    float d[3], q[3];
    if (p->n == 0 || (d[0] = pos[0] - p->h[p->head][0], d[1] = pos[1] - p->h[p->head][1], d[2] = pos[2] - p->h[p->head][2],
                      d[0] * d[0] + d[1] * d[1] + d[2] * d[2] > 0.0004f)) {
        p->head = (p->head + 1) % NHIST;                        /* moved 2 cm: new sample */
        memcpy(p->h[p->head], pos, sizeof p->h[0]);
        if (p->n < NHIST) p->n++;
    }
    for (i = 1; i < p->n; i++) {
        k = (p->head - i + NHIST) % NHIST;
        q[0] = pos[0] - p->h[k][0]; q[1] = pos[1] - p->h[k][1]; q[2] = pos[2] - p->h[k][2];
        {
            float a = dot3(q, fwd), b = dot3(q, up);
            if (a * a + b * b >= g_half * g_half) {
                if (a * a + b * b > (g_half + 1.0f) * (g_half + 1.0f)) { p->n = 0; p->pitch = 0; return 0; }   /* gap in the path: start level */
                if (fabsf(a) < 0.25f) return 0;                     /* mostly up/down (dropped, lifted, settling): no slope to read */
                *out = atanf(b / a);
                return 1;
            }
        }
    }
    return 0;
}

static void pitch_rows(char *model, const float *pos, float *A, float *B)
{
    LARGE_INTEGER q; PATH *p; float target, dt, k, c, s, a2[3], b2[3], lim = g_pmax * 0.0174533f; int i;
    QueryPerformanceCounter(&q);
    p = path_for(model, q.QuadPart);
    dt = (float)(q.QuadPart - p->t) / (float)g_qpf.QuadPart;
    p->t = q.QuadPart;
    if (dt > 0.5f) { p->n = 0; p->pitch = 0; }                 /* new or long gap (load, garage): start again */
    if (p->n) {                                                 /* 12-18 owner screenshot: random tilts in the garage =
                                                                   the old path read against the truck's new spot */
        float j[3] = {pos[0] - p->h[p->head][0], pos[1] - p->h[p->head][1], pos[2] - p->h[p->head][2]};
        if (dot3(j, j) > 1.0f) { p->n = 0; p->pitch = 0; InterlockedIncrement(&g_jumps); }   /* > 1 m in one frame: moved, not driven */
    }
    if (!path_pitch(p, pos, A, B, &target)) target = p->pitch;  /* hold while stopped or still filling */
    if (target > lim) target = lim; if (target < -lim) target = -lim;
    k = dt > 0 ? 1.0f - expf(-dt / g_tau) : 0.0f;
    p->pitch += (target - p->pitch) * k;
    if (!g_pitch_on) return;
    if (fabsf(p->pitch) * 57.2958f > g_pitch_peak) g_pitch_peak = fabsf(p->pitch) * 57.2958f;
    c = cosf(p->pitch); s = sinf(p->pitch);
    for (i = 0; i < 3; i++) { a2[i] = A[i] * c - B[i] * s; b2[i] = B[i] * c + A[i] * s; }  /* B along the slope, A normal */
    memcpy(A, a2, sizeof a2); memcpy(B, b2, sizeof b2);
}
static volatile LONG g_calls, g_done, g_fallback_up, g_axle_row[3], g_err;
static volatile LONG g_mud_calls, g_mud_track, g_mud_err;
static volatile float g_mud_before, g_mud_after, g_mud_depth;   /* last track wheel in mud, for the log */
static volatile LONG g_sfs[8];                  /* distinct SoftForceScale values seen (x1000), checks the +0x78 offset */

static int is_track(char *wheel)
{
    float s = *(float *)(wheel + 0x78);
    LONG k = (LONG)(s * 1000.0f + 0.5f), i;
    for (i = 0; i < 8; i++) { if (g_sfs[i] == k) break; if (g_sfs[i] == 0) { InterlockedCompareExchange(&g_sfs[i], k, 0); break; } }
    return fabsf(s - g_mark) < 0.0005f;
}

/* blk = {game rsp, mud type (104 mud / 105 water), support as the game computed it} */
typedef struct { char *rsp; int type; float support; } FLOTBLK;
float flot_adjust(char *wheel, char *subst, char *rbp, FLOTBLK *blk)
{
    float s = blk->support;
    InterlockedIncrement(&g_mud_calls);
    if (!g_flot_on || blk->type == 105) return s;
    __try {
        float depth, thick, full, frac, *drag;
        if (!is_track(wheel)) return s;
        depth = *(float *)(wheel + 424);                       /* mud depth this step (stored just above) */
        thick = *(float *)(rbp + 0x100);                       /* painted mud thickness under the wheel */
        full = *(float *)(subst + 0x30);                       /* FullPushDepth */
        if (!(full > 1e-4f)) return s;
        frac = (depth - thick * 0.5f * g_offk) / full;
        if (frac < 0) frac = 0; if (frac > 1) frac = 1;
        InterlockedIncrement(&g_mud_track);
        g_mud_before = s;
        s = frac * *(float *)(blk->rsp + 0x70) * *(float *)(subst + 0x34) * g_flot;
        g_mud_after = s; g_mud_depth = depth;
        drag = (float *)(blk->rsp + 0x30);                     /* horizontal mud drag x, z (y = support, added later) */
        drag[0] *= g_drag; drag[2] *= g_drag;
    } __except (EXCEPTION_EXECUTE_HANDLER) { InterlockedIncrement(&g_mud_err); return blk->support; }
    return s;
}

static void tlog(const char *fmt, ...)
{
    char path[MAX_PATH], line[512];
    SYSTEMTIME t; va_list ap; FILE *f;
    GetLocalTime(&t);
    va_start(ap, fmt); _vsnprintf_s(line, sizeof line, _TRUNCATE, fmt, ap); va_end(ap);
    _snprintf_s(path, sizeof path, _TRUNCATE, "%s\\TrackPlugin.log", g_dir);
    if (fopen_s(&f, path, "a") == 0 && f) {
        fprintf(f, "%02d:%02d:%02d %s\n", t.wHour, t.wMinute, t.wSecond, line);
        fclose(f);
    }
}

static float dot3(const float *a, const float *b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
static void cross3(const float *a, const float *b, float *o)
{
    o[0] = a[1] * b[2] - a[2] * b[1]; o[1] = a[2] * b[0] - a[0] * b[2]; o[2] = a[0] * b[1] - a[1] * b[0];
}
static int norm3(float *v)
{
    float l = sqrtf(dot3(v, v));
    if (l < 1e-5f || l != l) return 0;
    v[0] /= l; v[1] /= l; v[2] /= l; return 1;
}

/* The truck body's up vector in world: same two game calls sub_140CDC1A0 uses for the wheel body, on wheel+16 (the
 * body the drivetrain pushes the reaction torque into). Checked: unit length and within 30 m of the wheel, else 0. */
static int chassis_up(char *wheel, const float *wpos, float *up)
{
    __declspec(align(16)) unsigned char xf[256];
    __declspec(align(16)) float m[16];
    char *body = *(char **)(wheel + 16);
    float d[3], l;
    if (!body) return 0;
    g_tomat(g_bodyxf(xf, body), m);
    l = sqrtf(dot3(m + 4, m + 4));
    if (l < 0.95f || l > 1.05f) return 0;
    d[0] = m[12] - wpos[0]; d[1] = m[13] - wpos[1]; d[2] = m[14] - wpos[2];
    if (dot3(d, d) > 900.0f) return 0;
    up[0] = m[4]; up[1] = m[5]; up[2] = m[6];
    return 1;
}

/* PROBE, read only: where does the game keep a NAMED part of the wheel mesh (link00 ...), world or unit-relative?
 * sub_140E827D0 resolves a name with sub_141214390([[model+464]+80], name) -> node, bone = [model+128] + 224 * node+96,
 * matrix rows at bone+80 (as set) and bone+144 (last sent). Logs the root, link00 and link27 of this model and of the
 * models in its child list (model+200 .. +208), against the wheel matrix the game just built. */
static void probe(char *model, const float *m)
{
    static const char *names[] = {"link00", "link27", "RootNode"};
    char *list[9]; int nm = 0, i, j;
    if (g_probe_lines > 120) return;
    list[nm++] = model;
    __try {
        char **b = *(char ***)(model + 200), **e = *(char ***)(model + 208);
        if (b && e > b && e - b < 16) for (; b < e && nm < 9; b++) list[nm++] = *b;
    } __except (EXCEPTION_EXECUTE_HANDLER) {}
    InterlockedIncrement(&g_probe_lines);
    tlog("PROBE model %p wheel pos %.3f %.3f %.3f  rows x %.2f %.2f %.2f y %.2f %.2f %.2f  children %d", model, m[12], m[13], m[14],
         m[0], m[1], m[2], m[4], m[5], m[6], nm - 1);
    for (i = 0; i < nm; i++) {
        __try {
            char *mo = list[i], *skel, *bones;
            if (!mo) continue;
            skel = *(char **)(*(char **)(mo + 464) + 80); bones = *(char **)(mo + 128);
            if (!skel || !bones) { tlog("PROBE   [%d] %p no skeleton/bones", i, mo); continue; }
            {
                unsigned short root = *(unsigned short *)(skel + 96);
                float *r = (float *)(bones + 224 * root + 80);
                tlog("PROBE   [%d] %p root bone %u  set pos %.3f %.3f %.3f", i, mo, root, r[12], r[13], r[14]);
            }
            for (j = 0; j < 3; j++) {
                char *node = g_node(skel, names[j]);
                if (!node) { tlog("PROBE   [%d] %s: not found", i, names[j]); continue; }
                {
                    unsigned short ix = *(unsigned short *)(node + 96);
                    float *r = (float *)(bones + 224 * ix + 80), *q = r + 16;
                    InterlockedIncrement(&g_probe_lines);
                    tlog("PROBE   [%d] %s bone %u set: x %.3f %.3f %.3f y %.3f %.3f %.3f z %.3f %.3f %.3f pos %.3f %.3f %.3f | sent pos %.3f %.3f %.3f",
                         i, names[j], ix, r[0], r[1], r[2], r[4], r[5], r[6], r[8], r[9], r[10], r[12], r[13], r[14], q[12], q[13], q[14]);
                }
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) { tlog("PROBE   [%d] read fault", i); }
    }
}

/* STEP B (PLAN.md 9): the belt is 55 named links link00..link54. Measured 12-18 06:47 (probe): a named part's matrix is
 * WORLD; the game sets the link positions from the mesh WITHOUT the wheel scale (link00 0.954 m below the hub on a 0.503
 * wheel: the belt drawn twice too big, owner "No bueno"). The plugin places every link itself after the root:
 * rest = each link's place relative to the root the first time it is seen; drawn at rest * wheel radius (wheel+148),
 * moved along the loop by the crawl distance (wheel spin wheel+412 rad/s x dt, mesh radius 1). Crawl direction: chosen by
 * comparing the spin with the hub's own travel along the bottom run (the bottom run stands still on the ground). */
#define NBELT 16
#define NLINK 64
#define NWHEEL 8
/* 12-18 07:40: every moving part is baked in UNIT space with no rotation of its own (the frame mirrors right on the
 * passenger side; links with their own rotation came out flipped through the belt). Rest places come from
 * TrackPlugin_mt65.txt (build_unit.py): link centre + angle along the loop, wheel centre + rolling radius, mesh units,
 * wheel-local axes x along the unit, y up, z axle. Each frame a part's LOCAL = rest local turned about z by d around its
 * rest centre, then moved to its new centre:  L = R0 Rz(d),  t = (t0 - C) Rz(d) + C'   (row vectors, metres = mesh x sc) */
static int g_lk_n, g_wh_n; static float g_lk_c[NLINK][2], g_lk_th[NLINK], g_wh_c[NWHEEL][2], g_wh_rr[NWHEEL], g_lk_pitch, g_orient;
static char g_wh_name[NWHEEL][16];
typedef struct { unsigned short ix; float R0[3][3], t0[3]; } PART;
typedef struct {
    char *model; int ok; PART lk[NLINK], wh[NWHEEL], dc[2]; int nwh; float ang[NWHEEL]; int mir;   /* dc: decal, decal_m */
    float crawl, corr, sign, last[3], lastw[3]; LONGLONG t; int haslast, bottom;
} BELT;
static BELT g_belt[NBELT];

static void belt_load(void)
{
    char path[MAX_PATH], line[160]; FILE *f; float A = 0; int k;
    _snprintf_s(path, sizeof path, _TRUNCATE, "%s\\TrackPlugin_mt65.txt", g_dir);
    if (fopen_s(&f, path, "r") || !f) { tlog("BELT data missing: %s", path); return; }
    while (fgets(line, sizeof line, f)) {
        char nm[32]; float x, y, z;
        if (sscanf_s(line, "link %31s %f %f %f", nm, (unsigned)sizeof nm, &x, &y, &z) == 4 && g_lk_n < NLINK) {
            g_lk_c[g_lk_n][0] = x; g_lk_c[g_lk_n][1] = y; g_lk_th[g_lk_n] = z; g_lk_n++;
        } else if (sscanf_s(line, "wheel %15s %f %f %f", nm, (unsigned)sizeof nm, &x, &y, &z) == 4 && g_wh_n < NWHEEL) {
            strcpy_s(g_wh_name[g_wh_n], sizeof g_wh_name[0], nm); g_wh_c[g_wh_n][0] = x; g_wh_c[g_wh_n][1] = y; g_wh_rr[g_wh_n] = z; g_wh_n++;
        }
    }
    fclose(f);
    for (k = 0; k < g_lk_n; k++) { int q = (k + 1) % g_lk_n; float dx = g_lk_c[q][0] - g_lk_c[k][0], dy = g_lk_c[q][1] - g_lk_c[k][1];
        g_lk_pitch += sqrtf(dx * dx + dy * dy); A += g_lk_c[k][0] * g_lk_c[q][1] - g_lk_c[q][0] * g_lk_c[k][1]; }
    if (g_lk_n) g_lk_pitch /= g_lk_n;
    g_orient = A > 0 ? 1.0f : -1.0f;                           /* loop counter-clockwise: wheels turn counter-clockwise */
    tlog("BELT data: %d links (pitch %.4f, loop %s), %d wheels", g_lk_n, g_lk_pitch, A > 0 ? "CCW" : "CW", g_wh_n);
}

static BELT *belt_for(char *model)
{
    int i, old = 0;
    for (i = 0; i < NBELT; i++) if (g_belt[i].model == model) return &g_belt[i];
    for (i = 1; i < NBELT; i++) if (g_belt[i].t < g_belt[old].t) old = i;
    memset(&g_belt[old], 0, sizeof g_belt[old]); g_belt[old].model = model;
    return &g_belt[old];
}

static int part_capture(PART *pt, char *skel, char *bones, const char *nm)
{
    char *node = g_node(skel, nm); float *W; int i, j;
    if (!node) return 0;
    pt->ix = *(unsigned short *)(node + 96);
    W = (float *)(bones + 224 * pt->ix + 16);
    for (i = 0; i < 3; i++) { for (j = 0; j < 3; j++) pt->R0[i][j] = W[4 * i + j]; pt->t0[i] = W[12 + i]; }
    return 1;
}

static int belt_capture(BELT *b, char *model)
{
    char *skel = *(char **)(*(char **)(model + 464) + 80), *bones = *(char **)(model + 128), nm[16]; int k;
    if (!skel || !bones || g_lk_n < 8) return 0;
    for (k = 0; k < g_lk_n; k++) {
        _snprintf_s(nm, sizeof nm, _TRUNCATE, "link%02d", k);
        if (!part_capture(&b->lk[k], skel, bones, nm)) return 0;
        if (fabsf(b->lk[k].t0[0]) + fabsf(b->lk[k].t0[1]) > 0.05f) return 0;   /* an old build with links on their chords */
    }
    for (k = 0; k < g_wh_n; k++) if (!part_capture(&b->wh[k], skel, bones, g_wh_name[k])) b->wh[k].ix = 0xFFFF;
    if (!part_capture(&b->dc[0], skel, bones, "decal")) b->dc[0].ix = 0xFFFF;
    if (!part_capture(&b->dc[1], skel, bones, "decal_m")) b->dc[1].ix = 0xFFFF;
    b->mir = -1;
    b->nwh = g_wh_n;
    b->bottom = 0; for (k = 1; k < g_lk_n; k++) if (g_lk_c[k][1] < g_lk_c[b->bottom][1]) b->bottom = k;
    b->sign = 0; b->ok = 1;
    InterlockedIncrement(&g_belt_models);
    tlog("BELT model %p: %d links, %d wheels found, rest R0 diag %.2f %.2f %.2f", model, g_lk_n, g_wh_n,
         b->lk[0].R0[0][0], b->lk[0].R0[1][1], b->lk[0].R0[2][2]);
    return 1;
}

static void part_write(char *bones, const PART *pt, float d, float cx, float cy, float nx, float ny, float sc)
{
    __declspec(align(16)) float out[16]; float c = cosf(d), s_ = sinf(d), C[3] = {cx * sc, cy * sc, 0}, v[3]; int i;
    char *bone;
    if (pt->ix == 0xFFFF) return;
    for (i = 0; i < 3; i++) {                               /* R0 Rz(d): rotate each row about z */
        out[4 * i + 0] = c * pt->R0[i][0] - s_ * pt->R0[i][1];
        out[4 * i + 1] = s_ * pt->R0[i][0] + c * pt->R0[i][1];
        out[4 * i + 2] = pt->R0[i][2]; out[4 * i + 3] = 0;
    }
    for (i = 0; i < 3; i++) v[i] = pt->t0[i] - C[i];
    out[12] = c * v[0] - s_ * v[1] + nx * sc;
    out[13] = s_ * v[0] + c * v[1] + ny * sc;
    out[14] = v[2]; out[15] = 1;
    bone = bones + 224 * pt->ix;
    memcpy(bone + 16, out, 64);
    *(DWORD *)(*(char **)(bone + 208) + 252) |= 1u;           /* skeleton changed: the game rebuilds world = local x parent */
}

/* 12-18 logo decal: two copies in one place, "decal" reads right on an unmirrored wheel, "decal_m" on a mirrored one
 * (the passenger side: the wheel matrix has a negative determinant). The other copy is shrunk into the hub. */
static int g_decal_swap;                         /* ini DecalSwap=1 if the logo reads backwards in game */
static void part_hide(char *bones, const PART *pt)
{
    __declspec(align(16)) float out[16]; int i, j; char *bone;
    if (pt->ix == 0xFFFF) return;
    for (i = 0; i < 3; i++) { for (j = 0; j < 3; j++) out[4 * i + j] = pt->R0[i][j] * 0.001f; out[4 * i + 3] = 0; }
    out[12] = out[13] = out[14] = 0; out[15] = 1;
    bone = bones + 224 * pt->ix;
    memcpy(bone + 16, out, 64);
    *(DWORD *)(*(char **)(bone + 208) + 252) |= 1u;
}

static void belt_place(char *model, char *wheel, const float *m)
{
    LARGE_INTEGER q; BELT *b = belt_for(model); float dt, sc, w, L; char *bones; int k;
    QueryPerformanceCounter(&q);
    dt = b->t ? (float)(q.QuadPart - b->t) / (float)g_qpf.QuadPart : 0; b->t = q.QuadPart;
    if (!b->ok && !belt_capture(b, model)) return;
    bones = *(char **)(model + 128);
    sc = *(float *)(wheel + 148); if (!(sc > 0.05f && sc < 5.0f)) return;
    g_belt_scale = sc; L = g_lk_pitch * g_lk_n;
    if (dt > 0.5f) { b->haslast = 0; dt = 0; }
    if (b->haslast) {
        float *W = (float *)(bones + 224 * b->lk[0].ix + 16), e[3] = {W[12] - b->lastw[0], W[13] - b->lastw[1], W[14] - b->lastw[2]};
        if (dot3(e, e) < 0.0025f) InterlockedIncrement(&g_belt_kept); else InterlockedIncrement(&g_belt_lost);
    }
    w = *(float *)(wheel + 412);
    {
        float hub_ds = 0, ds;
        if (b->haslast) {                                   /* hub travel along the bottom run, mesh units */
            int k0 = b->bottom, k1 = (b->bottom + 1) % g_lk_n; float tl[3], tw[3], dh[3]; int j;
            tl[0] = g_lk_c[k1][0] - g_lk_c[k0][0]; tl[1] = g_lk_c[k1][1] - g_lk_c[k0][1]; tl[2] = 0;
            for (j = 0; j < 3; j++) tw[j] = tl[0] * m[j] + tl[1] * m[4 + j] + tl[2] * m[8 + j];
            norm3(tw);
            for (j = 0; j < 3; j++) dh[j] = m[12 + j] - b->last[j];
            if (dot3(dh, dh) < 1.0f) hub_ds = -dot3(dh, tw) / sc;
        }
        if (b->sign == 0) {
            b->corr += w * dt * hub_ds;
            if (fabsf(b->corr) > 0.05f) { b->sign = b->corr > 0 ? 1.0f : -1.0f; tlog("BELT model %p: crawl direction %+.0f (spin x travel %.3f)", model, b->sign, b->corr); }
            ds = hub_ds;
        } else ds = b->sign * w * dt;                       /* spin: the belt spins in mud like the real one */
        b->crawl = fmodf(b->crawl + ds, L); if (b->crawl < 0) b->crawl += L;
        for (k = 0; k < b->nwh; k++) b->ang[k] = fmodf(b->ang[k] + g_orient * ds / g_wh_rr[k], 6.2831853f);
        g_belt_crawl = b->crawl; g_belt_sign = b->sign;
    }
    memcpy(b->last, m + 12, sizeof b->last);
    {
        float c[3], det; int mir, show;
        cross3(m, m + 4, c); det = dot3(c, m + 8); mir = det < 0;
        if (mir != b->mir) { b->mir = mir; tlog("BELT model %p: %s wheel, decal %s", model, mir ? "mirrored" : "unmirrored",
                                                (mir ^ g_decal_swap) ? "decal_m" : "decal"); }
        show = mir ^ g_decal_swap;
        part_write(bones, &b->dc[show], 0, 0, 0, 0, 0, sc);
        part_hide(bones, &b->dc[!show]);
    }
    if (!g_belt_on) { b->haslast = 0; return; }
    for (k = 0; k < g_lk_n; k++) {
        float f = fmodf(k + b->crawl / g_lk_pitch, (float)g_lk_n), fr, th, nx, ny; int i0, i1;
        i0 = (int)f; fr = f - i0; i0 %= g_lk_n; i1 = (i0 + 1) % g_lk_n;
        nx = g_lk_c[i0][0] * (1 - fr) + g_lk_c[i1][0] * fr;
        ny = g_lk_c[i0][1] * (1 - fr) + g_lk_c[i1][1] * fr;
        { float dth = g_lk_th[i1] - g_lk_th[i0]; while (dth > 3.14159265f) dth -= 6.2831853f; while (dth < -3.14159265f) dth += 6.2831853f;
          th = g_lk_th[i0] + dth * fr - g_lk_th[k]; }
        part_write(bones, &b->lk[k], th, g_lk_c[k][0], g_lk_c[k][1], nx, ny, sc);
        if (k == 0) { float *W = (float *)(bones + 224 * b->lk[0].ix + 16); b->lastw[0] = W[12]; b->lastw[1] = W[13]; b->lastw[2] = W[14]; }
    }
    for (k = 0; k < b->nwh; k++) {                          /* wheels roll on the belt: angle = travel / rolling radius */
        part_write(bones, &b->wh[k], b->ang[k], g_wh_c[k][0], g_wh_c[k][1], g_wh_c[k][0], g_wh_c[k][1], sc);
    }
    b->haslast = 1;
    InterlockedIncrement(&g_belt_frames);
}

long long __fastcall track_place(char *model, float *m, char *name)
{
    InterlockedIncrement(&g_calls);
    {
        __try {
            char *wheel = *(char **)(model + 712);
            float axle[3], up[3], r[3][3], out[3][3], det, best = -1, s;
            int i, k = 0, a, b;
            if (!wheel || !(g_on || is_track(wheel))) return g_place(model, m, name);
            axle[0] = *(float *)(wheel + 388); axle[1] = *(float *)(wheel + 392); axle[2] = *(float *)(wheel + 396);
            for (i = 0; i < 3; i++) { r[i][0] = m[4 * i]; r[i][1] = m[4 * i + 1]; r[i][2] = m[4 * i + 2]; }
            if (norm3(axle)) {
                for (i = 0; i < 3; i++) { float c = fabsf(dot3(r[i], axle)); if (c > best) { best = c; k = i; } }
            }                                                           /* else: local X, the cylinder axis */
            InterlockedIncrement(&g_axle_row[k]);
            { float c[3]; cross3(r[0], r[1], c); det = dot3(c, r[2]); }
            s = det < 0 ? -1.0f : 1.0f;
            if (!chassis_up(wheel, m + 12, up)) { up[0] = 0; up[1] = 1; up[2] = 0; InterlockedIncrement(&g_fallback_up); }
            /* "up" always goes in local Y (row 1) so a track mesh is modeled apex-up along +Y. Measured 12-17 17:56 in
             * game: the wheel model's axle is row 2 (local Z) on every wheel; row 1 only if the axle were local Y. */
            a = (k == 1) ? 0 : 1; b = 3 - k - a;
            memcpy(out[k], r[k], sizeof out[k]);
            norm3(out[k]);
            {
                float pa = dot3(up, out[k]);
                out[a][0] = up[0] - pa * out[k][0]; out[a][1] = up[1] - pa * out[k][1]; out[a][2] = up[2] - pa * out[k][2];
            }
            if (norm3(out[a])) {
                cross3(out[(b + 1) % 3], out[(b + 2) % 3], out[b]);     /* right-handed: row b = row b+1 x row b+2 */
                out[b][0] *= s; out[b][1] *= s; out[b][2] *= s;         /* keep the original handedness */
                if (is_track(wheel)) pitch_rows(model, m + 12, out[a], out[b]);   /* about the axle: same handedness */
                for (i = 0; i < 3; i++) { m[4 * i] = out[i][0]; m[4 * i + 1] = out[i][1]; m[4 * i + 2] = out[i][2]; }
                InterlockedIncrement(&g_done);
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) { InterlockedIncrement(&g_err); }
    }
    {
        long long rv = g_place(model, m, name);
        static DWORD last;
        __try {
            char *wheel = *(char **)(model + 712);
            if (g_node && wheel && is_track(wheel)) belt_place(model, wheel, m);
        } __except (EXCEPTION_EXECUTE_HANDLER) {}
        return rv;
    }
}

static int game_in_front(void)
{
    DWORD pid = 0; HWND h = GetForegroundWindow();
    if (!h) return 0;
    GetWindowThreadProcessId(h, &pid);
    return pid == GetCurrentProcessId();
}

static DWORD WINAPI key_thread(LPVOID p)
{
    SHORT last[6] = {0}, down; DWORD tick = 0;
    (void)p;
    for (;;) {
        Sleep(50);
        int front = game_in_front(), vk;
        for (vk = VK_F4; vk <= VK_F9; vk++) {
            /* 12-18: Ctrl + key, so the Skid Steer plugin's F8/F9 (version.dll) never toggle these too */
            down = front && (GetAsyncKeyState(VK_CONTROL) & 0x8000) && (GetAsyncKeyState(vk) & 0x8000) != 0;
            if (down && !last[vk - VK_F4]) {
                if (vk == VK_F7) { g_on = !g_on; tlog("F7: anti-spin on every wheel %s (track wheels always)", g_on ? "ON" : "OFF"); Beep(g_on ? 1200 : 500, g_on ? 120 : 200); }
                if (vk == VK_F4) { g_flot_on = !g_flot_on; tlog("F4: track flotation %s (x%.2f)", g_flot_on ? "ON" : "OFF", g_flot); Beep(g_flot_on ? 1000 : 400, g_flot_on ? 120 : 200); }
                if (vk == VK_F5) { g_flot *= 1.5f; tlog("F5: flotation x%.2f", g_flot); Beep(1400, 60); }
                if (vk == VK_F9) { g_belt_on = !g_belt_on; tlog("F9: belt links %s", g_belt_on ? "ON" : "OFF"); Beep(g_belt_on ? 1300 : 350, 120); }
                if (vk == VK_F8) { g_pitch_on = !g_pitch_on; tlog("F8: track pitch %s", g_pitch_on ? "ON" : "OFF"); Beep(g_pitch_on ? 1100 : 450, 120); }
                if (vk == VK_F6) { g_flot /= 1.5f; tlog("F6: flotation x%.2f", g_flot); Beep(600, 60); }
            }
            last[vk - VK_F4] = down;
        }
        if (++tick % 200 == 0 && (g_calls || g_mud_track)) {           /* every ~10 s */
            tlog("stat 10s: place calls=%ld rebuilt=%ld axle row x/y/z=%ld/%ld/%ld world-up fallback=%ld err=%ld | mud calls=%ld track=%ld err=%ld last track support %.1f -> %.1f at depth %.3f m (flotation %s x%.2f) | pitch %s peak %.1f deg (max %.0f, half %.2f m) resets %ld",
                 g_calls, g_done, g_axle_row[0], g_axle_row[1], g_axle_row[2], g_fallback_up, g_err,
                 g_mud_calls, g_mud_track, g_mud_err, g_mud_before, g_mud_after, g_mud_depth, g_flot_on ? "ON" : "OFF", g_flot,
                 g_pitch_on ? "ON" : "OFF", g_pitch_peak, g_pmax, g_half, g_jumps);
            g_pitch_peak = 0;
            if (g_belt_frames || g_belt_models) tlog("   belt %s: frames %ld models %ld kept %ld lost %ld scale %.3f crawl %.3f dir %+.0f",
                 g_belt_on ? "ON" : "OFF", g_belt_frames, g_belt_models, g_belt_kept, g_belt_lost, g_belt_scale, g_belt_crawl, g_belt_sign);
            g_belt_frames = g_belt_kept = g_belt_lost = 0;
            if (tick % 1200 == 0) tlog("   SoftForceScale values seen (x1000): %ld %ld %ld %ld %ld %ld %ld %ld (track marker %.3f)",
                 g_sfs[0], g_sfs[1], g_sfs[2], g_sfs[3], g_sfs[4], g_sfs[5], g_sfs[6], g_sfs[7], g_mark);
            g_calls = g_done = g_fallback_up = g_axle_row[0] = g_axle_row[1] = g_axle_row[2] = 0;
            g_mud_calls = g_mud_track = 0;
        }
    }
}

static void *alloc_near(unsigned char *target, size_t size)
{
    SYSTEM_INFO si; unsigned long long gran, a;
    GetSystemInfo(&si);
    gran = si.dwAllocationGranularity;
    for (a = ((unsigned long long)target & ~(gran - 1)) - gran; a > (unsigned long long)target - 0x7FF00000ull; a -= gran) {
        void *p = VirtualAlloc((void *)a, size, MEM_RESERVE | MEM_COMMIT, PAGE_EXECUTE_READWRITE);
        if (p) return p;
    }
    return 0;
}

static int install(void)
{
    unsigned char *base = (unsigned char *)GetModuleHandleA(NULL), *site = base + RVA_SITE, *stub;
    DWORD old; long long rel; char exe[MAX_PATH];

    GetModuleFileNameA(NULL, exe, sizeof exe);
    if (!strstr(exe, "\\Expeditions.exe")) return 0;          /* editor, converters: forward only, no log */
    if (memcmp(site, SITE_BYTES, sizeof SITE_BYTES) != 0) {
        tlog("hook site bytes differ (game updated or another mod patched it): hook NOT installed");
        return 0;
    }
    g_place = (PLACE_FN)(base + RVA_PLACE);
    g_bodyxf = (BODYXF_FN)(base + RVA_BODYXF);
    g_tomat = (TOMAT_FN)(base + RVA_TOMAT);
    g_node = (NODE_FN)(base + RVA_NODE);
    g_setbone = (SETBONE_FN)(base + RVA_SETBONE);
    if (site + 5 + *(int *)(site + 1) != (unsigned char *)g_place) { tlog("call target is not sub_140E827D0: NOT installed"); return 0; }

    stub = (unsigned char *)alloc_near(site, 64);
    if (!stub) { tlog("no memory near the exe for the jump stub: hook NOT installed"); return 0; }
    stub[0] = 0xFF; stub[1] = 0x25; *(DWORD *)(stub + 2) = 0;    /* jmp qword ptr [rip+0] */
    *(void **)(stub + 6) = (void *)track_place;

    rel = (long long)(stub - (site + 5));
    VirtualProtect(site, 5, PAGE_EXECUTE_READWRITE, &old);
    *(int *)(site + 1) = (int)rel;                              /* same call, new target: 4 bytes */
    VirtualProtect(site, 5, old, &old);
    FlushInstructionCache(GetCurrentProcess(), site, 5);
    tlog("hook installed at %p (stub %p). Anti-spin on every wheel starts %s (F7); track wheels (SoftForceScale %.3f) always.", site, stub, g_on ? "ON" : "OFF", g_mark);

    /* mud footprint: 11 bytes at 0x140D09720 -> jmp stub+16 (-> flot_tramp) + 6 nop. The only branch into the span
       (jbe at 0x140D0971A) targets its first byte. The RC patch cave (0x140D09700) returns to 0x140D09708, before it. */
    {
        unsigned char *fs = base + RVA_FLOT, *fstub = stub + 16;
        if (memcmp(fs, FLOT_BYTES, sizeof FLOT_BYTES) != 0) {
            tlog("mud footprint site bytes differ: flotation NOT installed (anti-spin still on)");
            return 1;
        }
        g_flot_return = (unsigned long long)(base + RVA_FLOT_RET);
        fstub[0] = 0xFF; fstub[1] = 0x25; *(DWORD *)(fstub + 2) = 0;
        *(void **)(fstub + 6) = (void *)flot_tramp;
        rel = (long long)(fstub - (fs + 5));
        VirtualProtect(fs, 11, PAGE_EXECUTE_READWRITE, &old);
        fs[0] = 0xE9; *(int *)(fs + 1) = (int)rel; memset(fs + 5, 0x90, 6);
        VirtualProtect(fs, 11, old, &old);
        FlushInstructionCache(GetCurrentProcess(), fs, 11);
        tlog("mud footprint hook installed at %p: track wheels in mud x%.2f support, sink offset x%.2f, drag x%.2f (F4 on/off %s, F5/F6 x1.5)",
             fs, g_flot, g_offk, g_drag, g_flot_on ? "ON" : "OFF");
    }
    return 1;
}

/* ---------------------------------------------------------------- hid.dll forwarding */
#include "hid_names.h"
extern void *g_hid[];

static int hid_init(void)
{
    char path[MAX_PATH]; HMODULE m; int i;
    GetSystemDirectoryA(path, MAX_PATH);
    strcat_s(path, sizeof path, "\\hid.dll");
    m = LoadLibraryA(path);
    if (!m) return 0;
    for (i = 0; i < (int)(sizeof HID_NAMES / sizeof HID_NAMES[0]); i++) g_hid[i] = (void *)GetProcAddress(m, HID_NAMES[i]);
    return 1;
}

static float ini_float(const char *ini, const char *key, float def)
{
    char v[32]; float f;
    GetPrivateProfileStringA("TrackPlugin", key, "", v, sizeof v, ini);
    return (v[0] && sscanf_s(v, "%f", &f) == 1 && f >= 0 && f < 1000) ? f : def;
}

BOOL WINAPI DllMain(HINSTANCE inst, DWORD why, LPVOID r)
{
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        char *slash, ini[MAX_PATH];
        DisableThreadLibraryCalls(inst);
        if (!hid_init()) return FALSE;
        QueryPerformanceFrequency(&g_qpf);
        GetModuleFileNameA(inst, g_dir, sizeof g_dir);
        slash = strrchr(g_dir, '\\'); if (slash) *slash = 0;
        _snprintf_s(ini, sizeof ini, _TRUNCATE, "%s\\TrackPlugin.ini", g_dir);
        g_on = GetPrivateProfileIntA("TrackPlugin", "StartOn", 0, ini) != 0;
        g_flot_on = GetPrivateProfileIntA("TrackPlugin", "FlotationOn", 1, ini) != 0;
        g_mark = ini_float(ini, "TrackMarker", g_mark);
        g_flot = ini_float(ini, "Flotation", g_flot);
        g_offk = ini_float(ini, "SinkOffset", g_offk);
        g_drag = ini_float(ini, "Drag", g_drag);
        g_pitch_on = GetPrivateProfileIntA("TrackPlugin", "PitchOn", 1, ini) != 0;
        g_half = ini_float(ini, "HalfLength", g_half);
        g_pmax = ini_float(ini, "PitchMax", g_pmax);
        g_tau = ini_float(ini, "PitchTau", g_tau);
        g_decal_swap = GetPrivateProfileIntA("TrackPlugin", "DecalSwap", 0, ini) != 0;
        belt_load();
        if (install()) CloseHandle(CreateThread(NULL, 0, key_thread, NULL, 0, NULL));
    }
    return TRUE;
}
