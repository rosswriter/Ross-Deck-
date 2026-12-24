#define _GNU_SOURCE
#include "rossdesk_gestures.h"

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>
#include <wayland-server-core.h>

#include "droiddeck_ext.h"

#define MSG_INTS 6
#define MSG_BYTES (MSG_INTS * 4)

static const struct rd_gesture_ops *g_ops;
static struct wl_event_loop *g_loop;
static int g_listen_fd = -1;
static int g_client_fd = -1;
static struct wl_event_source *g_client_source;
static uint32_t g_watch;      /* the button lent to Linux */
static int g_held;            /* that button is down and Linux has it */
static int g_given;           /* Linux gave the desktop a press of it, not yet released */
static unsigned char g_inbuf[MSG_BYTES * 16];
static size_t g_inlen;

static void send_msg(int type, int a, int b, int c, int d, int e) {
    if (g_client_fd < 0) return;
    int32_t m[MSG_INTS] = { type, a, b, c, d, e };
    ssize_t n = send(g_client_fd, m, sizeof(m), MSG_DONTWAIT | MSG_NOSIGNAL);
    (void)n; /* a full socket drops a motion; Linux keeps the path it has */
}

static void drop_client(void) {
    if (g_client_source) wl_event_source_remove(g_client_source);
    g_client_source = NULL;
    if (g_client_fd >= 0) close(g_client_fd);
    g_client_fd = -1;
    if (g_given && g_ops) g_ops->button(g_watch, 0);
    g_watch = 0;
    g_held = 0;
    g_given = 0;
    g_inlen = 0;
}

static void handle(const int32_t *m) {
    switch (m[0]) {
    case RDG_WATCH:
        if (g_given) g_ops->button(g_watch, 0);
        g_given = 0;
        g_held = 0;
        g_watch = m[1] > 0 ? (uint32_t)m[1] : 0;
        droiddeck_log("gestures", "lending button 0x%x", g_watch);
        break;
    case RDG_BUTTON:
        if (m[1] <= 0) break;
        if ((uint32_t)m[1] == g_watch) {
            if (m[2] && g_given) break;
            if (!m[2] && !g_given) break;
            g_given = m[2] != 0;
        }
        g_ops->button((uint32_t)m[1], m[2] != 0);
        break;
    case RDG_KEY:
        if (m[1] > 0 && m[1] < 0x300) g_ops->key((uint32_t)m[1], m[2] != 0);
        break;
    case RDG_AXIS:
        g_ops->axis(m[1], m[2]);
        break;
    default:
        break;
    }
}

static int on_client(int fd, uint32_t mask, void *data) {
    (void)data;
    if (mask & (WL_EVENT_HANGUP | WL_EVENT_ERROR)) {
        drop_client();
        return 0;
    }
    for (;;) {
        ssize_t n = recv(fd, g_inbuf + g_inlen, sizeof(g_inbuf) - g_inlen, MSG_DONTWAIT);
        if (n == 0 || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) {
            droiddeck_log("gestures", "WeazyStroke left");
            drop_client();
            return 0;
        }
        if (n < 0) break;
        g_inlen += (size_t)n;
        size_t off = 0;
        while (g_inlen - off >= MSG_BYTES) {
            int32_t m[MSG_INTS];
            memcpy(m, g_inbuf + off, MSG_BYTES);
            off += MSG_BYTES;
            handle(m);
        }
        memmove(g_inbuf, g_inbuf + off, g_inlen - off);
        g_inlen -= off;
    }
    return 0;
}

static int on_accept(int fd, uint32_t mask, void *data) {
    (void)mask, (void)data;
    int c = accept4(fd, NULL, NULL, SOCK_CLOEXEC | SOCK_NONBLOCK);
    if (c < 0) return 0;
    drop_client(); /* one gesture program at a time: the newest wins */
    g_client_fd = c;
    g_client_source = wl_event_loop_add_fd(g_loop, c, WL_EVENT_READABLE, on_client, NULL);
    int w = 0, h = 0;
    g_ops->size(&w, &h);
    send_msg(RDG_HELLO, w, h, RDG_VERSION, 0, 0);
    droiddeck_log("gestures", "WeazyStroke connected (%dx%d)", w, h);
    return 0;
}

void rd_gestures_init(struct wl_event_loop *loop, const char *runtime_dir,
                      const struct rd_gesture_ops *ops) {
    if (!loop || !runtime_dir || !*runtime_dir || !ops) return;
    struct sockaddr_un sa;
    memset(&sa, 0, sizeof(sa));
    sa.sun_family = AF_UNIX;
    int len = snprintf(sa.sun_path, sizeof(sa.sun_path), "%s/rossdesk-gestures", runtime_dir);
    if (len <= 0 || len >= (int)sizeof(sa.sun_path)) return;
    unlink(sa.sun_path);
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (fd < 0) return;
    if (bind(fd, (struct sockaddr *)&sa, sizeof(sa)) != 0 || listen(fd, 2) != 0) {
        droiddeck_log("gestures", "no gesture socket at %s: %s", sa.sun_path, strerror(errno));
        close(fd);
        return;
    }
    chmod(sa.sun_path, 0666);
    g_ops = ops;
    g_loop = loop;
    g_listen_fd = fd;
    wl_event_loop_add_fd(loop, fd, WL_EVENT_READABLE, on_accept, NULL);
}

int rd_gestures_button(uint32_t evdev, int pressed) {
    if (g_client_fd < 0 || !g_watch || evdev != g_watch) return 0;
    if (pressed) {
        if (g_held) return 1;
        g_held = 1;
    } else {
        if (!g_held) return 0; /* pressed before Linux asked for it */
        g_held = 0;
    }
    double x = 0, y = 0;
    g_ops->pointer(&x, &y);
    send_msg(RDG_PRESS, (int)evdev, pressed ? 1 : 0, (int)x, (int)y, (int)g_ops->modifiers());
    return 1;
}

void rd_gestures_motion(void) {
    if (g_client_fd < 0 || !g_held) return;
    double x = 0, y = 0;
    g_ops->pointer(&x, &y);
    send_msg(RDG_MOTION, (int)x, (int)y, 0, 0, 0);
}
