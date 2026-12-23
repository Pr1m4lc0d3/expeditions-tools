/* sherp_skid.c -- skid (tank) steering for Expeditions: A MudRunner Game, as a version.dll proxy.
 *
 * Skid steering was first proven in game on 2026-12-15 with a live instrumentation script; this DLL carries the same
 * hook so nothing else is needed.
 *
 * Expeditions.exe imports VERSION.dll, so a version.dll placed next to the exe loads first. All 17 exports jump
 * (versionstubs.asm) to the real System32 version.dll. NOT dinput8.dll: the Epic overlay hooks DirectInput8Create
 * and its "original" call landed on our proxy -> endless recursion -> stack overflow on launch (12-15 minidump).
 *
 * Hook: 0x140CF5CF9 inside the drivetrain sub_140CF5010 (13 bytes: movaps xmm0,xmm10 + movss xmm9,[mask]) is
 * replaced by a jmp to tramp.asm, which calls skid_adjust() with the wheel's drive torque. The 13 bytes are checked
 * first: on any other game build the plugin changes nothing and says so in the log.
 * v12 (12-19): plus a BODY TWIST at speed: a yaw impulse on the truck body sized by road speed (Yaw in the ini).
 * Control (v11, 12-19): v9's fixed push, but gear-independent and scaled by road speed: gentle standing still,
 *   stronger as the truck goes faster (StandPush -> FastPush over 0..FullSpeed rad/s mean wheel spin).
 * Control (v9, verified in game 12-17): a FIXED push while the player steers, no feedback loop:
 *   push = side * steer * K * Tref / nDriven, capped at Cap * Tref / nDriven per wheel, 0 the moment steering is let go.
 *   A wheel already WMax rad/s ahead of the truck's mean spin in its push direction gets no more (fades from 0.7*WMax),
 *   so one side can't free-spin and roll the truck (12-14). Speed-feedback versions (v4-v8) overshot or were too weak.
 * Steering comes from the player's input (keyboard A/D and arrows, XInput left stick), not the wheels' steering
 * position, which the game leaves where it was when the truck stops.
 * Which trucks: only those whose wheels never steer (all SteeringAngle 0), detected live; AnyTruck=1 = every truck.
 * Keys (only while the game window is in front): F9 on/off  F10 stronger  F11 weaker  F8 flip direction.
 * Settings: SherpSkid.ini next to the DLL.  Log: SherpSkid.log.
 */
#include <windows.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

#define RVA_SITE    0xCF5CF9u
#define RVA_RETURN  0xCF5D06u
#define RVA_NANMASK 0x22783A0u
static const unsigned char SITE_BYTES[13] = {0x41,0x0F,0x28,0xC2, 0xF3,0x44,0x0F,0x10,0x0D,0x9A,0x26,0x58,0x01};

extern void skid_tramp(void);
extern unsigned long long g_nanmask, g_return, g_site_rsp;

/* TRACE (12-17, measuring build): 10 Hz per wheel while a skid truck is driven -> SherpSkidTrace.csv next to the DLL.
 * brake = [game rsp+0x58]: if > 0.0001 the game multiplies this wheel's drive impulse by 0 (0x140CF5EA2), our push too.
 * split = [game rsp+0x54]: share of the drive impulse sent to the chassis instead of the wheel. */
static char g_dir[MAX_PATH];
static int g_tracing;          /* Trace=1 in the ini: per-wheel CSVs for diagnosis (off by default) */
static volatile float g_input;        /* player's steering input -1..1 (key thread): keyboard A/D + arrows, XInput stick */
static volatile int g_insrc;          /* 0 none, 1 keyboard, 2 gamepad */
static FILE *g_ctl; static long g_ctl_rows;
static void ctl_row(char *ctl, float in)
{
    int j;
    if (!g_tracing || g_ctl_rows > 20000) return;
    if (!g_ctl) {
        char path[MAX_PATH];
        _snprintf_s(path, sizeof path, _TRUNCATE, "%s\\SherpSkidCtl.csv", g_dir);
        if (fopen_s(&g_ctl, path, "w") || !g_ctl) { g_ctl = 0; return; }
        fprintf(g_ctl, "ms,input,src");
        for (j = 0; j < 128; j++) fprintf(g_ctl, ",c%03X", j * 4);
        fprintf(g_ctl, "\n");
    }
    fprintf(g_ctl, "%lu,%.3f,%d", GetTickCount(), in, g_insrc);
    for (j = 0; j < 128; j++) { float v = *(float *)(ctl + j * 4); fprintf(g_ctl, (v == v && v > -1e6f && v < 1e6f) ? ",%.4g" : ",x", v); }
    fprintf(g_ctl, "\n");
    if ((++g_ctl_rows & 31) == 0) fflush(g_ctl);
}
static FILE *g_trace; static long g_trace_rows; static DWORD g_t0;
static void trace_row(char *act, char *ctl, int wi, int side, char *w, float game_t, float add, float u, float diff, float target, int returning, int settle)
{
    float *sp = (float *)g_site_rsp;
    if (!g_tracing || g_trace_rows > 60000) return;
    if (!g_trace) {
        char path[MAX_PATH];
        _snprintf_s(path, sizeof path, _TRUNCATE, "%s\\SherpSkidTrace.csv", g_dir);
        if (fopen_s(&g_trace, path, "w") || !g_trace) { g_trace = 0; return; }
        g_t0 = GetTickCount();
        fprintf(g_trace, "ms,truck,wheel,side,torque_mode,steer_pos,throttle,gear,game_torque,plugin_add,wheel_u,input,wheel_target,input_held,settle,spin,f416,brake,split,mud\n");
    }
    fprintf(g_trace, "%lu,%p,%d,%d,%u,%.3f,%.3f,%d,%.1f,%.1f,%.1f,%.3f,%.3f,%d,%d,%.3f,%.3f,%.4f,%.4f,%.3f\n",
            GetTickCount() - g_t0, act, wi, side, *(unsigned *)(w + 280), *(float *)(ctl + 64), *(float *)(ctl + 68),
            *(int *)(act + 116), game_t, add, u, diff, target, returning, settle, *(float *)(w + 412), *(float *)(w + 416),
            sp ? sp[0x58 / 4] : -1.0f, sp ? sp[0x54 / 4] : -1.0f, *(float *)(w + 424));
    if ((++g_trace_rows & 63) == 0) fflush(g_trace);
}

static volatile LONG g_on = 1;
static int g_any = 0;                 /* AnyTruck=1: every truck (old F9 test mode); 0: only trucks whose wheels can't steer */

/* Auto mode: a truck counts as a skid truck when its wheels stay parallel (yaw within 1 deg) for 30 straight samples
 * of |steering input| >= 0.5. One non-parallel sample (a steering wheel) turns it back off. So a vehicle built with
 * SteeringAngle 0 on every wheel (Axolotl "Skid Steer" set) is skid steered, every normal truck is left alone. */
typedef struct { char *act; int skid; int evid; int anti; int returning; int settle; int step; float prevA, u, diff, target, uw[8], spd, sf, yaw, s0, ptgt; int gear, held, drv, pivot; } TRUCKSTATE;
static TRUCKSTATE g_tr[16];
/* v12 body twist: the game's own "wake body" helper, taken from its call at RVA 0xCF5F3C (E8 rel32) at install time */
typedef void (*BODYFN)(void *);
typedef void (*ANGFN)(void *, const float *);
static BODYFN g_wake = 0;
static float g_yaw = 0.1f, g_hold = 0.2f;
static TRUCKSTATE *state_of(char *act)
{
    int i, free_i = -1;
    for (i = 0; i < 16; i++) { if (g_tr[i].act == act) return &g_tr[i]; if (!g_tr[i].act && free_i < 0) free_i = i; }
    if (free_i < 0) { free_i = (int)(((ULONG_PTR)act >> 4) & 15); }
    g_tr[free_i].act = act; g_tr[free_i].skid = 0; g_tr[free_i].evid = 0; g_tr[free_i].anti = 0; g_tr[free_i].returning = 0; g_tr[free_i].settle = 0; g_tr[free_i].step = 0; g_tr[free_i].held = g_tr[free_i].drv = g_tr[free_i].pivot = 0; g_tr[free_i].s0 = g_tr[free_i].ptgt = 0; memset(g_tr[free_i].uw, 0, sizeof g_tr[free_i].uw); g_tr[free_i].prevA = g_tr[free_i].u = g_tr[free_i].diff = g_tr[free_i].target = 0;
    return &g_tr[free_i];
}
static float g_settle = 1.0f, g_tq0 = 125000.0f, g_sstand = 0.5f, g_sfast = 1.6f, g_vfull = 10.0f, g_lstand = 2.5f, g_K = 0.225f, g_wmax = 5.0f, g_cap = 0.3f, g_dz = 0.15f, g_flip = 1.0f;
static volatile LONG g_calls = 0, g_push = 0, g_gov = 0, g_err = 0;
static HMODULE g_self;

static void slog(const char *fmt, ...)
{
    char path[MAX_PATH], line[512];
    SYSTEMTIME t; va_list ap; FILE *f;
    GetLocalTime(&t);
    va_start(ap, fmt); _vsnprintf_s(line, sizeof line, _TRUNCATE, fmt, ap); va_end(ap);
    _snprintf_s(path, sizeof path, _TRUNCATE, "%s\\SherpSkid.log", g_dir);
    if (fopen_s(&f, path, "a") == 0 && f) {
        fprintf(f, "%02d:%02d:%02d %s\n", t.wHour, t.wMinute, t.wSecond, line);
        fclose(f);
    }
}

/* ---------------------------------------------------------------- the torque adjustment (game thread) */
float skid_adjust(char *act, char *wheel, char *rbp, float torque)
{
    InterlockedIncrement(&g_calls);
    if (!g_on) return torque;
    __try {
        char *truck = *(char **)(act + 0x30);
        char *ctl = *(char **)(truck + 128);
        float sf = 1.0f, wlim = 5.0f, steer = *(float *)(ctl + 64), a = fabsf(steer), st, cx = 0, cz = 0, ax, az, d, tref, wv, wsum = 0, wmean, add, cap;
        char **v0, **v1, *me_side_w = 0, *w0;
        int n, i, nd = 0, side = 0;
        TRUCKSTATE *ts;

        v0 = *(char ***)(truck + 600); v1 = *(char ***)(truck + 608);
        n = (int)(v1 - v0);
        if (n <= 0 || n > 32) return torque;
        for (i = 0; i < n; i++) {
            char *w = *(char **)(v0[i] + 712);
            cx += *(float *)(w + 364); cz += *(float *)(w + 372);
            wsum += *(float *)(w + 412);
            if (*(unsigned *)(w + 280) != 0) nd++;
            if (w == wheel) me_side_w = w;
        }
        if (!me_side_w) return torque;
        if (nd < 1) nd = 1;
        w0 = *(char **)(v0[0] + 712);
        ts = state_of(act);

        if (!g_any) {
            if (wheel == w0 && a >= 0.5f) {            /* one sample per truck step */
                float x0 = *(float *)(w0 + 388), z0 = *(float *)(w0 + 396), l0 = sqrtf(x0 * x0 + z0 * z0), worst = 1.0f, deg;
                for (i = 1; i < n && l0 > 1e-4f; i++) {
                    char *w = *(char **)(v0[i] + 712);
                    float x = *(float *)(w + 388), z = *(float *)(w + 396), l = sqrtf(x * x + z * z), c;
                    if (l < 1e-4f) continue;
                    c = fabsf(x * x0 + z * z0) / (l * l0);
                    if (c < worst) worst = c;
                }
                /* hysteresis (12-16: a 1 deg trip flapped the Axolotl on/off 6x in 25 s):
                 * ON after 30 samples within 1 deg; OFF only after 15 samples beyond 6 deg (a real steering truck
                 * shows 10+ deg at half lock). Anything in between keeps the current state. */
                deg = acosf(worst > 1.0f ? 1.0f : worst) * 57.29578f;
                if (deg > 6.0f) {
                    ts->evid = 0;
                    if (ts->skid && ++ts->anti >= 15) { ts->skid = 0; slog("truck %p steers its wheels (%.1f deg): skid steer off for it", act, deg); }
                } else {
                    ts->anti = 0;
                    if (deg < 1.0f && !ts->skid && ++ts->evid >= 30) { ts->skid = 1; slog("truck %p never turns its wheels: skid steer ON for it", act); }
                }
            }
            if (!ts->skid) return torque;
        }

        /* v7 (12-17), from the 12-17 trace:
         *  - INPUT: ctl+64 is the steering POSITION and holds while stopped (0.77 for 7 s after release), so v6 kept
         *    turning untouched. Steering now comes from the player's input (g_input: keyboard A/D + arrows, or the
         *    XInput left stick, read on the key thread). The control block is dumped to SherpSkidCtl.csv to find the
         *    game's own input field.
         *  - PER-WHEEL TARGETS: the same push per side spun the fronts to 14 rad/s while the rears sat near 0. Each wheel
         *    now has its own target, common + side*steer*WMax (common = the truck's mean wheel spin, i.e. the engine's
         *    forward/back motion), and its own low-passed P push: a free-spinning wheel backs off, a held one pushes.
         *  - After the input is let go: the same per-wheel loop with steer 0 for Settle seconds (stops the turn), then
         *    the plugin adds nothing. */
        cx /= n; cz /= n;
        ax = *(float *)(w0 + 388); az = *(float *)(w0 + 396);
        d = (*(float *)(wheel + 364) - cx) * ax + (*(float *)(wheel + 372) - cz) * az;
        side = d >= 0 ? 1 : -1;
        wv = *(float *)(wheel + 412);
        wmean = wsum / n;
        /* v11 SPEED-SCALED PUSH (owner 12-19 10:00: "tone it down when in first gear or in low. And as the gears increase,
         * the amount of side to side torque must increase ... no matter the speed").
         * Traces 12-19: the v9 push followed the CURRENT GEAR's multiplier [rbp-0x80] (125000 in 1st, ~93000 in 3rd), so
         * it was strongest standing still (violent pivot, split +-2.96 rad/s) and weakest in top gear (split 0.8-1.0).
         * Now: the gear multiplier is replaced by a fixed TorqueRef, and the push is scaled by road speed
         * (truck's mean wheel spin): StandPush at a standstill rising to FastPush at FullSpeed rad/s and above.
         * The pivot's spin limit also rises with speed, StandLimit -> WMax, so a standing pivot stays slow. */
        {
            float v = fabsf(wmean), f = v / g_vfull;
            if (f > 1.0f) f = 1.0f;
            sf = g_sstand + (g_sfast - g_sstand) * f;
            wlim = g_lstand + (g_wmax - g_lstand) * f;
            tref = fabsf(*(float *)(act + 0xCC)) * fabsf(*(float *)(act + 0xD8)) * g_tq0 * sf;
            if (wheel == w0) { ts->spd = v; ts->sf = sf; ts->gear = *(int *)(act + 116); }
        }
        {
            int wi = 0, active;
            float in = g_input, ain = fabsf(in), target = 0, raw = 0, e;
            for (i = 0; i < n; i++) if (*(char **)(v0[i] + 712) == wheel) wi = i;
            if (wi > 7) wi = 7;
            if (wheel == w0) {
                int held = ain >= g_dz;
                ts->step++;
                /* v13 DRIVEN-TRUCK GATE (12-20): g_input is the player's keys/stick, read globally, so a parked skid
                 * truck spun while he drove a drone or the snowmobile. The 12-20 trace (trace_1220a) shows the game's
                 * own steering position (ctl+64) follows the input only on the truck he is driving: it heads for -1
                 * on input +1 (and +1 on input -1) at about 3/s; on a truck he left, it stays frozen or creeps under
                 * 0.07/s. So a press counts only once ctl+64 has moved 0.15 toward that end since the press began,
                 * or already sits at it. Replayed on the trace: 0 of 409 held drone samples push, 237 of 268 in the
                 * Axolotl (the misses are the first tenth of a second of each press). */
                if (held) {
                    float tg = in > 0 ? -1.0f : 1.0f;
                    if (!ts->held || tg != ts->ptgt) { ts->drv = 0; ts->s0 = steer; ts->ptgt = tg; }
                    if (fabsf(steer - tg) < 0.02f || (steer - ts->s0) * tg >= 0.15f) ts->drv = 1;
                } else ts->drv = 0;
                ts->held = held;
                active = held && ts->drv;
                /* v14 PIVOT HOLD (12-20 owner: standing turn "wanders and continues to turn after letting go").
                 * trace_1220a: in a standing pivot the sides ran unequal (L -6.8, R +0.5 rad/s: the truck rolled back
                 * ~2 rad/s while turning), and on release the plugin added 0 with brake 0 and throttle 0, so the wheels
                 * coasted 0.6-1 s. A pivot = a press that starts slow (mean spin < 1.5 rad/s) with no throttle; it ends
                 * on any throttle or when Settle runs out. See the hold below. */
                {
                    float thr = fabsf(*(float *)(ctl + 68));
                    if (active && !ts->returning && !ts->pivot) ts->pivot = thr <= 0.05f && ts->spd < 1.5f;
                    if (thr > 0.05f) ts->pivot = 0;
                }
                if (active) ts->settle = (int)(60 * g_settle);
                else if (ts->settle > 0) ts->settle--;
                if (!active && ts->settle <= 0) ts->pivot = 0;
                ts->returning = active;                              /* reused: 1 = input held */
            }
            active = ts->returning;
            if (active) {
                st = (in > 0 ? 1.0f : -1.0f) * (ain - g_dz) / (1.0f - g_dz);
                if (*(int *)(act + 116) < 0) st = -st;
                target = g_flip * side * st * g_wmax;               /* this wheel's lead over the common spin */
            }
            /* v9 FIXED PUSH (12-17, owner chose it after v5-v8 feedback loops overshot or were too weak):
             * push = side * steer * K*Tref/nd, like skid-steer levers; nothing re-measures, so nothing overshoots.
             * Release = 0 push. Only limit: a wheel already running WMax ahead of the truck's mean spin in its push
             * direction gets no more (fades out from 0.7*WMax), so it can't spin up or roll the truck (12-14 rollover). */
            if (active) {
                float dir = target >= 0 ? 1.0f : -1.0f, lead = (wv - wmean) * dir, lim = 1.0f;
                if (lead > wlim) lim = 0.0f;
                else if (lead > 0.7f * wlim) lim = (wlim - lead) / (0.3f * wlim);
                raw = g_K * tref / nd * (target / g_wmax) * lim;
            }
            (void)e;
            ts->uw[wi] = active ? raw : 0.0f;
            add = ts->uw[wi];
            /* v14 hold: pure speed damping (torque against spin, nothing to overshoot, unlike the v5-v8 target loops).
             * Turning: every wheel gets -kd * mean spin, so the shared roll dies and the truck turns about its middle.
             * Released: each wheel gets -kd * its own spin for Settle seconds, so the pivot stops. */
            if (ts->pivot && g_hold > 0) {
                float kd = g_hold * tref / nd / g_wmax;
                if (active) add -= kd * wmean;
                else if (ts->settle > 0) add = -kd * wv;
            }
            if (wheel == w0) { ts->diff = in; ts->target = target; ts->u = add; }
            /* v12 BODY TWIST (owner 12-19 10:35 "Body twist"): at speed the wheel split went into tire slip (trace 3: 6 rad/s
             * split, truck would not turn), so turning at speed now comes from a yaw impulse on the truck body itself,
             * through the same Havok call the game uses for wheel spin ((body+0x150)->vfunc+0xC8, angular impulse,
             * world vector, per step = torque/60). Size: Yaw * TorqueRef * steer * (K/0.225) * speed fraction (0 at a
             * standstill, full at FullSpeed), so a standing pivot is still the wheels' job. Yaw sign: the wheel pushes
             * u_i = side*st*... give a body yaw about +Y of -sum(u_i*d_i), so the twist is -flip*st (same as the pushes). */
            if (wheel == w0) ts->yaw = 0;
            if (wheel == w0 && active && g_wake && g_yaw > 0) {
                char *body = *(char **)(wheel + 0x10);
                float f = ts->spd / g_vfull;
                if (f > 1.0f) f = 1.0f;
                if (body && f > 0.01f) {
                    __declspec(align(16)) float imp[4];
                    float y = -g_flip * st * g_yaw * g_tq0 * (g_K / 0.225f) * f;
                    void **vt = *(void ***)(body + 0x150);
                    imp[0] = 0; imp[1] = y / 60.0f; imp[2] = 0; imp[3] = 0;
                    g_wake(body);
                    ((ANGFN)vt[0xC8 / 8])(body + 0x150, imp);
                    ts->yaw = y;
                }
            }
            if ((ts->step % 6) == 0) {
                trace_row(act, ctl, wi, side, wheel, torque, add, ts->uw[wi], in, wmean + target, active, ts->settle);
                if (wheel == w0) ctl_row(ctl, in);
            }
        }
        if (add == 0) return torque;
        cap = g_cap * tref / nd;
        if (add > cap) add = cap; else if (add < -cap) add = -cap;
        if (!(add == add)) return torque;          /* NaN guard */
        InterlockedIncrement(&g_push);
        return torque + add;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        InterlockedIncrement(&g_err);
        return torque;
    }
}

/* ---------------------------------------------------------------- settings + keys (own thread) */
static float ini_f(const char *key, float def)
{
    char path[MAX_PATH], buf[64], dflt[64];
    _snprintf_s(path, sizeof path, _TRUNCATE, "%s\\SherpSkid.ini", g_dir);
    _snprintf_s(dflt, sizeof dflt, _TRUNCATE, "%g", def);
    GetPrivateProfileStringA("SherpSkid", key, dflt, buf, sizeof buf, path);
    return (float)atof(buf);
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
    SHORT last[256] = {0};
    DWORD tick = 0;
    (void)p;
    for (;;) {
        int vk;
        Sleep(50);
        if (game_in_front()) {
            static DWORD (WINAPI *xget)(DWORD, void *) = 0; static int xtried = 0;
            float kin = 0, pin = 0;
            if ((GetAsyncKeyState('D') | GetAsyncKeyState(VK_RIGHT)) & 0x8000) kin += 1;
            if ((GetAsyncKeyState('A') | GetAsyncKeyState(VK_LEFT)) & 0x8000) kin -= 1;
            if (!xtried) { HMODULE x = LoadLibraryA("xinput1_4.dll"); xtried = 1; if (x) xget = (DWORD (WINAPI *)(DWORD, void *))GetProcAddress(x, "XInputGetState"); }
            if (xget) {
                unsigned char st[16]; int pad;
                for (pad = 0; pad < 4; pad++) if (xget(pad, st) == 0) { short lx = *(short *)(st + 8); if (lx > 8000 || lx < -8000) { pin = lx / 32767.0f; break; } }
            }
            if (kin != 0) { g_input = kin; g_insrc = 1; } else if (pin != 0) { g_input = pin; g_insrc = 2; } else { g_input = 0; g_insrc = 0; }
        } else { g_input = 0; g_insrc = 0; }
        if (game_in_front()) {
            for (vk = 0x77; vk <= 0x7A; vk++) {            /* F8..F11 */
                SHORT down = (GetAsyncKeyState(vk) & 0x8000) != 0;
                if (down && !last[vk]) {
                    if (vk == 0x78) { g_on = !g_on; slog("F9: skid steer %s", g_on ? "ON" : "OFF"); Beep(g_on ? 1000 : 400, g_on ? 120 : 200); }
                    if (vk == 0x79) { g_K *= 1.5f; slog("F10: K=%.3f", g_K); Beep(1400, 60); }
                    if (vk == 0x7A) { g_K /= 1.5f; slog("F11: K=%.3f", g_K); Beep(600, 60); }
                    if (vk == 0x77) { g_flip = -g_flip; slog("F8: flip=%g", g_flip); Beep(800, 250); }
                }
                last[vk] = down;
            }
        }
        if (++tick % 200 == 0 && g_on) {                   /* every ~10 s while on */
            slog("stat 10s: calls=%ld push=%ld err=%ld K=%.3f", g_calls, g_push, g_err, g_K);
            { int q; for (q = 0; q < 16; q++) if (g_tr[q].act && g_tr[q].skid) slog("   truck %p: input %.2f, target %.2f, push %.0f, gear %d, speed %.1f rad/s, strength x%.2f, body twist %.0f", g_tr[q].act, g_tr[q].diff, g_tr[q].target, g_tr[q].u, g_tr[q].gear, g_tr[q].spd, g_tr[q].sf, g_tr[q].yaw); }
            g_calls = g_push = g_gov = 0;
        }
    }
}

/* ---------------------------------------------------------------- patching */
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
    unsigned char patch[13];
    DWORD old;
    long long rel;
    char exe[MAX_PATH];

    GetModuleFileNameA(NULL, exe, sizeof exe);
    if (!strstr(exe, "\\Expeditions.exe")) return 0;          /* editor, ResourceConverter etc.: forward only, no log */
    if (memcmp(site, SITE_BYTES, sizeof SITE_BYTES) != 0) {
        slog("hook site bytes differ (game updated or another mod patched it): hook NOT installed");
        return 0;
    }
    g_nanmask = (unsigned long long)(base + RVA_NANMASK);
    g_return = (unsigned long long)(base + RVA_RETURN);

    {   /* body-twist helper: the game's call at RVA 0xCF5F3C must be E8 rel32 followed by lea rcx,[rbx+0x150] */
        static const unsigned char after[] = { 0x48, 0x8D, 0x8B, 0x50, 0x01, 0x00, 0x00 };
        unsigned char *c = base + 0xCF5F3C;
        if (c[0] == 0xE8 && memcmp(c + 5, after, sizeof after) == 0) {
            g_wake = (BODYFN)(c + 5 + *(int *)(c + 1));
            slog("body twist ready: wake helper at %p, Yaw=%.3f", (void *)g_wake, g_yaw);
        } else slog("body twist OFF: game code at the helper call differs");
    }
    stub = (unsigned char *)alloc_near(site, 64);
    if (!stub) { slog("no memory near the exe for the jump stub: hook NOT installed"); return 0; }
    stub[0] = 0xFF; stub[1] = 0x25; *(DWORD *)(stub + 2) = 0;    /* jmp qword ptr [rip+0] */
    *(void **)(stub + 6) = (void *)skid_tramp;

    rel = (long long)(stub - (site + 5));
    patch[0] = 0xE9; *(int *)(patch + 1) = (int)rel;
    memset(patch + 5, 0x90, 8);
    VirtualProtect(site, sizeof patch, PAGE_EXECUTE_READWRITE, &old);
    memcpy(site, patch, sizeof patch);
    VirtualProtect(site, sizeof patch, old, &old);
    FlushInstructionCache(GetCurrentProcess(), site, sizeof patch);
    slog("hook installed at %p (stub %p). K=%.3f WMax=%.2f Cap=%.2f DeadZone=%.2f, starts %s (F9 toggles), %s",
         site, stub, g_K, g_wmax, g_cap, g_dz, g_on ? "ON" : "OFF", g_any ? "ANY truck (test mode)" : "auto: only trucks whose wheels cannot steer");
    return 1;
}

/* ---------------------------------------------------------------- version.dll forwarding */
#include "ver_names.h"
extern void *g_ver[];

static int ver_init(void)
{
    char path[MAX_PATH];
    HMODULE m;
    int i;
    GetSystemDirectoryA(path, MAX_PATH);
    strcat_s(path, sizeof path, "\\version.dll");
    m = LoadLibraryA(path);
    if (!m) return 0;
    for (i = 0; i < (int)(sizeof VER_NAMES / sizeof VER_NAMES[0]); i++) g_ver[i] = (void *)GetProcAddress(m, VER_NAMES[i]);
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE inst, DWORD why, LPVOID r)
{
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        char *slash;
        g_self = inst;
        DisableThreadLibraryCalls(inst);
        if (!ver_init()) return FALSE;
        GetModuleFileNameA(inst, g_dir, sizeof g_dir);
        slash = strrchr(g_dir, '\\'); if (slash) *slash = 0;
        g_K = ini_f("K", 0.225f); g_settle = ini_f("Settle", 1.0f); g_tq0 = ini_f("TorqueRef", 125000.0f); g_sstand = ini_f("StandPush", 0.5f); g_sfast = ini_f("FastPush", 1.6f); g_vfull = ini_f("FullSpeed", 10.0f); if (g_vfull < 0.5f) g_vfull = 0.5f; g_lstand = ini_f("StandLimit", 2.5f); g_yaw = ini_f("Yaw", 0.1f); g_hold = ini_f("Hold", 0.2f); g_wmax = ini_f("WMax", 5.0f); g_cap = ini_f("Cap", 0.3f);
        g_dz = ini_f("DeadZone", 0.15f); g_on = ini_f("StartOn", 1.0f) != 0.0f; g_any = ini_f("AnyTruck", 0.0f) != 0.0f; g_flip = ini_f("Flip", 1.0f) < 0 ? -1.0f : 1.0f; g_tracing = ini_f("Trace", 0.0f) != 0.0f;
        if (g_wmax < 0.5f) g_wmax = 0.5f;
        if (install()) CloseHandle(CreateThread(NULL, 0, key_thread, NULL, 0, NULL));
    }
    return TRUE;
}
