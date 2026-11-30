#!/usr/bin/env python3
import fcntl
import mmap
import os
import signal
import struct
import sys

FB_DEVICE = "/dev/fb0"

# Linux <linux/fb.h> ioctl constants (x86_64 / most common architectures)
FBIOGET_VSCREENINFO = 0x4600

# struct fb_var_screeninfo layout (in 32-bit unsigned ints / __u32):
# 0: xres, 1: yres, 2: xres_virtual, 3: yres_virtual, 4: xoffset, 5: yoffset,
# 6: bits_per_pixel, 7: grayscale,
# 8..10: red (offset, length, msb_right)
# 11..13: green (offset, length, msb_right)
# 14..16: blue (offset, length, msb_right)
# 17..19: transp (offset, length, msb_right)
FB_VAR_SCREENINFO_FMT = "40I" # 160 bytes
FB_VAR_SCREENINFO_SIZE = struct.calcsize(FB_VAR_SCREENINFO_FMT)

# VT100 / Linux console cursor control sequences:
# Hide / disable cursor blink: \x1b[?25l (DECTCEM reset)
# Show cursor: \x1b[?25h (DECTCEM set)
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"


def hide_cursor() -> None:
    sys.stdout.write(HIDE_CURSOR)
    sys.stdout.flush()


def show_cursor() -> None:
    sys.stdout.write(SHOW_CURSOR)
    sys.stdout.flush()


def handle_exit(signum: int, _frame: object) -> None:
    show_cursor()
    sys.exit(128 + signum)


def pack_color(
    r: int,
    g: int,
    b: int,
    bpp: int,
    red_cfg: tuple[int, int, int],
    green_cfg: tuple[int, int, int],
    blue_cfg: tuple[int, int, int],
) -> bytes:
    def scale_channel(val: int, offset: int, length: int) -> int:
        if length <= 0:
            return 0
        scaled = (val * ((1 << length) - 1)) // 255
        return (scaled & ((1 << length) - 1)) << offset

    pixel = (
        scale_channel(r, red_cfg[0], red_cfg[1])
        | scale_channel(g, green_cfg[0], green_cfg[1])
        | scale_channel(b, blue_cfg[0], blue_cfg[1])
    )

    if bpp == 32:
        return struct.pack("<I", pixel)
    if bpp == 24:
        return pixel.to_bytes(3, byteorder="little")
    if bpp == 16:
        return struct.pack("<H", pixel)
    raise ValueError(f"Unsupported bits_per_pixel: {bpp}")


def main() -> None:
    # Disable cursor blinking / hide cursor at startup
    hide_cursor()

    # Register signal handlers so cursor control char is printed on termination
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, handle_exit)

    try:
        buf = bytearray(FB_VAR_SCREENINFO_SIZE)
        with open(FB_DEVICE, "r+b") as fb:
            fcntl.ioctl(fb, FBIOGET_VSCREENINFO, buf)
            unpacked = struct.unpack(FB_VAR_SCREENINFO_FMT, buf)

            width = unpacked[0]
            height = unpacked[1]
            bpp = unpacked[6]

            red_cfg = (unpacked[8], unpacked[9], unpacked[10])
            green_cfg = (unpacked[11], unpacked[12], unpacked[13])
            blue_cfg = (unpacked[14], unpacked[15], unpacked[16])

            bytes_per_pixel = bpp // 8
            fb_size = width * height * bytes_per_pixel

            red_pixel = pack_color(
                r=255,
                g=0,
                b=0,
                bpp=bpp,
                red_cfg=red_cfg,
                green_cfg=green_cfg,
                blue_cfg=blue_cfg,
            )

            with mmap.mmap(
                fb.fileno(),
                fb_size,
                flags=mmap.MAP_SHARED,
                prot=mmap.PROT_WRITE | mmap.PROT_READ,
            ) as mm:
                mm.seek(0)
                mm.write(red_pixel * (width * height))
                mm.flush()

            print(f"Drew {width}x{height} ({bpp} bpp) red rectangle on {FB_DEVICE}.")
            print("Press Ctrl+C to exit and restore cursor.")

            # Keep running until interrupted/terminated so signal handler triggers
            signal.pause()
    finally:
        # Ensure cursor is restored on normal exit or unhandled exception
        show_cursor()


if __name__ == "__main__":
    main()
