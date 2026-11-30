#!/usr/bin/env bash
set -x
echo 0 | sudo tee /sys/class/graphics/fbcon/cursor_blink
