/*
 * gl3d.c - the 3D table drawn with OpenGL 3.3 (--3d): scene3d.c says what
 * stands where, this draws it.
 *
 * A picture is made in four passes:
 *   1. the page: each layer of it (the floor, the tops, the ramps' floors)
 *      from palette entries to colours, by the palette as it is and the lamps
 *      as they are. Only when either changed. By --hd's rule (hd.c): a pixel
 *      is of the one page or the other if the game's page has that one's
 *      byte, else the game's own pixel. A second texture has only what is
 *      brighter than its other picture, a lit lamp's light;
 *   2. the shadows of the one light that casts them, from the upper left as
 *      the artist had it;
 *   3. the scene, four samples a pixel;
 *   4. that onto the window, with the scoreboard flat over it.
 *
 * All in the page's own axes, x right, y down the page, z up. That is a left
 * hand's, so nothing here goes by which way round a triangle is.
 *
 * Never vsync: the game waits for an emulated retrace 1.4 ms long on this
 * thread. The GPU does the work; the CPU's part is a few dozen calls.
 *
 * Only the window and its context differ between the systems: SDL's, or on
 * Windows WGL's (below, "the window").
 */
#include "gl3d.h"
#include <math.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#undef near                             /* windows.h's own, as empty words */
#undef far
#define APIENTRY_ APIENTRY
#else
#include <SDL.h>
#define APIENTRY_
#endif

/* ---- OpenGL, the part of it used here ------------------------------------------- */

enum {
    G_TRIANGLES = 4, G_DEPTH_TEST = 0xB71, G_BLEND = 0xBE2, G_UBYTE = 0x1401, G_UINT = 0x1405, G_FLOAT = 0x1406, G_RGBA = 0x1908,
    G_BGRA = 0x80E1, G_RED = 0x1903, G_NEAREST = 0x2600, G_LINEAR = 0x2601, G_LINEAR_MIP_LINEAR = 0x2703,
    G_MAG = 0x2800, G_MIN = 0x2801, G_WRAP_S = 0x2802, G_WRAP_T = 0x2803, G_CLAMP = 0x812F, G_TEX2D = 0xDE1, G_ANISO = 0x84FE,
    G_R8 = 0x8229, G_RGBA8 = 0x8058, G_SRGB8_A8 = 0x8C43, G_RGBA16F = 0x881A, G_RGBA8UI = 0x8D7C, G_R8UI = 0x8232, G_RG8UI = 0x8238, G_RG_INT = 0x8228,
    G_RGBA_INT = 0x8D99, G_RED_INT = 0x8D94, G_DEPTH24 = 0x81A6, G_DEPTH = 0x1902, G_COMPARE_MODE = 0x884C, G_COMPARE_REF = 0x884E,
    G_TEXTURE0 = 0x84C0, G_ARRAY = 0x8892, G_ELEMENTS = 0x8893, G_STATIC = 0x88E4, G_FRAG = 0x8B30, G_VERT = 0x8B31,
    G_COMPILED = 0x8B81, G_LINKED = 0x8B82, G_FBO = 0x8D40, G_READ_FBO = 0x8CA8, G_DRAW_FBO = 0x8CA9, G_COLOR0 = 0x8CE0,
    G_DEPTH_AT = 0x8D00, G_RBO = 0x8D41, G_COMPLETE = 0x8CD5, G_FB_SRGB = 0x8DB9, G_UNPACK = 0xCF5, G_POLY_OFFSET = 0x8037,
    G_RENDERER = 0x1F01, G_COLOR_BIT = 0x4000, G_DEPTH_BIT = 0x100
};
#define GL_LIST(X) \
    X(void, Enable, (unsigned)) X(void, Disable, (unsigned)) X(void, Viewport, (int, int, int, int)) X(void, Clear, (unsigned)) \
    X(void, ClearColor, (float, float, float, float)) X(void, PolygonOffset, (float, float)) X(const unsigned char *, GetString, (unsigned)) \
    X(unsigned, GetError, (void)) X(void, PixelStorei, (unsigned, int)) X(void, ColorMask, (unsigned char, unsigned char, unsigned char, unsigned char)) \
    X(void, GenTextures, (int, unsigned *)) X(void, DeleteTextures, (int, const unsigned *)) X(void, BindTexture, (unsigned, unsigned)) \
    X(void, ActiveTexture, (unsigned)) X(void, TexParameteri, (unsigned, unsigned, int)) \
    X(void, TexImage2D, (unsigned, int, int, int, int, int, unsigned, unsigned, const void *)) \
    X(void, TexSubImage2D, (unsigned, int, int, int, int, int, unsigned, unsigned, const void *)) X(void, GenerateMipmap, (unsigned)) \
    X(void, GenBuffers, (int, unsigned *)) X(void, DeleteBuffers, (int, const unsigned *)) X(void, BindBuffer, (unsigned, unsigned)) \
    X(void, BufferData, (unsigned, ptrdiff_t, const void *, unsigned)) \
    X(void, GenVertexArrays, (int, unsigned *)) X(void, DeleteVertexArrays, (int, const unsigned *)) X(void, BindVertexArray, (unsigned)) \
    X(void, EnableVertexAttribArray, (unsigned)) X(void, VertexAttribPointer, (unsigned, int, unsigned, unsigned char, int, const void *)) \
    X(void, DrawElements, (unsigned, int, unsigned, const void *)) X(void, DrawArrays, (unsigned, int, int)) \
    X(unsigned, CreateShader, (unsigned)) X(void, ShaderSource, (unsigned, int, const char *const *, const int *)) X(void, CompileShader, (unsigned)) \
    X(void, GetShaderiv, (unsigned, unsigned, int *)) X(void, GetShaderInfoLog, (unsigned, int, int *, char *)) X(void, DeleteShader, (unsigned)) \
    X(unsigned, CreateProgram, (void)) X(void, AttachShader, (unsigned, unsigned)) X(void, LinkProgram, (unsigned)) \
    X(void, GetProgramiv, (unsigned, unsigned, int *)) X(void, GetProgramInfoLog, (unsigned, int, int *, char *)) X(void, UseProgram, (unsigned)) \
    X(int, GetUniformLocation, (unsigned, const char *)) X(void, Uniform1i, (int, int)) X(void, Uniform1f, (int, float)) \
    X(void, Uniform2f, (int, float, float)) X(void, Uniform3f, (int, float, float, float)) X(void, Uniform4f, (int, float, float, float, float)) \
    X(void, Uniform4fv, (int, int, const float *)) X(void, UniformMatrix4fv, (int, int, unsigned char, const float *)) \
    X(void, GenFramebuffers, (int, unsigned *)) X(void, DeleteFramebuffers, (int, const unsigned *)) X(void, BindFramebuffer, (unsigned, unsigned)) \
    X(void, FramebufferTexture2D, (unsigned, unsigned, unsigned, unsigned, int)) X(unsigned, CheckFramebufferStatus, (unsigned)) \
    X(void, GenRenderbuffers, (int, unsigned *)) X(void, DeleteRenderbuffers, (int, const unsigned *)) X(void, BindRenderbuffer, (unsigned, unsigned)) \
    X(void, RenderbufferStorageMultisample, (unsigned, int, unsigned, int, int)) X(void, FramebufferRenderbuffer, (unsigned, unsigned, unsigned, unsigned)) \
    X(void, DrawBuffers, (int, const unsigned *)) X(void, BlitFramebuffer, (int, int, int, int, int, int, int, int, unsigned, unsigned)) \
    X(void, ReadPixels, (int, int, int, int, unsigned, unsigned, void *))
#define X(r, n, a) static r (APIENTRY_ *gl##n) a;
GL_LIST(X)
#undef X

/* ---- the window ----------------------------------------------------------------------
 * window_open: a context in the player's window, current, never vsync.
 * window_hidden: one with a window nobody sees, for gl3d_shot. */
#ifdef _WIN32

/* The 3D draws into a child of the player's window, over all of it, shown only
 * while there is a scene: Direct3D's flat pictures (present.c) keep the window
 * itself, and no window is drawn into by both. The child is disabled, so that
 * the mouse stays the parent's. */
static HWND over, child;                /* the player's window, ours in it; `over` NULL: child is by itself */
static HDC dc;
static HGLRC glc;

static const char *window_why(void)
{
    static char s[48];
    snprintf(s, sizeof s, "Windows error %lu", (unsigned long)GetLastError());
    return s;
}

static int window_ready(void) { return glc != NULL; }

/* wglGetProcAddress knows only what came after OpenGL 1.1; the DLL has the rest */
static void *window_proc(const char *name)
{
    void *p = (void *)wglGetProcAddress(name);
    if ((INT_PTR)p >= -1 && (INT_PTR)p <= 3) p = (void *)GetProcAddress(GetModuleHandleA("opengl32.dll"), name);
    return p;
}

static void window_drop(void)
{
    if (glc) { wglMakeCurrent(NULL, NULL); wglDeleteContext(glc); }
    if (dc) ReleaseDC(child, dc);
    if (child) DestroyWindow(child);
    glc = NULL; dc = NULL; child = over = NULL;
}

static int window_context(HWND parent)
{
    static const char name[] = "epicpinball-3d";
    WNDCLASSA wc = { 0 };
    wc.style = CS_OWNDC; wc.lpfnWndProc = DefWindowProcA; wc.hInstance = GetModuleHandleA(NULL); wc.lpszClassName = name;
    RegisterClassA(&wc);                               /* twice is once */
    over = parent;
    if (over) SetWindowLongA(over, GWL_STYLE, GetWindowLongA(over, GWL_STYLE) | WS_CLIPCHILDREN);
    child = CreateWindowExA(WS_EX_NOPARENTNOTIFY, name, "",
                            (over ? WS_CHILD | WS_DISABLED : WS_POPUP) | WS_CLIPSIBLINGS | WS_CLIPCHILDREN,
                            0, 0, 16, 16, over, NULL, wc.hInstance, NULL);
    if (!child || !(dc = GetDC(child))) return 0;
    PIXELFORMATDESCRIPTOR pf = { 0 };
    pf.nSize = sizeof pf; pf.nVersion = 1; pf.iPixelType = PFD_TYPE_RGBA; pf.cColorBits = 32;
    pf.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
    const int n = ChoosePixelFormat(dc, &pf);
    if (!n || !SetPixelFormat(dc, n, &pf)) return 0;
    /* a context of the old kind first: only through one is the 3.3 kind asked for */
    const HGLRC first = wglCreateContext(dc);
    if (!first || !wglMakeCurrent(dc, first)) { if (first) wglDeleteContext(first); return 0; }
    typedef HGLRC (WINAPI *make_fn)(HDC, HGLRC, const int *);
    const make_fn make = (make_fn)(void *)wglGetProcAddress("wglCreateContextAttribsARB");
    static const int core33[] = { 0x2091, 3, 0x2092, 3, 0x9126, 1, 0x2094, 2, 0 };   /* major, minor, core, forward */
    glc = make ? make(dc, NULL, core33) : NULL;
    wglMakeCurrent(NULL, NULL);
    wglDeleteContext(first);
    if (!glc || !wglMakeCurrent(dc, glc)) return 0;
    typedef BOOL (WINAPI *every_fn)(int);
    const every_fn every = (every_fn)(void *)wglGetProcAddress("wglSwapIntervalEXT");
    if (every) every(0);
    return 1;
}

static int window_open(void *window)
{
    if (window_context((HWND)window)) return 1;
    window_drop();
    return 0;
}

static int window_hidden(void) { return window_open(NULL); }
static int window_current(void) { return wglMakeCurrent(dc, glc); }

/* The player's window's size, ours made that and shown */
static void window_size(int *w, int *h)
{
    RECT r = { 0 }, c = { 0 };
    GetClientRect(over, &r);
    *w = r.right; *h = r.bottom;
    if (r.right <= 0 || r.bottom <= 0) return;
    GetClientRect(child, &c);
    if (c.right != r.right || c.bottom != r.bottom) SetWindowPos(child, HWND_TOP, 0, 0, r.right, r.bottom, SWP_NOACTIVATE);
    if (!(GetWindowLongA(child, GWL_STYLE) & WS_VISIBLE)) ShowWindow(child, SW_SHOWNA);
}

static void window_swap(void) { SwapBuffers(dc); }

void gl3d_hide(void)
{
    if (over && child && (GetWindowLongA(child, GWL_STYLE) & WS_VISIBLE)) ShowWindow(child, SW_HIDE);
}

#else /* SDL: its renderer and this take turns in the one window */

static SDL_Window *win;                 /* the player's, or one of ours nobody sees */
static SDL_GLContext ctx;
static int win_ours;

static const char *window_why(void) { return SDL_GetError(); }
static int window_ready(void) { return ctx != NULL; }
static void *window_proc(const char *name) { return SDL_GL_GetProcAddress(name); }

static void window_drop(void)
{
    if (ctx) SDL_GL_DeleteContext(ctx);                /* and all in it */
    if (win_ours && win) SDL_DestroyWindow(win);
    ctx = NULL; win = NULL;
}

static SDL_GLContext context(SDL_Window *w)
{
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_FLAGS, SDL_GL_CONTEXT_FORWARD_COMPATIBLE_FLAG);
    SDL_GL_SetAttribute(SDL_GL_SHARE_WITH_CURRENT_CONTEXT, 0);
    return SDL_GL_CreateContext(w);
}

static int window_open(void *window)
{
    win = window;
    ctx = context(win);
    if (!ctx) return 0;
    SDL_GL_SetSwapInterval(0);
    return 1;
}

static int window_hidden(void)                         /* SDL's driver that shows nothing */
{
    const char *was = getenv("SDL_VIDEODRIVER");
    if (!was) setenv("SDL_VIDEODRIVER", "offscreen", 1);
    if (SDL_InitSubSystem(SDL_INIT_VIDEO) == 0)
        win = SDL_CreateWindow("", 0, 0, 16, 16, SDL_WINDOW_OPENGL | SDL_WINDOW_HIDDEN);
    if (!was) unsetenv("SDL_VIDEODRIVER");
    win_ours = 1;
    if (win) ctx = context(win);
    return ctx != NULL;
}

static int window_current(void) { return SDL_GL_MakeCurrent(win, ctx) == 0; }
static void window_size(int *w, int *h) { SDL_GL_GetDrawableSize(win, w, h); }
static void window_swap(void) { SDL_GL_SwapWindow(win); }
void gl3d_hide(void) {}

#endif

static int load(void)
{
    #define X(r, n, a) if (!(*(void **)&gl##n = window_proc("gl" #n))) { fprintf(stderr, "[3d] OpenGL has no gl" #n "\n"); return 0; }
    GL_LIST(X)
    #undef X
    return 1;
}

/* ---- the shaders ------------------------------------------------------------------- */

#define SL(...) "#version 330 core\n" #__VA_ARGS__

static const char k_full_vs[] = SL(
    void main() { vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }
);

/* Pass 1. Entries are mixed as the screen's own numbers, as hd.c does */
static const char k_page_fs[] = SL(
    uniform usampler2D uHd0; uniform usampler2D uHd1; uniform usampler2D uSeen; uniform usampler2D uLamps;
    uniform sampler2D uPal; uniform int uScale; uniform int uFloor;
    layout(location = 0) out vec4 oCol; layout(location = 1) out vec4 oGlow;
    vec3 mixed(uvec4 q) { return mix(texelFetch(uPal, ivec2(q.r, 0), 0).rgb, texelFetch(uPal, ivec2(q.g, 0), 0).rgb, float(q.b) / 8.0); }
    vec3 lin(vec3 c) { return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)); }
    float lum(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
    void main() {
        ivec2 at = ivec2(gl_FragCoord.xy);
        ivec2 px = at / uScale;
        uvec2 v = texelFetch(uSeen, px, 0).rg;
        uvec4 q0 = texelFetch(uHd0, at, 0);
        vec3 c = mixed(q0);
        float e = 0.0;
        if (texelFetch(uLamps, px, 0).r > 0u) {
            uvec4 q1 = texelFetch(uHd1, at, 0);
            vec3 d = mixed(q1);
            if (v.g == 1u) { e = lum(d) - lum(c); c = d; }
            else if (v.g == 0u) e = lum(c) - lum(d);
            else if (uFloor == 1 && q1.a > 0u) {
                c = texelFetch(uPal, ivec2(v.r, 0), 0).rgb;
                e = texelFetch(uLamps, px, 0).r == 2u ? 0.0 : lum(c);
            }
        }
        c = lin(c);
        oCol = vec4(c, uFloor == 1 ? float(q0.a) / 255.0 : 1.0);
        oGlow = vec4(c * clamp(e * 2.0, 0.0, 1.0), 1.0);
    }
);

static const char k_shadow_vs[] = SL(
    layout(location = 0) in vec3 aPos;
    uniform mat4 uModel; uniform mat4 uSun;
    void main() { gl_Position = uSun * uModel * vec4(aPos, 1.0); }
);
static const char k_shadow_fs[] = SL(void main() {});

static const char k_scene_vs[] = SL(
    layout(location = 0) in vec3 aPos; layout(location = 1) in vec3 aNor; layout(location = 2) in vec2 aAt;
    uniform mat4 uModel; uniform mat4 uView;
    out vec3 vPos; out vec3 vNor; out vec2 vAt;
    void main() {
        vec4 p = uModel * vec4(aPos, 1.0);
        vPos = p.xyz; vNor = mat3(uModel) * aNor; vAt = aAt;
        gl_Position = uView * p;
    }
);

static const char k_scene_fs[] = SL(
    in vec3 vPos; in vec3 vNor; in vec2 vAt;
    uniform sampler2D uCol; uniform sampler2D uGlow; uniform sampler2D uTops; uniform sampler2D uAo; uniform sampler2DShadow uShade;
    uniform mat4 uSun; uniform vec3 uToSun; uniform vec3 uEye; uniform vec2 uPageSize;
    uniform int uKind;           /* 0 one of the layers, 1 one colour, 2 a ball, 3 the floor */
    uniform vec3 uTone; uniform float uRough; uniform float uMetal; uniform float uCoat;
    uniform vec4 uBall[16]; uniform int uBalls; uniform int uFlat; uniform float uShine; uniform float uLampLight; uniform float uLampOwn; uniform float uRoom;
    out vec4 oCol;

    const vec3 SUN = vec3(1.28, 1.20, 1.08);           /* times uRoom, as all the room's light */

    /* The room, as something shiny shows it: dark, a large lamp up on the left, a wide soft one on the right */
    float panel(vec3 r, vec3 to, float size, float soft) { return smoothstep(size - soft, size + soft, dot(r, to)); }
    vec3 room(vec3 r, float rough) {
        float soft = 0.02 + rough * 0.45;
        vec3 c = mix(vec3(0.03, 0.03, 0.035), vec3(0.20, 0.22, 0.26), smoothstep(-0.2, 1.0, r.z));
        c += vec3(2.6, 2.45, 2.2) * panel(r, uToSun, 0.955 - rough * 0.35, soft) * (1.0 - 0.75 * rough);
        c += vec3(0.60, 0.66, 0.78) * panel(r, normalize(vec3(0.70, 0.45, 0.60)), 0.88 - rough * 0.3, soft + 0.05) * (1.0 - 0.6 * rough);
        c += vec3(0.35, 0.36, 0.40) * panel(r, normalize(vec3(0.0, -0.85, 0.35)), 0.93 - rough * 0.3, soft + 0.04) * (1.0 - 0.6 * rough);
        return c * uRoom;
    }
    /* what the lit lamps throw on a place near them: the glow, blurred wide and wider */
    vec3 lamps(vec2 at) {
        float l = 4.0 + log2(uPageSize.x / 320.0 * float(textureSize(uGlow, 0).x) / uPageSize.x);
        vec3 c = vec3(0.0);
        for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
            float w = (x == 0 ? 0.5 : 0.25) * (y == 0 ? 0.5 : 0.25);
            c += w * (textureLod(uGlow, (at + vec2(x, y) * 11.0) / uPageSize, l).rgb + 0.6 * textureLod(uGlow, (at + vec2(x, y) * 22.0) / uPageSize, l + 1.0).rgb);
        }
        return c;
    }
    float lit(vec3 p, vec3 n) {
        vec4 s = uSun * vec4(p + n * 0.8, 1.0);
        vec3 q = s.xyz * 0.5 + 0.5;
        float t = 1.0 / float(textureSize(uShade, 0).x);
        float sum = 0.0;
        for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++)
            sum += texture(uShade, vec3(q.xy + vec2(x, y) * 1.5 * t, q.z - 0.0006));
        return sum / 25.0;
    }
    /* what the balls keep of the light from all round */
    float round_(vec3 p, vec3 n) {
        float o = 1.0;
        for (int i = 0; i < uBalls; i++) {
            vec3 d = uBall[i].xyz - p;
            float l = length(d);
            if (l > uBall[i].w * 1.02) o *= 1.0 - clamp(dot(n, d / l), 0.0, 1.0) * uBall[i].w * uBall[i].w / (l * l) * 0.9;
        }
        return o;
    }
    void main() {
        vec3 n = normalize(vNor);
        vec3 v = normalize(uEye - vPos);
        if (uKind != 2 && dot(n, v) < 0.0 && uKind != 3) n = n - 1.02 * dot(n, v) * v;
        n = normalize(n);
        vec3 r = reflect(-v, n);
        if (uKind == 2) {                                  /* chrome */
            vec3 c = room(r, 0.0);
            if (r.z < -0.01) {                             /* the table it looks down on */
                vec2 top = (vPos + r * ((vPos.z - 13.0) / -r.z)).xy / uPageSize;
                vec2 low = (vPos + r * (vPos.z / -r.z)).xy / uPageSize;
                float far = length(low * uPageSize - vPos.xy);
                float lod = clamp(log2(1.0 + far * 0.05), 0.0, 4.0) + 1.0;
                vec4 f = textureLod(uCol, low, lod);
                vec3 g = f.rgb * (0.25 + texture(uAo, low).r) * f.a * uRoom + textureLod(uGlow, low, lod).rgb * 1.5;
                if (vPos.z > 13.0 && texture(uAo, top).r < 0.02) g = textureLod(uTops, top, lod).rgb * uRoom;
                if (low != clamp(low, 0.0, 1.0)) g = vec3(0.01);
                g *= smoothstep(0.0, 9.0, far);
                c = mix(c, g, smoothstep(-0.01, -0.12, r.z));
            }
            float edge = pow(1.0 - max(dot(n, v), 0.0), 5.0);
            oCol = vec4(c * mix(vec3(0.80, 0.81, 0.83), vec3(1.0), edge), 0.0);
            return;
        }
        vec2 uv = vAt / uPageSize;
        vec3 a = uTone; vec3 own = vec3(0.0); float ao = 1.0;
        if (uKind != 1) {
            vec4 t = texture(uCol, uv);
            if (uKind == 3 && t.a < 0.5) discard;
            a = t.rgb;
            own = texture(uGlow, uv).rgb;
        }
        if (uFlat == 1) { oCol = vec4(a, 1.0); return; }   /* testing: the page alone */
        if (uKind == 1 && uShine > 0.0) { a *= 1.0 + uShine; own = a * uShine * 0.3; }   /* a hit bumper's body */
        if (uKind == 3) ao = texture(uAo, uv).r;
        else ao = mix(0.45, 1.0, clamp(vPos.z / 22.0 + max(n.z, 0.0) * 0.4, 0.0, 1.0));
        ao *= round_(vPos, n);
        float nl = max(dot(n, uToSun), 0.0);
        float s = nl > 0.0 ? lit(vPos, n) : 0.0;
        vec3 around = mix(vec3(0.16, 0.15, 0.15), vec3(0.40, 0.43, 0.48), n.z * 0.5 + 0.5) * ao * uRoom;
        around += vec3(0.16, 0.17, 0.20) * max(dot(n, normalize(vec3(0.70, 0.45, 0.60))), 0.0) * ao * uRoom;
        if (uKind != 3 || uLampLight > 0.0) around += lamps(vPos.xy + n.xy * 7.0) * uLampLight * exp(-max(vPos.z, 0.0) / 30.0);
        vec3 c = a * (1.0 - uMetal) * (SUN * uRoom * nl * s + around);
        /* the lamp's own spot in it, and the room */
        vec3 h = normalize(uToSun + v);
        float nh = max(dot(n, h), 0.0); float nv = max(dot(n, v), 1e-3); float hv = max(dot(h, v), 0.0);
        float al = max(uRough * uRough, 0.02);
        float d = al * al / (3.14159 * pow(nh * nh * (al * al - 1.0) + 1.0, 2.0));
        float k = al * 0.5;
        float g = 0.25 / ((nl * (1.0 - k) + k) * (nv * (1.0 - k) + k));
        vec3 f0 = mix(vec3(0.04), a, uMetal);
        vec3 fr = f0 + (1.0 - f0) * pow(1.0 - hv, 5.0);
        c += fr * min(d * g, 12.0) * nl * s * SUN * uRoom;
        vec3 fe = f0 + (max(vec3(1.0 - uRough), f0) - f0) * pow(1.0 - nv, 5.0);
        c += fe * room(r, uRough) * mix(uKind == 3 ? 0.25 : 0.6, 1.0, uMetal) * mix(0.35, 1.0, ao);
        if (uCoat > 0.0) {
            float fc = 0.04 + 0.96 * pow(1.0 - nv, 5.0);
            c += uCoat * min(fc, 0.35) * room(r, 0.08) * mix(0.35, 1.0, ao) * mix(0.5, 1.0, s);
        }
        own *= uLampOwn;
        c = min(c + own, vec3(6.0));
        const vec3 L = vec3(0.2126, 0.7152, 0.0722);
        oCol = vec4(c, clamp(dot(own, L) / max(dot(c, L), 1e-4), 0.0, 1.0));   /* how much of it is a lamp's: what blooms */
    }
);

/* Between: the lamps alone, at half the size, for the halo round them */
static const char k_halo_fs[] = SL(
    uniform sampler2D uScene;
    out vec4 oCol;
    void main() {
        ivec2 p = ivec2(gl_FragCoord.xy) * 2; ivec2 m = textureSize(uScene, 0) - 1;
        vec3 c = vec3(0.0);
        for (int i = 0; i < 4; i++) { vec4 t = texelFetch(uScene, min(p + ivec2(i & 1, i >> 1), m), 0); c += t.rgb * t.a; }
        oCol = vec4(c * 0.25, 1.0);
    }
);

/* Pass 4 */
static const char k_post_fs[] = SL(
    uniform sampler2D uScene; uniform sampler2D uHalo; uniform float uHaloBy; uniform float uHeld;
    uniform int uTurn; uniform sampler2D uHud; uniform vec4 uHudAt; uniform sampler2D uBoard; uniform vec4 uAt; uniform vec2 uBoardSize; uniform int uVivid;
    out vec4 oCol;
    float grain(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }
    void main() {
        vec3 c = texelFetch(uScene, ivec2(gl_FragCoord.xy), 0).rgb;
        if (uVivid < 2) {
            vec2 uv = gl_FragCoord.xy / vec2(textureSize(uScene, 0));
            float base = max(log2(float(min(textureSize(uScene, 0).x, textureSize(uScene, 0).y)) / 960.0), 0.0);      /* as wide on any screen */
            for (int l = 1; l <= 5; l++) {
                float at = base + float(l);
                vec2 t = exp2(at) / vec2(textureSize(uHalo, 0));
                vec3 h = vec3(0.0);
                for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++)
                    h += (x == 0 ? 0.5 : 0.25) * (y == 0 ? 0.5 : 0.25) * textureLod(uHalo, uv + vec2(x, y) * t, at).rgb;
                c += h * uHaloBy;
            }
        vec3 over = max(c - 0.75, 0.0);                    /* what is brighter than the screen bends towards it */
        c = min(c, vec3(0.75)) + 0.25 * over / (over + 0.25);
        }
        c = mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
        c *= uHeld;
        vec2 size = vec2(textureSize(uScene, 0));          /* where this is with the picture upright */
        vec2 p = uTurn == 1 ? vec2(size.y - gl_FragCoord.y, gl_FragCoord.x) : uTurn == 2 ? size - gl_FragCoord.xy
               : uTurn == 3 ? vec2(gl_FragCoord.y, size.x - gl_FragCoord.x) : gl_FragCoord.xy;
        vec2 q = (p - uAt.xy) / uAt.zw;
        if (uAt.z > 0.0 && q == clamp(q, 0.0, 1.0)) {      /* the scoreboard: whole pixels, their edges blended */
            vec2 t = vec2(q.x, 1.0 - q.y) * uBoardSize;
            vec2 k = uAt.zw / uBoardSize;
            vec2 i = floor(t); vec2 f = t - i;
            t = i + 0.5 + clamp((f - 0.5) * k, -0.5, 0.5);
            c = texture(uBoard, t / uBoardSize).rgb;
        }
        q = (p - uHudAt.xy) / uHudAt.zw;
        if (uHudAt.z > 0.0 && q == clamp(q, 0.0, 1.0)) { vec4 t = texture(uHud, vec2(q.x, 1.0 - q.y)); c = c * (1.0 - t.a) + t.rgb; }
        if (uVivid == 1) { float l = dot(c, vec3(0.299, 0.587, 0.114)); c = (l + (c - l) * 1.3 - 0.5) * 1.08 + 0.5; }
        oCol = vec4(c + (grain(gl_FragCoord.xy) - 0.5) / 255.0, 1.0);
    }
);

/* ---- state ------------------------------------------------------------------------- */

#define SHADE 2048
#define SAMPLES 4
#define LAMP_LIGHT 5.0f                /* what a lit lamp throws on what is near it, */
#define LAMP_OWN 2.2f                  /* how bright it is itself, */
#define HALO 0.12f                     /* and the halo round it */
#define BALL_RINGS 24
#define BALL_TURNS 48

enum { P_PAGE, P_SHADOW, P_SCENE, P_HALO, P_POST, PROGS };

static int ours, failed;               /* the window is one of ours (gl3d_shot); it did not work: not tried again */
static unsigned prog[PROGS], empty_vao;
static unsigned shade_tex, shade_fbo;
static unsigned ms_fbo, ms_col, ms_depth, hdr_fbo, hdr_tex, halo_fbo, halo_tex;
static int tw, th;                     /* the size those are for */
static unsigned board_tex, hud_tex, pal_tex, seen_tex;
static int bw, bh;
static uint32_t board_px[320 * 40];
/* the table there now */
static const Scene3d *have;
static unsigned have_n;
static unsigned vao, vbo, ebo, hd_tex[2][S3_LAYERS], lamps_tex, ao_tex, col_tex[S3_LAYERS], glow_tex[S3_LAYERS], layer_fbo[S3_LAYERS];
static uint32_t floor_at, ball_at, ball_n;
static uint8_t pal_now[768];
static unsigned seen_now;
static int fresh;

static unsigned shader(unsigned kind, const char *src)
{
    unsigned s = glCreateShader(kind);
    int ok = 0;
    glShaderSource(s, 1, &src, NULL);
    glCompileShader(s);
    glGetShaderiv(s, G_COMPILED, &ok);
    if (!ok) {
        char log[800] = "";
        glGetShaderInfoLog(s, sizeof log, NULL, log);
        fprintf(stderr, "[3d] a shader: %s\n", log);
        glDeleteShader(s);
        return 0;
    }
    return s;
}

static unsigned program(const char *vs, const char *fs)
{
    const unsigned v = shader(G_VERT, vs), f = shader(G_FRAG, fs);
    if (!v || !f) return 0;
    const unsigned p = glCreateProgram();
    int ok = 0;
    glAttachShader(p, v); glAttachShader(p, f);
    glLinkProgram(p);
    glDeleteShader(v); glDeleteShader(f);
    glGetProgramiv(p, G_LINKED, &ok);
    if (!ok) {
        char log[800] = "";
        glGetProgramInfoLog(p, sizeof log, NULL, log);
        fprintf(stderr, "[3d] the shaders: %s\n", log);
        return 0;
    }
    return p;
}

static int u(int p, const char *name) { return glGetUniformLocation(prog[p], name); }

static unsigned texture(int internal, int w, int h, unsigned format, unsigned type, const void *px, int min, int mag)
{
    unsigned t;
    glGenTextures(1, &t);
    glBindTexture(G_TEX2D, t);
    glTexImage2D(G_TEX2D, 0, internal, w, h, 0, format, type, px);
    glTexParameteri(G_TEX2D, G_MIN, min); glTexParameteri(G_TEX2D, G_MAG, mag);
    glTexParameteri(G_TEX2D, G_WRAP_S, G_CLAMP); glTexParameteri(G_TEX2D, G_WRAP_T, G_CLAMP);
    return t;
}

static void bind(int p, const char *name, int unit, unsigned tex)
{
    glActiveTexture(G_TEXTURE0 + unit);
    glBindTexture(G_TEX2D, tex);
    glUniform1i(u(p, name), unit);
}

/* What every table needs, in the context just made */
static int prepare(void)
{
    if (!load()) return 0;
    prog[P_PAGE] = program(k_full_vs, k_page_fs);
    prog[P_SHADOW] = program(k_shadow_vs, k_shadow_fs);
    prog[P_SCENE] = program(k_scene_vs, k_scene_fs);
    prog[P_HALO] = program(k_full_vs, k_halo_fs);
    prog[P_POST] = program(k_full_vs, k_post_fs);
    for (int i = 0; i < PROGS; i++) if (!prog[i]) return 0;
    glGenVertexArrays(1, &empty_vao);
    glPixelStorei(G_UNPACK, 1);
    shade_tex = texture(G_DEPTH24, SHADE, SHADE, G_DEPTH, G_UINT, NULL, G_LINEAR, G_LINEAR);
    glTexParameteri(G_TEX2D, G_COMPARE_MODE, G_COMPARE_REF);
    glGenFramebuffers(1, &shade_fbo);
    glBindFramebuffer(G_FBO, shade_fbo);
    glFramebufferTexture2D(G_FBO, G_DEPTH_AT, G_TEX2D, shade_tex, 0);
    glDrawBuffers(0, NULL);
    if (glCheckFramebufferStatus(G_FBO) != G_COMPLETE) { fprintf(stderr, "[3d] no depth texture to draw into\n"); return 0; }
    pal_tex = texture(G_RGBA8, 256, 1, G_RGBA, G_UBYTE, NULL, G_NEAREST, G_NEAREST);
    fprintf(stderr, "[3d] OpenGL on %s\n", (const char *)glGetString(G_RENDERER));
    return 1;
}

int gl3d_open(void *window)
{
    if (failed) return 0;
    if (window_ready()) return 1;
    if (!window_open(window)) fprintf(stderr, "[3d] no OpenGL 3.3 (%s): the game's own picture\n", window_why());
    else {
        if (prepare()) return 1;
        fprintf(stderr, "[3d] the game's own picture\n");
        window_drop();
    }
    failed = 1;
    return 0;
}

/* ---- numbers ------------------------------------------------------------------------- */

typedef struct { float m[16]; } Mat;       /* columns, as OpenGL has them */

static Mat mul(Mat a, Mat b)
{
    Mat o;
    for (int c = 0; c < 4; c++)
        for (int r = 0; r < 4; r++) {
            float s = 0;
            for (int k = 0; k < 4; k++) s += a.m[k * 4 + r] * b.m[c * 4 + k];
            o.m[c * 4 + r] = s;
        }
    return o;
}
static Mat identity(void) { Mat o = { { 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1 } }; return o; }
static float dot3(const float *a, const float *b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
static void unit(float *a) { const float l = sqrtf(dot3(a, a)); for (int k = 0; k < 3; k++) a[k] /= l; }

/* From the page's axes to an eye at `eye` that looks along `fwd`, `up` up the picture */
static Mat look(const float *eye, const float *fwd, const float *up)
{
    float f[3] = { fwd[0], fwd[1], fwd[2] }, v[3], r[3];
    unit(f);
    const float d = dot3(up, f);
    for (int k = 0; k < 3; k++) v[k] = up[k] - d * f[k];
    unit(v);
    /* right: up x forward, the axes being a left hand's */
    r[0] = v[1] * f[2] - v[2] * f[1]; r[1] = v[2] * f[0] - v[0] * f[2]; r[2] = v[0] * f[1] - v[1] * f[0];
    const Mat o = { { r[0], v[0], -f[0], 0, r[1], v[1], -f[1], 0, r[2], v[2], -f[2], 0, -dot3(r, eye), -dot3(v, eye), dot3(f, eye), 1 } };
    return o;
}

/* The corners of what must be seen: the page, up to the ramps */
static void corners(const Scene3d *s, float c[8][3])
{
    for (int i = 0; i < 8; i++) {
        c[i][0] = i & 1 ? (float)s->w : 0; c[i][1] = i & 2 ? (float)s->h : 0;
        c[i][2] = i & 4 ? (i & 2 ? 20.0f : 44.0f) : 0;
    }
}

/* A picture's matrix, moved and scaled (not stretched) so that all of that is within x0..x1, y0..y1 (-1 to 1) of a picture w x h */
static Mat fitted(Mat m, const Scene3d *s, float x0, float y0, float x1, float y1, int w, int h)
{
    float c[8][3], lo[2] = { 1e9f, 1e9f }, hi[2] = { -1e9f, -1e9f };
    corners(s, c);
    for (int i = 0; i < 8; i++) {
        float p[4];
        for (int r = 0; r < 4; r++) p[r] = m.m[r] * c[i][0] + m.m[4 + r] * c[i][1] + m.m[8 + r] * c[i][2] + m.m[12 + r];
        for (int k = 0; k < 2; k++) { const float q = p[k] / p[3]; if (q < lo[k]) lo[k] = q; if (q > hi[k]) hi[k] = q; }
    }
    const float asp = (float)w / h;
    float k = (x1 - x0) * asp / (hi[0] - lo[0]);        /* in units of half the height */
    if ((y1 - y0) / (hi[1] - lo[1]) < k) k = (y1 - y0) / (hi[1] - lo[1]);
    Mat f = identity();
    f.m[0] = k / asp; f.m[5] = k;
    f.m[12] = (x0 + x1) / 2 - f.m[0] * (lo[0] + hi[0]) / 2;
    f.m[13] = (y0 + y1) / 2 - f.m[5] * (lo[1] + hi[1]) / 2;
    return mul(f, m);
}

static Mat scaled(Mat m, float kx, float ky, float dx, float dy)
{
    Mat f = identity();
    f.m[0] = kx; f.m[5] = ky; f.m[12] = dx; f.m[13] = dy;
    return mul(f, m);
}

/* A cabinet's picture (Gl3dHow) of w x h, upright, in the display's width and up to y1 (-1 to 1): as large as all
 * of the table goes in, or stretched to it */
static Mat from_the_foot(const Scene3d *s, const Gl3dHow *how, float *eye, float y1, int w, int h)
{
    eye[0] = s->w / 2.0f; eye[1] = s->h * (1 + how->back); eye[2] = s->h * how->up;
    const float down[3] = { 0, 0, -1 }, up[3] = { 0, -1, 0 }, n = eye[2] / 2, z = eye[2] + 100;
    const Mat o = { { 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -(z + n) / (z - n), -1, 0, 0, -2 * z * n / (z - n), 0 } };
    const Mat m = mul(o, look(eye, down, up));

    /* how far it reaches: every corner of it, once */
    static const Scene3d *of;
    static unsigned of_n;
    static float at[2], lo[2], hi[2];
    if (of != s || of_n != s->nv || at[0] != how->up || at[1] != how->back) {
        lo[0] = lo[1] = 1e9f; hi[0] = hi[1] = -1e9f;
        for (uint32_t i = 0; i < s->nv + 4; i++) {
            const uint32_t k = i - s->nv;
            const float page[3] = { k & 1 ? (float)s->w : 0, k & 2 ? (float)s->h : 0, 0 }, *v = i < s->nv ? s->v + 8 * (size_t)i : page;
            if (v[2] < 0) continue;                    /* down a hole */
            for (int c = 0; c < 2; c++) {
                const float d = m.m[3] * v[0] + m.m[7] * v[1] + m.m[11] * v[2] + m.m[15];
                const float q = (m.m[c] * v[0] + m.m[4 + c] * v[1] + m.m[8 + c] * v[2] + m.m[12 + c]) / d;
                if (q < lo[c]) lo[c] = q;
                if (q > hi[c]) hi[c] = q;
            }
        }
        of = s; of_n = s->nv; at[0] = how->up; at[1] = how->back;
    }
    float kx = 2 / (hi[0] - lo[0]), ky = (y1 + 1) / (hi[1] - lo[1]);
    if (!how->stretch) {                               /* the same number of pixels each way */
        const float px = kx * w < ky * h ? kx * w : ky * h;
        kx = px / w; ky = px / h;
    }
    return scaled(m, kx, ky, -kx * (lo[0] + hi[0]) / 2, (y1 - 1) / 2 - ky * (lo[1] + hi[1]) / 2);
}

static const float k_sun[3] = { -0.62f, -0.26f, 0.74f };       /* towards it */

/* ---- a table -------------------------------------------------------------------------- */

static void forget_table(void)
{
    if (!have) return;
    glDeleteVertexArrays(1, &vao); glDeleteBuffers(1, &vbo); glDeleteBuffers(1, &ebo);
    for (int l = 0; l < S3_LAYERS; l++) glDeleteTextures(1, &hd_tex[0][l]), glDeleteTextures(1, &hd_tex[1][l]);
    glDeleteTextures(1, &lamps_tex); glDeleteTextures(1, &ao_tex); glDeleteTextures(1, &seen_tex);
    glDeleteTextures(S3_LAYERS, col_tex); glDeleteTextures(S3_LAYERS, glow_tex); glDeleteFramebuffers(S3_LAYERS, layer_fbo);
    have = NULL;
}

static int take_table(const Scene3d *s)
{
    forget_table();
    /* its meshes, and after them the floor (one square: its holes are its texture's) and a ball */
    const uint32_t bv = (BALL_RINGS + 1) * (BALL_TURNS + 1), bi = BALL_RINGS * BALL_TURNS * 6;
    float *v = malloc(((size_t)s->nv + 4 + bv) * 32);
    uint32_t *x = malloc(((size_t)s->ni + 6 + bi) * 4);
    if (!v || !x) { free(v); free(x); return 0; }
    memcpy(v, s->v, (size_t)s->nv * 32);
    memcpy(x, s->idx, (size_t)s->ni * 4);
    float *o = v + (size_t)s->nv * 8;
    for (int i = 0; i < 4; i++, o += 8) {
        const float X = i & 1 ? (float)s->w : 0, Y = i & 2 ? (float)s->h : 0;
        const float q[8] = { X, Y, 0, 0, 0, 1, X, Y };
        memcpy(o, q, 32);
    }
    uint32_t *t = x + s->ni;
    static const int sq[6] = { 0, 1, 2, 2, 1, 3 };
    floor_at = s->ni;
    for (int i = 0; i < 6; i++) *t++ = s->nv + sq[i];
    ball_at = s->ni + 6; ball_n = bi;
    for (int r = 0; r <= BALL_RINGS; r++)
        for (int k = 0; k <= BALL_TURNS; k++, o += 8) {
            const float a = 3.14159265f * r / BALL_RINGS, b = 6.2831853f * k / BALL_TURNS;
            const float q[8] = { sinf(a) * cosf(b), sinf(a) * sinf(b), cosf(a), sinf(a) * cosf(b), sinf(a) * sinf(b), cosf(a), 0, 0 };
            memcpy(o, q, 32);
        }
    for (int r = 0; r < BALL_RINGS; r++)
        for (int k = 0; k < BALL_TURNS; k++) {
            const uint32_t p = s->nv + 4 + r * (BALL_TURNS + 1) + k, q = p + BALL_TURNS + 1;
            *t++ = p; *t++ = q; *t++ = p + 1; *t++ = p + 1; *t++ = q; *t++ = q + 1;
        }
    glGenVertexArrays(1, &vao); glBindVertexArray(vao);
    glGenBuffers(1, &vbo); glBindBuffer(G_ARRAY, vbo);
    glBufferData(G_ARRAY, ((ptrdiff_t)s->nv + 4 + bv) * 32, v, G_STATIC);
    glGenBuffers(1, &ebo); glBindBuffer(G_ELEMENTS, ebo);
    glBufferData(G_ELEMENTS, ((ptrdiff_t)s->ni + 6 + bi) * 4, x, G_STATIC);
    free(v); free(x);
    for (int i = 0; i < 3; i++) {
        glEnableVertexAttribArray((unsigned)i);
        glVertexAttribPointer((unsigned)i, i == 2 ? 2 : 3, G_FLOAT, 0, 32, (const void *)(size_t)(12 * i));
    }
    glBindVertexArray(0);

    const int W = s->w * s->s, H = s->h * s->s, mag = s->s > 1 ? G_LINEAR : G_NEAREST;
    static const unsigned both[2] = { G_COLOR0, G_COLOR0 + 1 };
    glActiveTexture(G_TEXTURE0);
    for (int k = 0; k < 2; k++)
        for (int l = 0; l < S3_LAYERS; l++) hd_tex[k][l] = texture(G_RGBA8UI, W, H, G_RGBA_INT, G_UBYTE, s->tex[k][l], G_NEAREST, G_NEAREST);
    uint8_t *in = calloc((size_t)s->w * s->h, 1);      /* where lamps are: the second page's layers count only there */
    if (!in) return 0;
    for (int live = 0; in && live <= 1; live++)        /* 1: a lamp; then, over it, 2: read live and never alight */
        for (int i = 0; i < s->nlamps; i++) {          /* (both pictures alike: what the game draws with no lamp) */
            const size_t x = s->lamp[i][0], w = s->lamp[i][2];
            int alike = 1;
            for (int y = s->lamp[i][1]; alike && y < s->lamp[i][1] + s->lamp[i][3]; y++)
                alike = !memcmp(s->page[0] + (size_t)y * s->w + x, s->page[1] + (size_t)y * s->w + x, w);
            if (alike != live) continue;
            for (int y = 0; y < s->lamp[i][3]; y++) memset(in + (size_t)(s->lamp[i][1] + y) * s->w + x, live ? 2 : 1, w);
        }
    lamps_tex = texture(G_R8UI, s->w, s->h, G_RED_INT, G_UBYTE, in, G_NEAREST, G_NEAREST);
    free(in);
    seen_tex = texture(G_RG8UI, s->w, s->h, G_RG_INT, G_UBYTE, NULL, G_NEAREST, G_NEAREST);
    ao_tex = texture(G_R8, s->w, s->h, G_RED, G_UBYTE, s->ao, G_LINEAR, G_LINEAR);
    glGenFramebuffers(S3_LAYERS, layer_fbo);
    have = s;                                          /* from here forget_table has it all to undo */
    int ok = 1;
    for (int l = 0; l < S3_LAYERS; l++) {
        col_tex[l] = texture(G_SRGB8_A8, W, H, G_RGBA, G_UBYTE, NULL, G_LINEAR_MIP_LINEAR, mag);
        glTexParameteri(G_TEX2D, G_ANISO, 8);
        glow_tex[l] = texture(G_SRGB8_A8, W, H, G_RGBA, G_UBYTE, NULL, G_LINEAR_MIP_LINEAR, mag);
        glBindFramebuffer(G_FBO, layer_fbo[l]);
        glFramebufferTexture2D(G_FBO, G_COLOR0, G_TEX2D, col_tex[l], 0);
        glFramebufferTexture2D(G_FBO, G_COLOR0 + 1, G_TEX2D, glow_tex[l], 0);
        glDrawBuffers(2, both);
        ok &= glCheckFramebufferStatus(G_FBO) == G_COMPLETE;
    }
    while (glGetError()) {}                            /* anisotropy is an extension until 4.6: without it, without it */
    fresh = 1;
    if (!ok) fprintf(stderr, "[3d] the table's textures would not do\n");
    return ok;
}

/* Pass 1: the page's layers as they are now */
static void draw_page(const Scene3d *s, const Pose3d *p)
{
    const int pal = fresh || memcmp(pal_now, p->pal, 768), seen = fresh || seen_now != p->seen_n;
    if (!pal && !seen) return;
    glActiveTexture(G_TEXTURE0);
    if (pal) {
        uint8_t px[1024];
        for (int i = 0; i < 256; i++) { memcpy(px + 4 * i, p->pal + 3 * i, 3); px[4 * i + 3] = 255; }
        glBindTexture(G_TEX2D, pal_tex);
        glTexSubImage2D(G_TEX2D, 0, 0, 0, 256, 1, G_RGBA, G_UBYTE, px);
        memcpy(pal_now, p->pal, 768);
    }
    if (seen) {
        glBindTexture(G_TEX2D, seen_tex);
        glTexSubImage2D(G_TEX2D, 0, 0, 0, s->w, s->h, G_RG_INT, G_UBYTE, p->seen);
        seen_now = p->seen_n;
    }
    fresh = 0;
    glUseProgram(prog[P_PAGE]);
    glBindVertexArray(empty_vao);
    glDisable(G_DEPTH_TEST);
    glEnable(G_FB_SRGB);
    glViewport(0, 0, s->w * s->s, s->h * s->s);
    bind(P_PAGE, "uSeen", 2, seen_tex); bind(P_PAGE, "uLamps", 3, lamps_tex); bind(P_PAGE, "uPal", 4, pal_tex);
    glUniform1i(u(P_PAGE, "uScale"), s->s);
    for (int l = 0; l < S3_LAYERS; l++) {
        bind(P_PAGE, "uHd0", 0, hd_tex[0][l]); bind(P_PAGE, "uHd1", 1, hd_tex[1][l]);
        glUniform1i(u(P_PAGE, "uFloor"), l == S3_FLOOR);
        glBindFramebuffer(G_FBO, layer_fbo[l]);
        glDrawArrays(G_TRIANGLES, 0, 3);
    }
    glDisable(G_FB_SRGB);
    glActiveTexture(G_TEXTURE0);
    for (int l = 0; l < S3_LAYERS; l++) {
        glBindTexture(G_TEX2D, col_tex[l]); glGenerateMipmap(G_TEX2D);
        glBindTexture(G_TEX2D, glow_tex[l]); glGenerateMipmap(G_TEX2D);
    }
}

/* Where a mesh stands */
static Mat model(const Scene3d *s, const Pose3d *p, const S3Mesh *m)
{
    Mat o = identity();
    if (m->part == S3_PLUNGER) {                       /* its spring is pressed together: the tip comes, the other end stays */
        const float tip = s->plunger[0], end = s->plunger[1], k = (end - tip - p->pull) / (end - tip);
        o.m[5] = k; o.m[13] = end - k * end;
    } else if (m->part >= S3_FLIP) {
        const float *f = s->flip[m->part - S3_FLIP], a = p->flip[m->part - S3_FLIP], c = cosf(a), n = sinf(a);
        o.m[0] = c; o.m[1] = n; o.m[4] = -n; o.m[5] = c;
        o.m[12] = f[0] - c * f[0] + n * f[1]; o.m[13] = f[1] - n * f[0] - c * f[1];
    }
    return o;
}

static Mat ball_model(const float *at)
{
    Mat o = identity();
    o.m[0] = o.m[5] = o.m[10] = S3_BALL_R;
    memcpy(o.m + 12, at, 12);
    return o;
}

static void indices(uint32_t first, uint32_t n) { glDrawElements(G_TRIANGLES, (int)n, G_UINT, (const void *)((size_t)first * 4)); }

static void matrix(int p, const char *name, Mat m) { glUniformMatrix4fv(u(p, name), 1, 0, m.m); }

static Mat draw_shade(const Scene3d *s, const Pose3d *p)
{
    float eye[3] = { 0, 0, 0 }, to[3] = { -k_sun[0], -k_sun[1], -k_sun[2] }, up[3] = { 0, -1, 0 };
    Mat m = look(eye, to, up);
    float c[8][3], lo = 1e9f, hi = -1e9f;
    corners(s, c);
    for (int i = 0; i < 8; i++) { const float z = m.m[2] * c[i][0] + m.m[6] * c[i][1] + m.m[10] * c[i][2]; if (z < lo) lo = z; if (z > hi) hi = z; }
    Mat d = identity();                                 /* depth, -1 nearest the light; some room for the holes and the highest wire */
    lo -= 30; hi += 30;
    d.m[10] = -2 / (hi - lo); d.m[14] = (hi + lo) / (hi - lo);
    m = fitted(mul(d, m), s, -0.97f, -0.97f, 0.97f, 0.97f, 1, 1);
    glBindFramebuffer(G_FBO, shade_fbo);
    glViewport(0, 0, SHADE, SHADE);
    glEnable(G_DEPTH_TEST);
    glClear(G_DEPTH_BIT);
    glEnable(G_POLY_OFFSET); glPolygonOffset(1.5f, 3.0f);
    glUseProgram(prog[P_SHADOW]);
    glBindVertexArray(vao);
    matrix(P_SHADOW, "uSun", m);
    for (int i = 0; i < s->nmesh; i++) {
        const S3Mesh *q = &s->mesh[i];
        if (q->lamp != 255 && p->lamp[q->lamp] != q->when) continue;
        matrix(P_SHADOW, "uModel", model(s, p, q));
        indices(q->first, q->count);
    }
    for (int i = 0; i < p->nballs; i++) { matrix(P_SHADOW, "uModel", ball_model(p->ball[i])); indices(ball_at, ball_n); }
    glDisable(G_POLY_OFFSET);
    return m;
}

static int targets(int w, int h)
{
    if (tw == w && th == h) return 1;
    if (tw) { glDeleteFramebuffers(1, &ms_fbo); glDeleteFramebuffers(1, &hdr_fbo); glDeleteRenderbuffers(1, &ms_col); glDeleteRenderbuffers(1, &ms_depth); glDeleteTextures(1, &hdr_tex);
              glDeleteFramebuffers(1, &halo_fbo); glDeleteTextures(1, &halo_tex); }
    glGenRenderbuffers(1, &ms_col); glBindRenderbuffer(G_RBO, ms_col); glRenderbufferStorageMultisample(G_RBO, SAMPLES, G_RGBA16F, w, h);
    glGenRenderbuffers(1, &ms_depth); glBindRenderbuffer(G_RBO, ms_depth); glRenderbufferStorageMultisample(G_RBO, SAMPLES, G_DEPTH24, w, h);
    glGenFramebuffers(1, &ms_fbo); glBindFramebuffer(G_FBO, ms_fbo);
    glFramebufferRenderbuffer(G_FBO, G_COLOR0, G_RBO, ms_col); glFramebufferRenderbuffer(G_FBO, G_DEPTH_AT, G_RBO, ms_depth);
    int ok = glCheckFramebufferStatus(G_FBO) == G_COMPLETE;
    glActiveTexture(G_TEXTURE0);
    hdr_tex = texture(G_RGBA16F, w, h, G_RGBA, G_FLOAT, NULL, G_NEAREST, G_NEAREST);
    glGenFramebuffers(1, &hdr_fbo); glBindFramebuffer(G_FBO, hdr_fbo);
    glFramebufferTexture2D(G_FBO, G_COLOR0, G_TEX2D, hdr_tex, 0);
    ok &= glCheckFramebufferStatus(G_FBO) == G_COMPLETE;
    halo_tex = texture(G_RGBA16F, (w + 1) / 2, (h + 1) / 2, G_RGBA, G_FLOAT, NULL, G_LINEAR_MIP_LINEAR, G_LINEAR);
    glGenFramebuffers(1, &halo_fbo); glBindFramebuffer(G_FBO, halo_fbo);
    glFramebufferTexture2D(G_FBO, G_COLOR0, G_TEX2D, halo_tex, 0);
    ok &= glCheckFramebufferStatus(G_FBO) == G_COMPLETE;
    tw = w; th = h;
    if (!ok) fprintf(stderr, "[3d] no picture of %dx%d to draw into\n", w, h);
    return ok;
}

static float lin(int c) { const float v = c / 255.0f; return v <= 0.04045f ? v / 12.92f : powf((v + 0.055f) / 1.055f, 2.4f); }

/* All of it into `out`, w x h */
static int picture(const Scene3d *s, const Pose3d *p, const Gl3dFlat *board, const Gl3dHow *how, unsigned out, int w, int h)
{
    static int top = -1;                               /* EPIC_3D_TOP (testing): the page from straight above, unlit */
    if (top < 0) top = getenv("EPIC_3D_TOP") != NULL;
    if ((have != s || have_n != s->nv + s->ni) && !take_table(s)) return 0;
    have_n = s->nv + s->ni;
    if (!targets(w, h)) return 0;
    draw_page(s, p);
    const Mat sun = draw_shade(s, p);

    const int turn = how->cabinet && !top ? how->turn & 3 : 0, W = turn & 1 ? h : w, H = turn & 1 ? w : h;   /* W x H: upright */
    /* the scoreboard along the top, the table in the rest */
    float at[4] = { 0, 0, 0, 0 }, roof = 0.985f;
    if (board && board->px && !top) {
        float k = W * 0.62f / board->w;
        if (board->h * k > H * 0.09f) k = H * 0.09f / board->h;
        if (k > 1) k = floorf(k * 2) / 2;
        at[2] = board->w * k; at[3] = board->h * k;
        at[0] = floorf((W - at[2]) / 2); at[1] = H - at[3] - floorf(H * 0.012f);
        roof = 2 * (at[1] - H * 0.012f) / H - 1;
    }
    /* the desktop's camera: on a circle round a point of the floor below the middle, as high as asked for;
     * fitted() then sizes the picture, so only the angle is the player's */
    const float a = how->tilt * 3.14159265f / 180, ca = cosf(a), sa = sinf(a), far = 656;
    float eye[3] = { s->w / 2.0f, s->h - 181.0f + far * ca, far * sa }, fwd[3] = { 0, -ca, -sa }, up[3] = { 0, -sa, ca };
    Mat view;
    if (top) {
        const float e[3] = { s->w / 2.0f, s->h / 2.0f, 1000 }, f[3] = { 0, 0, -1 }, q[3] = { 0, -1, 0 };
        memcpy(eye, e, 12);
        Mat o = identity();
        o.m[0] = 2.0f / s->w; o.m[5] = 2.0f / s->h; o.m[10] = -2 / 1990.0f; o.m[14] = -2010 / 1990.0f;
        view = mul(o, look(e, f, q));
    } else if (how->cabinet) {
        view = from_the_foot(s, how, eye, at[2] > 0 ? roof : 1, W, H);
        static const float k_turn[4][4] = { { 1, 0, 0, 1 }, { 0, -1, 1, 0 }, { -1, 0, 0, -1 }, { 0, 1, -1, 0 } };
        Mat o = identity();
        o.m[0] = k_turn[turn][0]; o.m[1] = k_turn[turn][1]; o.m[4] = k_turn[turn][2]; o.m[5] = k_turn[turn][3];
        view = mul(o, view);
    } else {
        const float n = 150, z = 2000;
        Mat o = { { 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -(z + n) / (z - n), -1, 0, 0, -2 * z * n / (z - n), 0 } };
        view = fitted(mul(o, look(eye, fwd, up)), s, -0.97f, -0.97f, 0.97f, roof, w, h);
    }

    glBindFramebuffer(G_FBO, ms_fbo);
    glViewport(0, 0, w, h);
    glClearColor(0.004f, 0.004f, 0.005f, 0);
    glClear(G_COLOR_BIT | G_DEPTH_BIT);
    glUseProgram(prog[P_SCENE]);
    glBindVertexArray(vao);
    matrix(P_SCENE, "uView", view); matrix(P_SCENE, "uSun", sun);
    glUniform3f(u(P_SCENE, "uToSun"), k_sun[0], k_sun[1], k_sun[2]);
    glUniform3f(u(P_SCENE, "uEye"), eye[0], eye[1], eye[2]);
    glUniform2f(u(P_SCENE, "uPageSize"), (float)s->w, (float)s->h);
    glUniform1i(u(P_SCENE, "uFlat"), top);
    glUniform1f(u(P_SCENE, "uLampLight"), LAMP_LIGHT); glUniform1f(u(P_SCENE, "uLampOwn"), LAMP_OWN); glUniform1f(u(P_SCENE, "uRoom"), how->room);
    float balls[16 * 4];
    const int nb = p->nballs > 16 ? 16 : p->nballs;
    for (int i = 0; i < nb; i++) { memcpy(balls + 4 * i, p->ball[i], 12); balls[4 * i + 3] = S3_BALL_R; }
    if (nb) glUniform4fv(u(P_SCENE, "uBall"), nb, balls);
    glUniform1i(u(P_SCENE, "uBalls"), nb);
    bind(P_SCENE, "uShade", 2, shade_tex); bind(P_SCENE, "uAo", 3, ao_tex); bind(P_SCENE, "uTops", 4, col_tex[S3_TOPS]);
    const int kind = u(P_SCENE, "uKind"), rough = u(P_SCENE, "uRough"), metal = u(P_SCENE, "uMetal"), coat = u(P_SCENE, "uCoat"), tone = u(P_SCENE, "uTone");
    bind(P_SCENE, "uGlow", 1, glow_tex[S3_FLOOR]); bind(P_SCENE, "uCol", 0, col_tex[S3_FLOOR]);
    matrix(P_SCENE, "uModel", identity());
    glUniform1i(kind, 3); glUniform1f(rough, 0.42f); glUniform1f(metal, 0); glUniform1f(coat, 0.10f);
    indices(floor_at, 6);
    glUniform1f(coat, 0);
    if (!top) {
        glUniform1i(kind, 2);
        for (int i = 0; i < p->nballs; i++) { matrix(P_SCENE, "uModel", ball_model(p->ball[i])); indices(ball_at, ball_n); }
    }
    for (int i = 0; i < s->nmesh; i++) {
        const S3Mesh *q = &s->mesh[i];
        if (q->lamp != 255 && p->lamp[q->lamp] != q->when) continue;
        if (top && q->layer != S3_TOPS && q->layer != S3_RAMPS) continue;
        glUniform1i(kind, q->layer == S3_NONE);
        if (q->layer != S3_NONE) {
            glActiveTexture(G_TEXTURE0); glBindTexture(G_TEX2D, col_tex[q->layer]);
            glActiveTexture(G_TEXTURE0 + 1); glBindTexture(G_TEX2D, glow_tex[q->layer]);
        } else {
            const uint8_t *c = p->pal + 3 * q->entry;
            glActiveTexture(G_TEXTURE0 + 1); glBindTexture(G_TEX2D, glow_tex[S3_FLOOR]);
            glUniform3f(tone, lin(c[0]), lin(c[1]), lin(c[2]));
        }
        glUniform1f(rough, q->rough); glUniform1f(metal, q->metal); glUniform1f(coat, q->coat);
        glUniform1f(u(P_SCENE, "uShine"), q->shine / 100.0f);
        matrix(P_SCENE, "uModel", model(s, p, q));
        indices(q->first, q->count);
    }

    glBindFramebuffer(G_READ_FBO, ms_fbo); glBindFramebuffer(G_DRAW_FBO, hdr_fbo);
    glBlitFramebuffer(0, 0, w, h, 0, 0, w, h, G_COLOR_BIT, G_NEAREST);
    glDisable(G_DEPTH_TEST);
    glBindVertexArray(empty_vao);
    glBindFramebuffer(G_FBO, halo_fbo);
    glViewport(0, 0, (w + 1) / 2, (h + 1) / 2);
    glUseProgram(prog[P_HALO]);
    bind(P_HALO, "uScene", 0, hdr_tex);
    glDrawArrays(G_TRIANGLES, 0, 3);
    glActiveTexture(G_TEXTURE0); glBindTexture(G_TEX2D, halo_tex); glGenerateMipmap(G_TEX2D);
    glBindFramebuffer(G_FBO, out);
    glViewport(0, 0, w, h);
    glUseProgram(prog[P_POST]);
    bind(P_POST, "uHalo", 2, halo_tex);
    glUniform1f(u(P_POST, "uHaloBy"), HALO);
    bind(P_POST, "uScene", 0, hdr_tex);
    glUniform4f(u(P_POST, "uAt"), at[0], at[1], at[2], at[3]);
    if (at[2] > 0) {
        glActiveTexture(G_TEXTURE0 + 1);
        const size_t n = (size_t)board->w * board->h * 4;
        if (!board_tex || bw != board->w || bh != board->h) {
            if (board_tex) glDeleteTextures(1, &board_tex);
            board_tex = texture(G_RGBA8, board->w, board->h, G_BGRA, G_UBYTE, board->px, G_LINEAR, G_LINEAR);
            bw = board->w; bh = board->h;
        } else if (n > sizeof board_px || memcmp(board_px, board->px, n)) {
            glBindTexture(G_TEX2D, board_tex);
            glTexSubImage2D(G_TEX2D, 0, 0, 0, bw, bh, G_BGRA, G_UBYTE, board->px);
        }
        if (n <= sizeof board_px) memcpy(board_px, board->px, n);
        bind(P_POST, "uBoard", 1, board_tex);
        glUniform2f(u(P_POST, "uBoardSize"), (float)bw, (float)bh);
    } else glUniform1i(u(P_POST, "uBoard"), 1);
    float hud[4] = { 0, 0, 0, 0 };
    glActiveTexture(G_TEXTURE0 + 3);
    if (how->hud && !top) {
        if (!hud_tex) hud_tex = texture(G_RGBA8, GL3D_HUD, GL3D_HUD, G_BGRA, G_UBYTE, how->hud, G_LINEAR, G_LINEAR);
        else {
            glBindTexture(G_TEX2D, hud_tex);
            glTexSubImage2D(G_TEX2D, 0, 0, 0, GL3D_HUD, GL3D_HUD, G_BGRA, G_UBYTE, how->hud);
        }
        hud[2] = hud[3] = floorf(0.1f * (W < H ? W : H));   /* as large as on the flat table, which is as wide as that */
        hud[0] = W - hud[2]; hud[1] = H - hud[3];
    }
    bind(P_POST, "uHud", 3, hud_tex);
    glUniform4f(u(P_POST, "uHudAt"), hud[0], hud[1], hud[2], hud[3]);
    glUniform1i(u(P_POST, "uTurn"), turn);
    glUniform1f(u(P_POST, "uHeld"), how->held ? 0.4f : 1.0f);
    glUniform1i(u(P_POST, "uVivid"), top ? 2 : how->vivid);
    glDrawArrays(G_TRIANGLES, 0, 3);
    return 1;
}

int gl3d_draw(const Scene3d *s, const Pose3d *p, const Gl3dFlat *board, const Gl3dHow *how)
{
    if (!window_ready() || failed || ours) return 0;
    int w, h;
    if (!window_current()) { failed = 1; fprintf(stderr, "[3d] %s: the game's own picture\n", window_why()); return 0; }
    window_size(&w, &h);
    if (w <= 0 || h <= 0) return 1;
    if (!picture(s, p, board, how, 0, w, h)) { failed = 1; fprintf(stderr, "[3d] the game's own picture\n"); return 0; }
    window_swap();
    return 1;
}

int gl3d_shot(const Scene3d *s, const Pose3d *p, const Gl3dFlat *board, const Gl3dHow *how, int w, int h, uint32_t *out)
{
    static unsigned fbo, tex;
    static int fw, fh;
    if (failed) return 0;
    if (!window_ready()) {
        ours = 1;
        if (!window_hidden() || !prepare()) {
            fprintf(stderr, "[3d] no OpenGL 3.3 without a display (%s): the game's own picture\n", window_why());
            failed = 1;
            return 0;
        }
    }
    if (!window_current()) return 0;
    if (!fbo || fw != w || fh != h) {
        if (fbo) { glDeleteFramebuffers(1, &fbo); glDeleteTextures(1, &tex); }
        glActiveTexture(G_TEXTURE0);
        tex = texture(G_RGBA8, w, h, G_RGBA, G_UBYTE, NULL, G_NEAREST, G_NEAREST);
        glGenFramebuffers(1, &fbo); glBindFramebuffer(G_FBO, fbo);
        glFramebufferTexture2D(G_FBO, G_COLOR0, G_TEX2D, tex, 0);
        fw = w; fh = h;
    }
    if (!picture(s, p, board, how, fbo, w, h)) return 0;
    uint32_t *up = malloc((size_t)w * h * 4);
    if (!up) return 0;
    glBindFramebuffer(G_FBO, fbo);
    glReadPixels(0, 0, w, h, G_BGRA, G_UBYTE, up);
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) out[(size_t)y * w + x] = up[(size_t)(h - 1 - y) * w + x] | 0xFF000000u;
    free(up);
    const unsigned e = glGetError();
    if (e) fprintf(stderr, "[3d] OpenGL error %04X\n", e);
    return 1;
}

void gl3d_close(void)
{
    window_drop();
    have = NULL;
    failed = 1;
}
