#!/usr/bin/env bash
set -x
echo 1 | sudo tee /sys/class/graphics/fbcon/cursor_blink
