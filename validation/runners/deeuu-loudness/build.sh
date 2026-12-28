#!/bin/sh
# Builds LISQM's program for deeuu/loudness in a copy of its source (see runner.yaml): build.sh FOLDER
set -e
apt-get update -qq
apt-get install -y -qq --no-install-recommends g++ libfftw3-dev zlib1g-dev >/dev/null
apt-cache policy g++ libfftw3-dev zlib1g-dev | grep -B1 Installed
# The files that the project's Makefile compiles, except the two that read audio files, which need libsndfile.
files=$(sed -n 's|.*\.\./\(src/[A-Za-z0-9/]*\.cpp\).*|\1|p' build/Makefile | grep -v AudioFile)
g++ -std=c++11 -O3 -w -static -I. $files /runner/program.cpp -lfftw3 -lz -o "$1/lisqm-deeuu-loudness"
