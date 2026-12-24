#pragma once
#include <stdint.h>

/* The desktops run inside this compositor, so Linux has no mouse device a gesture program could
 * read. WeazyStroke connects to "rossdesk-gestures" in the runtime folder and names a trigger
 * button; presses of it are then held back from the desktop and sent there, with the pointer's
 * path, and WeazyStroke sends back the clicks, keys and scrolling the desktop should get. */

struct wl_event_loop;

struct rd_gesture_ops {
    void (*button)(uint32_t evdev, int pressed);
    void (*key)(uint32_t evdev, int pressed);
    void (*axis)(int vertical120, int horizontal120);
    void (*pointer)(double *x, double *y);
    void (*size)(int *w, int *h);
    uint32_t (*modifiers)(void); /* 1 Shift, 4 Ctrl, 8 Alt, 0x40 Super */
};

/* Six 32-bit integers per message. */
enum {
    RDG_HELLO = 1,   /* a=width b=height c=version */
    RDG_PRESS = 2,   /* a=button b=pressed c=x d=y e=modifiers */
    RDG_MOTION = 3,  /* a=x b=y */
    RDG_WATCH = 10,  /* a=button to lend, 0 = none */
    RDG_BUTTON = 11, /* a=button b=pressed */
    RDG_KEY = 12,    /* a=key b=pressed */
    RDG_AXIS = 13,   /* a=vertical b=horizontal, 120 a wheel step */
};
#define RDG_VERSION 1

void rd_gestures_init(struct wl_event_loop *loop, const char *runtime_dir,
                      const struct rd_gesture_ops *ops);
int rd_gestures_button(uint32_t evdev, int pressed);
void rd_gestures_motion(void);
