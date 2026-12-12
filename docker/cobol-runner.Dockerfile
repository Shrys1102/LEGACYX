# Isolated GnuCOBOL Sandbox Runner (for M5 Differential Verification)
# Build: docker build -f docker/cobol-runner.Dockerfile -t legacyx-cobol-runner:latest .
# Run:   --network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges --pids-limit=64 --user 10001:10001
FROM debian:bookworm-20250203-slim

LABEL org.opencontainers.image.title="legacyx-cobol-runner" \
      org.opencontainers.image.description="Isolated GnuCOBOL sandbox compiler & runtime for LEGACYX M5 verification"

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       gnucobol \
       gcc \
       libc6-dev \
    && rm -rf /var/lib/apt/lists/* \
    && cobc --version

RUN groupadd --gid 10001 sandbox \
    && useradd --uid 10001 --gid 10001 --create-home sandbox

RUN mkdir -p /work/src /work/in /work/out /work/target \
    && chown -R sandbox:sandbox /work

ENV TMPDIR=/work/target/tmp \
    HOME=/work/target/home

USER sandbox
WORKDIR /work
