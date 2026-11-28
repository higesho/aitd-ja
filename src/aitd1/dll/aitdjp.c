/*
 * Alone in the Dark 日本語化（GOG 版 DOSBox 0.74-2.1 用）
 * DOSBOX\winmm.dll として置く（足すだけ、消せば英語に戻る）。winmm の関数は全部 System の winmm.dll へ回す。
 *
 * - DOSBox の fopen/fread/fseek/ftell/fclose を横取りする
 *   - INDARK\ENGLISH.PAK を読むときは、日本語の文に差し替えたもの（縮めていない PAK）を差し出す
 *   - INDARK\INDARK.EXE を読むときに、字を描く関数（1770:0011）と幅を測る関数（1770:018C）に
 *     DOSBox のコールバック（FE 38 nn nn）を差し込む
 * - 日本語は独自の 2 バイト: 前 0x80-0xAF、後 0xB0-0xFE（字の番号 = (前-0x80)*79 + (後-0xB0)）
 *   幅を測るときは前・後とも 6（字の間は 0 なので 1 字 12）。描くときは DLL が 12x12 の字を描いて 12 進める
 */
#define WIN32_LEAN_AND_MEAN
#define _CRT_SECURE_NO_WARNINGS
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <stdarg.h>

typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef int32_t s32; typedef int16_t s16;

/* ===================== DOSBox 0.74-2.1（GOG, md5 2318a446）の番地 ===================== */
#define DB_LOOPCALL       0x004017eau  /* Normal_Loop: call [eax*4+CallBack_Handlers] */
#define DB_CB_HANDLERS    0x0075b460u  /* CallBack_Handlers[128] */
#define DB_CB_ILLEGAL     0x00415e30u  /* illegal_handler */
#define DB_REGS           0x0075b1e0u  /* cpu_regs: eax ecx edx ebx esp ebp esi edi, eip, flags */
#define DB_SEGPHYS        0x0075b110u  /* Segs.phys[es cs ss ds fs gs] */
#define DB_MEMBASE        0x01d4a380u  /* HostPt MemBase */
#define DB_MEMPAGES       0x01d4a3c8u  /* memory.pages */
#define DB_PAGING_CR3     0x0075b6ccu
#define DB_TLB_READ       0x0075b6d0u
#define DB_TLB_WRITE      0x00b5b6d0u
#define DB_PAGING_ON      0x01b7bb14u
#define IAT_FOPEN  0x0243198cu
#define IAT_FREAD  0x0243199cu
#define IAT_FSEEK  0x024319a8u
#define IAT_FTELL  0x024319acu
#define IAT_FCLOSE 0x02431974u

/* ===================== INDARK.EXE（実モード、像はファイルの 0x1C00 から） ===================== */
#define EXE_HDR      0x1c00u
#define FONT_SEG     0x1770u        /* 字の関数の区画（像の中の段落） */
/* 字を描く関数の 1 字ごとの所: push si; push ds; [xor bh,bh; mov bl,al] → FE 38 nn nn */
#define PF_SITE      0x003cu
#define PF_LOOP      0x002fu        /* lodsb に戻る所 */
/* 幅を測る関数: [xor ah,ah; add ax,ax] add si,ax → FE 38 nn nn */
#define W_SITE       0x01a8u
#define W_ADD        0x01c6u        /* add ax,cs:[0xc3] … 幅を足す所 */
/* 字の関数が自分の中に持っている値（cs:） */
#define CS_X         0x0010u        /* 描く x */
#define CS_Y         0x007du        /* 描く y（mov bp,imm の imm） */
#define CS_COLOR     0x00a5u        /* 色（mov byte es:[di],imm の imm） */

#define JADV 12                     /* 日本語 1 字の送り */

/* ===================== ログ ===================== */
static FILE *logfp;
static void LOG(const char *fmt, ...)
{
#ifdef AIJP_TEST
    va_list ap;
    if (!logfp) return;
    va_start(ap, fmt); vfprintf(logfp, fmt, ap); va_end(ap);
    fputc('\n', logfp); fflush(logfp);
#else
    (void)fmt;
#endif
}

/* ===================== データ（リソースに埋め込み） ===================== */
static const u8 *blob; static u32 blobsize;
static const u8 *find_sec(const char *tag, u32 *size)
{
    u32 p = 8;
    if (!blob) return 0;
    while (p + 8 <= blobsize) {
        u32 sz = *(const u32 *)(blob + p + 4);
        if (memcmp(blob + p, tag, 4) == 0) { if (size) *size = sz; return blob + p + 8; }
        p += 8 + ((sz + 3) & ~3u);
    }
    return 0;
}
/* 字形: GL12 は字の番号ごとに 12 行（左詰め 16 ビット） */
static const u16 *gl12; static u32 ngl12;
static int is_jl(u8 c) { return c >= 0x80 && c <= 0xAF; }
static int is_jt(u8 c) { return c >= 0xB0 && c <= 0xFE; }
static u32 jidx(u8 a, u8 b) { return (u32)(a - 0x80) * 79 + (b - 0xB0); }

/* 差し出すファイル: [名前 32][大きさ u32][中身] の並び（名前は "INDARK\ENGLISH.PAK" の形、大文字） */
typedef struct { const char *name; const u8 *data; u32 size; } RFile;
static RFile rfiles[16]; static int nrfiles;
static void load_files(void)
{
    u32 n, p = 0;
    const u8 *s = find_sec("FILE", &n);
    if (!s) return;
    while (p + 36 <= n && nrfiles < 16) {
        u32 sz = *(const u32 *)(s + p + 32);
        rfiles[nrfiles].name = (const char *)(s + p);
        rfiles[nrfiles].size = sz;
        rfiles[nrfiles].data = s + p + 36;
        nrfiles++;
        p += 36 + ((sz + 3) & ~3u);
    }
}
static char self_path[MAX_PATH];

/* ===================== ゲームのメモリ ===================== */
static u8 *MB(void) { return *(u8 **)DB_MEMBASE; }
static u32 MSIZE(void) { return (*(u32 *)DB_MEMPAGES) * 4096u; }
static u32 phys32(u32 a) { return (MB() && a + 4 <= MSIZE()) ? *(u32 *)(MB() + a) : 0; }
static u8 *Lw(u32 lin, int write)
{
    u8 *r;
    if (!MB()) return 0;
    r = (write ? (u8 **)DB_TLB_WRITE : (u8 **)DB_TLB_READ)[lin >> 12];
    if (r) r += (lin & ~0xfffu);
    else if (!*(u8 *)DB_PAGING_ON) r = (lin < MSIZE()) ? MB() + (lin & ~0xfffu) : 0;
    else {
        u32 cr3 = *(u32 *)DB_PAGING_CR3;
        u32 pde = phys32(cr3 + ((lin >> 22) << 2)), pte;
        if (!(pde & 1)) return 0;
        pte = phys32((pde & ~0xfffu) + (((lin >> 12) & 0x3ff) << 2));
        if (!(pte & 1)) return 0;
        if ((pte & ~0xfffu) >= MSIZE()) return 0;
        r = MB() + (pte & ~0xfffu);
    }
    return r + (lin & 0xfff);
}
static u32 *R(void) { return (u32 *)DB_REGS; }
enum { EAX, ECX, EDX, EBX, ESP, EBP, ESI, EDI, EIP };
static u32 seg(int i) { return ((u32 *)DB_SEGPHYS)[i]; }
enum { S_ES, S_CS, S_SS, S_DS };
static u8 lrd8(u32 a) { u8 *p = Lw(a, 0); return p ? *p : 0; }
static u16 lrd16(u32 a) { return (u16)(lrd8(a) | lrd8(a + 1) << 8); }
static void lwr8(u32 a, u8 v) { u8 *p = Lw(a, 1); if (p) *p = v; }
static void lwr16(u32 a, u16 v) { lwr8(a, (u8)v); lwr8(a + 1, (u8)(v >> 8)); }
static void set16(int r, u32 v) { R()[r] = (R()[r] & 0xffff0000u) | (v & 0xffff); }

/* ===================== 字を描く ===================== */
static int cb_pf, cb_w;

static void draw_j(u32 x, u32 y, u8 color, u32 idx)
{
    u32 es = seg(S_ES), ss = seg(S_SS);
    const u16 *g;
    int r, c;
    if (!gl12 || idx >= ngl12) return;
    g = gl12 + idx * 12;
    for (r = 0; r < 12; r++) {
        u32 yy = y + 1 + r, row;
        if (yy >= 200) break;
        if (!g[r]) continue;
        row = lrd16(ss + yy * 2);           /* 行の先頭（ss:[y*2] の表） */
        for (c = 0; c < 12; c++) {
            u32 xx = x + c;
            if (xx >= 320) break;
            if (g[r] & (0x8000 >> c)) lwr8(es + ((row + xx) & 0xffff), color);
        }
    }
}

/* 字を描く関数の 1 字ごと（push si; push ds の後）。al = 字、ds:si = 次の字 */
static u32 pf_cb(void)
{
    u32 *reg = R();
    u8 a = (u8)reg[EAX];
    u32 cs = seg(S_CS);
    if (is_jl(a)) {
        u32 si = reg[ESI] & 0xffff;
        u8 b = lrd8(seg(S_DS) + si);
        if (is_jt(b)) {
            u32 x = lrd16(cs + CS_X), y = lrd16(cs + CS_Y);
            draw_j(x, y, lrd8(cs + CS_COLOR), jidx(a, b));
            lwr16(cs + CS_X, (u16)(x + JADV));
            set16(ESP, (reg[ESP] & 0xffff) + 4);   /* 積んだ si・ds を捨てる（ds はまだ変わっていない） */
            set16(ESI, si + 1);
            set16(EIP, PF_LOOP);
            return 0;
        }
    }
    /* 元の xor bh,bh; mov bl,al */
    set16(EBX, a);
    return 0;
}

/* 幅を測る関数の 1 字ごと。al = 字。日本語（0x80 以上）は 6 */
static u32 w_cb(void)
{
    u32 *reg = R();
    u8 a = (u8)reg[EAX];
    if (a >= 0x80) {
        set16(EAX, 6);
        set16(EIP, W_ADD);
        return 0;
    }
    /* 元の xor ah,ah; add ax,ax */
    set16(EAX, (u32)a * 2);
    return 0;
}

/* ===================== INDARK.EXE の書き換え ===================== */
typedef u32 (*CBHandler)(void);
static int alloc_cb(CBHandler h)
{
    u32 *tab = (u32 *)DB_CB_HANDLERS;
    int i;
    for (i = 127; i > 0; i--) if (tab[i] == (u32)h) return i;
    for (i = 127; i > 0; i--) if (tab[i] == DB_CB_ILLEGAL) { tab[i] = (u32)h; return i; }
    return -1;
}
static int in_read(u32 off, u32 pos, u32 n) { return off >= pos && off < pos + n; }
static int overlay(u8 *buf, u32 pos, u32 n, u32 off, const u8 *src, u32 len, const u8 *orig)
{
    u32 i;
    if (orig) for (i = 0; i < len; i++) if (in_read(off + i, pos, n) && buf[off + i - pos] != orig[i]) return -1;
    for (i = 0; i < len; i++) if (in_read(off + i, pos, n)) buf[off + i - pos] = src[i];
    return 0;
}
static void patch_exe(u8 *buf, u32 pos, u32 n)
{
    static const u8 o_pf[4] = {0x32, 0xff, 0x8a, 0xd8}, o_w[4] = {0x32, 0xe4, 0x03, 0xc0};
    u32 f_pf = EXE_HDR + FONT_SEG * 16 + PF_SITE, f_w = EXE_HDR + FONT_SEG * 16 + W_SITE;
    u8 st[4];
    if (!gl12) return;
    if (cb_pf <= 0) cb_pf = alloc_cb(pf_cb);
    if (cb_w <= 0) cb_w = alloc_cb(w_cb);
    if (cb_pf <= 0 || cb_w <= 0) { LOG("コールバックが取れない"); return; }
    st[0] = 0xFE; st[1] = 0x38; st[2] = (u8)cb_pf; st[3] = 0;
    if (overlay(buf, pos, n, f_pf, st, 4, o_pf) < 0) LOG("INDARK.EXE の中身が違う %05x", f_pf);
    else if (in_read(f_pf, pos, n)) LOG("INDARK.EXE 書き換え 描く %05x cb=%d", f_pf, cb_pf);
    st[2] = (u8)cb_w;
    if (overlay(buf, pos, n, f_w, st, 4, o_w) < 0) LOG("INDARK.EXE の中身が違う %05x", f_w);
    else if (in_read(f_w, pos, n)) LOG("INDARK.EXE 書き換え 幅 %05x cb=%d", f_w, cb_w);
}

/* ===================== ファイルの横取り ===================== */
typedef void *(__cdecl *fopen_t)(const char *, const char *);
typedef size_t (__cdecl *fread_t)(void *, size_t, size_t, void *);
typedef int (__cdecl *fseek_t)(void *, long, int);
typedef long (__cdecl *ftell_t)(void *);
typedef int (__cdecl *fclose_t)(void *);
static fopen_t r_fopen; static fread_t r_fread; static fseek_t r_fseek; static ftell_t r_ftell; static fclose_t r_fclose;

typedef struct { void *fp; int exe; const RFile *rf; u32 pos; } VF;
#define NVF 64
static VF vfs[NVF];
static CRITICAL_SECTION vf_cs;
static VF *vf_find(void *fp)
{
    int i;
    for (i = 0; i < NVF; i++) if (vfs[i].fp == fp) return &vfs[i];
    return 0;
}
/* path の末尾が name（"\" 区切り、大文字小文字を問わない）か */
static int tail_match(const char *path, const char *name)
{
    size_t lp = strlen(path), ln = strlen(name), i;
    if (lp < ln) return 0;
    if (lp > ln && path[lp - ln - 1] != '\\' && path[lp - ln - 1] != '/') return 0;
    path += lp - ln;
    for (i = 0; i < ln; i++) {
        char a = path[i], b = name[i];
        if (a == '/') a = '\\';
        if (a >= 'a' && a <= 'z') a -= 32;
        if (a != b) return 0;
    }
    return 1;
}

static void *__cdecl my_fopen(const char *path, const char *mode)
{
    void *fp;
    int i, exe, rd;
    const RFile *rf = 0;
    if (!path) return r_fopen(path, mode);
    rd = mode && !strchr(mode, 'w') && !strchr(mode, 'a') && !strchr(mode, '+');
    exe = tail_match(path, "INDARK\\INDARK.EXE");
    if (rd) for (i = 0; i < nrfiles; i++) if (tail_match(path, rfiles[i].name)) { rf = &rfiles[i]; break; }
    fp = r_fopen(path, mode);
    if (!fp && rf) fp = r_fopen(self_path, "rb");
    if (fp && (exe || rf)) {
        VF *v;
        EnterCriticalSection(&vf_cs);
        v = vf_find(0);
        if (v) { memset(v, 0, sizeof *v); v->fp = fp; v->exe = exe; v->rf = rf; }
        LeaveCriticalSection(&vf_cs);
        LOG("fopen %s (%s)%s", path, mode, rf ? " → 差し替え" : " → 書き換え");
    }
    return fp;
}
static size_t __cdecl my_fread(void *buf, size_t sz, size_t cnt, void *fp)
{
    VF *v = fp ? vf_find(fp) : 0;
    u32 n, pos;
    if (!v) return r_fread(buf, sz, cnt, fp);
    if (v->exe) {
        long p0 = r_ftell(fp);
        size_t r = r_fread(buf, sz, cnt, fp);
        if (r) patch_exe((u8 *)buf, (u32)p0, (u32)(r * sz));
        return r;
    }
    n = (u32)(sz * cnt);
    pos = v->pos;
    if (pos >= v->rf->size || !sz) return 0;
    if (n > v->rf->size - pos) n = v->rf->size - pos;
    n -= n % sz;
    memcpy(buf, v->rf->data + pos, n);
    v->pos = pos + n;
    return n / sz;
}
static int __cdecl my_fseek(void *fp, long off, int whence)
{
    VF *v = fp ? vf_find(fp) : 0;
    long np;
    if (!v || !v->rf) return r_fseek(fp, off, whence);
    np = whence == SEEK_SET ? off : whence == SEEK_CUR ? (long)v->pos + off : (long)v->rf->size + off;
    if (np < 0) return -1;
    v->pos = (u32)np;
    return 0;
}
static long __cdecl my_ftell(void *fp)
{
    VF *v = fp ? vf_find(fp) : 0;
    if (!v || !v->rf) return r_ftell(fp);
    return (long)v->pos;
}
static int __cdecl my_fclose(void *fp)
{
    VF *v = fp ? vf_find(fp) : 0;
    if (v) {
        EnterCriticalSection(&vf_cs);
        memset(v, 0, sizeof *v);
        LeaveCriticalSection(&vf_cs);
    }
    return r_fclose(fp);
}

/* ===================== 取り付け ===================== */
static void put32(u32 addr, u32 val)
{
    DWORD old;
    VirtualProtect((void *)addr, 4, PAGE_EXECUTE_READWRITE, &old);
    *(u32 *)addr = val;
    VirtualProtect((void *)addr, 4, old, &old);
}
static int check_dosbox(void)
{
    static const u8 loopcall[7] = {0xff, 0x14, 0x85, 0x60, 0xb4, 0x75, 0x00};
    HMODULE crt = GetModuleHandleA("msvcrt.dll");
    if ((uintptr_t)GetModuleHandleA(NULL) != 0x400000 || !crt) return 0;
    if (IsBadReadPtr((void *)DB_LOOPCALL, 7) || memcmp((void *)DB_LOOPCALL, loopcall, 7)) return 0;
    if (*(void **)IAT_FOPEN != (void *)GetProcAddress(crt, "fopen")) return 0;
    if (*(void **)IAT_FREAD != (void *)GetProcAddress(crt, "fread")) return 0;
    if (*(void **)IAT_FSEEK != (void *)GetProcAddress(crt, "fseek")) return 0;
    if (*(void **)IAT_FTELL != (void *)GetProcAddress(crt, "ftell")) return 0;
    if (*(void **)IAT_FCLOSE != (void *)GetProcAddress(crt, "fclose")) return 0;
    return 1;
}
static void load_blob(HMODULE self)
{
    HRSRC r = FindResourceA(self, "AIJP", (LPCSTR)RT_RCDATA);
    HGLOBAL g;
    u32 sz, n;
    if (!r) return;
    g = LoadResource(self, r);
    sz = SizeofResource(self, r);
    if (!g || sz < 8) return;
    blob = (const u8 *)LockResource(g); blobsize = sz;
    if (memcmp(blob, "AIJP", 4)) { blob = 0; return; }
    gl12 = (const u16 *)find_sec("GL12", &n); ngl12 = gl12 ? n / 24 : 0;
    load_files();
}
static void install(HMODULE self)
{
    char path[MAX_PATH], *q;
    GetModuleFileNameA(self, path, MAX_PATH);
    strcpy(self_path, path);
    q = strrchr(path, '\\');
#ifdef AIJP_TEST
    if (q) {
        strcpy(q + 1, "aijp_debug.txt");
        if (GetFileAttributesA(path) != INVALID_FILE_ATTRIBUTES) { strcpy(q + 1, "aijp.log"); logfp = fopen(path, "w"); }
    }
#endif
    if (!check_dosbox()) { LOG("DOSBox の版が違うので何もしない"); return; }
#ifdef AIJP_TEST
    if (q) {
        strcpy(q + 1, "aijp_off.txt");
        if (GetFileAttributesA(path) != INVALID_FILE_ATTRIBUTES) { LOG("aijp_off.txt があるので差し替えない"); return; }
    }
#endif
    (void)q;
    InitializeCriticalSection(&vf_cs);
    load_blob(self);
    LOG("データ %u バイト、字 %u、差し出すファイル %d", blobsize, ngl12, nrfiles);
    if (!blob) return;
    r_fopen = *(fopen_t *)IAT_FOPEN; r_fread = *(fread_t *)IAT_FREAD; r_fseek = *(fseek_t *)IAT_FSEEK;
    r_ftell = *(ftell_t *)IAT_FTELL; r_fclose = *(fclose_t *)IAT_FCLOSE;
    put32(IAT_FOPEN, (u32)my_fopen); put32(IAT_FREAD, (u32)my_fread); put32(IAT_FSEEK, (u32)my_fseek);
    put32(IAT_FTELL, (u32)my_ftell); put32(IAT_FCLOSE, (u32)my_fclose);
    LOG("取り付け完了");
}

/* ===================== winmm の転送 ===================== */
#include "winmm_exports.h"
#define DECL(n) static FARPROC p_##n;
WINMM_FUNCS(DECL)
static void load_winmm(void)
{
    char path[MAX_PATH];
    HMODULE w;
    GetSystemDirectoryA(path, MAX_PATH);
    lstrcatA(path, "\\winmm.dll");
    w = LoadLibraryA(path);
    if (!w) return;
#define GETP(n) p_##n = GetProcAddress(w, #n);
    WINMM_FUNCS(GETP)
}
#define THUNK(n) __declspec(naked) void ex_##n(void) { __asm { jmp dword ptr [p_##n] } }
WINMM_FUNCS(THUNK)

#ifdef AIJP_TEST
#include "testctl.inc"
#endif

BOOL WINAPI DllMain(HINSTANCE h, DWORD reason, LPVOID r)
{
    (void)r;
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        load_winmm();
        install(h);
#ifdef AIJP_TEST
        ctl_start();
#endif
    }
    return TRUE;
}
