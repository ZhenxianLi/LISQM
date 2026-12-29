#!/bin/sh
# Builds LISQM's program for zwickerloudness in a copy of its source (see runner.yaml): build.sh FOLDER
set -e
# Each of the two tools is compiled as its readme says, without options. Only the name of its main function is another,
# and its variables are kept to itself, so that program.c can start both; it also reads zwicker's variable N.
cd loudness-020
gcc -w -Dmain=zwicker_main -c zwicker.c
objcopy --keep-global-symbol=zwicker_main --keep-global-symbol=N zwicker.o
gcc -w -Dmain=bandsplitter_main -c bandsplitter.c
objcopy --keep-global-symbol=bandsplitter_main bandsplitter.o
gcc -Wall -static /runner/program.c zwicker.o bandsplitter.o -lm -o "$1/lisqm-zwickerloudness"
