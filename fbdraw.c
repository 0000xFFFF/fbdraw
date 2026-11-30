#include <fcntl.h>
#include <linux/fb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

#pragma pack(push, 1)
typedef struct {
    uint16_t bfType;
    uint32_t bfSize;
    uint16_t bfReserved1;
    uint16_t bfReserved2;
    uint32_t bfOffBits;
} BMPHeader;

typedef struct {
    uint32_t biSize;
    int32_t  biWidth;
    int32_t  biHeight;
    uint16_t biPlanes;
    uint16_t biBitCount;
    uint32_t biCompression;
    uint32_t biSizeImage;
    int32_t  biXPelsPerMeter;
    int32_t  biYPelsPerMeter;
    uint32_t biClrUsed;
    uint32_t biClrImportant;
} BMPInfoHeader;
#pragma pack(pop)

int main(int argc, char **argv) {
    const char *fb_path = "/dev/fb0";
    const char *bmp_path = (argc > 1) ? argv[1] : "status.bmp";

    int fb_fd = open(fb_path, O_RDWR);
    if (fb_fd < 0) {
        perror("open /dev/fb0");
        return 1;
    }

    struct fb_var_screeninfo vinfo;
    struct fb_fix_screeninfo finfo;
    if (ioctl(fb_fd, FBIOGET_VSCREENINFO, &vinfo) < 0) {
        perror("FBIOGET_VSCREENINFO");
        close(fb_fd);
        return 1;
    }
    if (ioctl(fb_fd, FBIOGET_FSCREENINFO, &finfo) < 0) {
        perror("FBIOGET_FSCREENINFO");
        close(fb_fd);
        return 1;
    }

    printf("Screen: %ux%u, %u bpp, line_length=%u\n",
           vinfo.xres, vinfo.yres, vinfo.bits_per_pixel, finfo.line_length);

    size_t fb_size = (size_t)finfo.line_length * vinfo.yres;
    uint8_t *fb_mem = mmap(NULL, finfo.smem_len, PROT_READ | PROT_WRITE, MAP_SHARED, fb_fd, 0);
    if (fb_mem == MAP_FAILED) {
        perror("mmap");
        close(fb_fd);
        return 1;
    }

    FILE *fp = fopen(bmp_path, "rb");
    if (!fp) {
        perror("fopen bmp");
        munmap(fb_mem, finfo.smem_len);
        close(fb_fd);
        return 1;
    }

    BMPHeader bh;
    BMPInfoHeader bih;
    if (fread(&bh, sizeof(bh), 1, fp) != 1 || fread(&bih, sizeof(bih), 1, fp) != 1) {
        fprintf(stderr, "Failed to read BMP headers\n");
        fclose(fp);
        munmap(fb_mem, finfo.smem_len);
        close(fb_fd);
        return 1;
    }

    if (bh.bfType != 0x4D42 || bih.biCompression != 0 ||
        (bih.biBitCount != 24 && bih.biBitCount != 32)) {
        fprintf(stderr, "Unsupported BMP format (need uncompressed 24-bit or 32-bit BMP)\n");
        fclose(fp);
        munmap(fb_mem, finfo.smem_len);
        close(fb_fd);
        return 1;
    }

    int bmp_w = bih.biWidth;
    int top_down = 0;
    int bmp_h = bih.biHeight;
    if (bmp_h < 0) {
        top_down = 1;
        bmp_h = -bmp_h;
    }

    int bpp_bytes = bih.biBitCount / 8;
    size_t bmp_stride = (((size_t)bmp_w * bpp_bytes) + 3) & ~3u;
    uint8_t *bmp_pixels = malloc(bmp_stride * (size_t)bmp_h);
    if (!bmp_pixels) {
        perror("malloc");
        fclose(fp);
        munmap(fb_mem, finfo.smem_len);
        close(fb_fd);
        return 1;
    }

    fseek(fp, (long)bh.bfOffBits, SEEK_SET);
    if (fread(bmp_pixels, 1, bmp_stride * (size_t)bmp_h, fp) != bmp_stride * (size_t)bmp_h) {
        fprintf(stderr, "Failed to read BMP pixel data\n");
        free(bmp_pixels);
        fclose(fp);
        munmap(fb_mem, finfo.smem_len);
        close(fb_fd);
        return 1;
    }
    fclose(fp);

    memset(fb_mem, 0, fb_size);

    uint32_t copy_w = (uint32_t)bmp_w < vinfo.xres ? (uint32_t)bmp_w : vinfo.xres;
    uint32_t copy_h = (uint32_t)bmp_h < vinfo.yres ? (uint32_t)bmp_h : vinfo.yres;
    uint32_t fb_bpp_bytes = vinfo.bits_per_pixel / 8;

    for (uint32_t y = 0; y < copy_h; y++) {
        int src_y = top_down ? (int)y : (bmp_h - 1 - (int)y);
        const uint8_t *src_row = bmp_pixels + (size_t)src_y * bmp_stride;
        uint8_t *dst_row = fb_mem + (size_t)y * finfo.line_length;

        for (uint32_t x = 0; x < copy_w; x++) {
            const uint8_t *px = src_row + (size_t)x * bpp_bytes;
            uint8_t b = px[0];
            uint8_t g = px[1];
            uint8_t r = px[2];

            uint32_t val =
                ((uint32_t)(r >> (8 - vinfo.red.length))   << vinfo.red.offset) |
                ((uint32_t)(g >> (8 - vinfo.green.length)) << vinfo.green.offset) |
                ((uint32_t)(b >> (8 - vinfo.blue.length))  << vinfo.blue.offset);

            uint8_t *dst_px = dst_row + (size_t)x * fb_bpp_bytes;
            memcpy(dst_px, &val, fb_bpp_bytes);
        }
    }

    free(bmp_pixels);
    munmap(fb_mem, finfo.smem_len);
    close(fb_fd);

    fflush(stdout); // Ensure prompt is displayed
    getchar();      // Blocks until user presses Enter

    return 0;
}
