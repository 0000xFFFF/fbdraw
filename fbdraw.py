import fcntl
import mmap
import os
import struct
from PIL import Image, ImageDraw, ImageFont

FBIOGET_VSCREENINFO = 0x4600
FBIOGET_FSCREENINFO = 0x4602


def get_fb_info(fb_path="/dev/fb0"):
    with open(fb_path, "rb+") as fd:
        # struct fb_var_screeninfo starts with xres, yres, xres_virtual, yres_virtual,
        # xoffset, yoffset, bits_per_pixel, grayscale (8x __u32 = 32 bytes)
        var_buf = bytearray(160)
        fcntl.ioctl(fd, FBIOGET_VSCREENINFO, var_buf)
        xres, yres, _, _, _, _, bpp, _ = struct.unpack_from("8I", var_buf)

        # struct fb_fix_screeninfo: char id[16] (16s), unsigned long smem_start (L),
        # __u32 smem_len (I), __u32 type (I), __u32 type_aux (I), __u32 visual (I),
        # __u16 xpanstep (H), __u16 ypanstep (H), __u16 ywrapstep (H), __u32 line_length (I)
        fix_buf = bytearray(68)
        fcntl.ioctl(fd, FBIOGET_FSCREENINFO, fix_buf)
        _, _, smem_len, _, _, _, _, _, _, line_length = struct.unpack_from(
            "16sL4I3HI", fix_buf
        )

    return {
        "width": xres,
        "height": yres,
        "bpp": bpp,
        "line_length": line_length,
        "smem_len": smem_len,
    }


def render_status_bmp_bytes(width, height, font_path, emoji_font_path):
    img = Image.new("RGBA", (width, height), (18, 20, 26, 255))
    draw = ImageDraw.Draw(img)

    font = ImageFont.truetype(font_path, 36)
    draw.text((40, 40), "\uf085  SERVER STATUS: OK", font=font, fill=(140, 240, 180, 255))

    # Optional: save a .bmp snapshot if you also want a BMP on disk
    # img.convert("RGB").save("/tmp/status.bmp")

    if emoji_font_path and os.path.exists(emoji_font_path):
        efont = ImageFont.truetype(emoji_font_path, 36)
        draw.text((40, 100), "🚀  Load: 0.42  |  Temp: 41°C", font=efont, fill=(230, 235, 245, 255))

    return img


def flush_to_fb(img, info, fb_path="/dev/fb0"):
    w, h = info["width"], info["height"]
    stride = info["line_length"]
    bpp = info["bpp"]

    if bpp != 32:
        raise RuntimeError(f"Expected 32 bpp framebuffer, got {bpp}")

    # Convert RGBA -> BGRA for typical little-endian 32-bit framebuffers
    r, g, b, a = img.convert("RGBA").split()
    bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()

    row_bytes = w * 4
    out = bytearray(stride * h)
    for y in range(h):
        src_start = y * row_bytes
        dst_start = y * stride
        out[dst_start : dst_start + row_bytes] = bgra[src_start : src_start + row_bytes]

    with open(fb_path, "r+b") as fd:
        mm = mmap.mmap(fd.fileno(), info["smem_len"], access=mmap.ACCESS_WRITE)
        try:
            mm.seek(0)
            mm.write(out)
            mm.flush()
        finally:
            mm.close()


if __name__ == "__main__":
    info = get_fb_info("/dev/fb0")
    print(f"Framebuffer: {info['width']}x{info['height']} @ {info['bpp']}bpp (stride={info['line_length']})")
    img = render_status_bmp_bytes(
        info["width"],
        info["height"],
        "/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Regular.ttf",
        "/usr/share/fonts/noto/NotoColorEmoji.ttf",
    )
    flush_to_fb(img, info, "/dev/fb0")
