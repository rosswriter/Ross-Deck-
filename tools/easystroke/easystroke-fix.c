/*
 * easystroke-fix: lets Easystroke run on Ubuntu 26.04 and later.
 *
 * Easystroke calls signal(SIGCHLD, SIG_IGN) so the commands it starts never linger as zombies. Since GTK's image
 * loading moved to glycin (gdk-pixbuf 2.44), every icon is decoded by a helper process (bwrap + glycin loader) that
 * GTK waits for; with SIGCHLD ignored the kernel reaps it first, the wait fails with ECHILD ("No child processes"),
 * the icon fails to load, and GTK aborts Easystroke.
 *
 * Loaded into Easystroke only (it does nothing in any other program), this turns that one SIG_IGN into a handler
 * that reaps only the processes Easystroke's own code forks (its gesture commands), so they still never linger,
 * while the image helpers GTK starts are left for GTK to wait for. Everything else passes straight through.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <link.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

extern char *program_invocation_short_name;

#define SLOTS 256
static volatile pid_t forked[SLOTS];          /* children forked by Easystroke's own code, not yet reaped */
static uintptr_t main_lo = UINTPTR_MAX, main_hi;
static int active;

static int find_main(struct dl_phdr_info *info, size_t size, void *data) {
    (void) size; (void) data;
    for (int i = 0; i < info->dlpi_phnum; i++) {
        if (info->dlpi_phdr[i].p_type != PT_LOAD) continue;
        uintptr_t lo = info->dlpi_addr + info->dlpi_phdr[i].p_vaddr, hi = lo + info->dlpi_phdr[i].p_memsz;
        if (lo < main_lo) main_lo = lo;
        if (hi > main_hi) main_hi = hi;
    }
    return 1;                                  /* the first object is the program itself */
}

/* Built into Ross's Easystroke package (1.1): /usr/bin/easystroke loads it with LD_PRELOAD; it takes itself out of
 * LD_PRELOAD again at once, so the programs Easystroke's gestures start don't get it. */
static void unpreload(void) {
    const char *v = getenv("LD_PRELOAD");
    if (!v || !strstr(v, "easystroke-fix.so")) return;
    char buf[4096] = "", *save = NULL, copy[4096];
    strncpy(copy, v, sizeof copy - 1);
    for (char *t = strtok_r(copy, ": ", &save); t; t = strtok_r(NULL, ": ", &save)) {
        if (strstr(t, "easystroke-fix.so")) continue;
        if (*buf) strncat(buf, ":", sizeof buf - strlen(buf) - 1);
        strncat(buf, t, sizeof buf - strlen(buf) - 1);
    }
    if (*buf) setenv("LD_PRELOAD", buf, 1); else unsetenv("LD_PRELOAD");
}

__attribute__((constructor)) static void init(void) {
    active = program_invocation_short_name && strcmp(program_invocation_short_name, "easystroke") == 0;
    unpreload();
    if (active) dl_iterate_phdr(find_main, NULL);
}

static void reap(int sig) {
    (void) sig;
    int saved = errno;
    for (int i = 0; i < SLOTS; i++) {
        pid_t pid = forked[i];
        if (pid > 0 && waitpid(pid, NULL, WNOHANG) != 0) forked[i] = 0;   /* reaped, or gone */
    }
    errno = saved;
}

pid_t fork(void) {
    static pid_t (*real)(void);
    if (!real) real = (pid_t (*)(void)) dlsym(RTLD_NEXT, "fork");
    uintptr_t from = (uintptr_t) __builtin_return_address(0);
    pid_t pid = real();
    if (pid > 0 && active && from >= main_lo && from < main_hi) {
        for (int i = 0; i < SLOTS; i++) if (forked[i] == 0) { forked[i] = pid; break; }
        reap(0);                               /* in case it already ended */
    }
    return pid;
}

static int swap(int signum, const struct sigaction *act, struct sigaction *mine) {
    if (signum != SIGCHLD || !act || !active) return 0;
    if (act->sa_handler != SIG_IGN && !(act->sa_flags & SA_NOCLDWAIT)) return 0;
    memset(mine, 0, sizeof *mine);
    mine->sa_handler = reap;
    mine->sa_flags = SA_RESTART | SA_NOCLDSTOP;
    sigemptyset(&mine->sa_mask);
    return 1;
}

int sigaction(int signum, const struct sigaction *act, struct sigaction *old) {
    static int (*real)(int, const struct sigaction *, struct sigaction *);
    if (!real) real = dlsym(RTLD_NEXT, "sigaction");
    struct sigaction mine;
    return real(signum, swap(signum, act, &mine) ? &mine : act, old);
}

sighandler_t signal(int signum, sighandler_t handler) {
    struct sigaction act, old;
    memset(&act, 0, sizeof act);
    act.sa_handler = handler;
    act.sa_flags = SA_RESTART;
    sigemptyset(&act.sa_mask);
    if (sigaction(signum, &act, &old) < 0) return SIG_ERR;
    return old.sa_handler;
}

sighandler_t bsd_signal(int signum, sighandler_t handler) { return signal(signum, handler); }
sighandler_t __sysv_signal(int signum, sighandler_t handler) { return signal(signum, handler); }
