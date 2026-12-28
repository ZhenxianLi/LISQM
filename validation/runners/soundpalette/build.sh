#!/bin/sh
# Builds LISQM's program for SoundPalette in a copy of its source (see runner.yaml): build.sh FOLDER
set -e
# KissFFT 131.1.0, as cmake/Dependencies.cmake names it, in single precision as core/CMakeLists.txt sets it.
git clone -q --depth 1 --branch 131.1.0 https://github.com/mborgerding/kissfft /tmp/kissfft
test "$(git -C /tmp/kissfft rev-parse HEAD)" = 8f47a67f595a6641c566087bf5277034be64f24d
# The options are those of CMake's release build, which the project's CMakeLists.txt sets, and of KissFFT's own.
gcc -O3 -DNDEBUG -ffast-math -fomit-frame-pointer -Dkiss_fft_scalar=float -c /tmp/kissfft/kiss_fft.c \
  /tmp/kissfft/kiss_fftr.c
g++ -std=gnu++20 -O3 -DNDEBUG -Dkiss_fft_scalar=float -static -Icore/include -Icore/src/psycho -I/tmp/kissfft \
  core/src/psycho/*.cpp /runner/program.cpp kiss_fft.o kiss_fftr.o -o "$1/lisqm-soundpalette"
