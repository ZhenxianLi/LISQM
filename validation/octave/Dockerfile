# GNU Octave with its signal package, in which the MATLAB runners are run locally (see validation/README.md).
FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
RUN apt-get update \
    && apt-get install -y --no-install-recommends octave=11.1.0-3 octave-signal=1.4.7-1build1 \
    && rm -rf /var/lib/apt/lists/*
