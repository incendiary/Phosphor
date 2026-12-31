# ============================================================
# Stage 1: Build patched s3270 binary from source
# ============================================================
# Phosphor requires a patched build of suite3270 3.6ga4 that removes
# field-protection checks, allowing it to interact with protected screen
# fields. The patch is applied before compilation.
#
# Only s3270 (headless scripting binary) is built. suite3270 3.6ga4
# predates GCC 10's -fno-common default and fails to link on GCC 13
# (Ubuntu 24.04). The builder uses Ubuntu 20.04 (GCC 9, -fcommon by
# default) to compile the binary; the runtime image stays on 24.04.
FROM ubuntu:20.10@sha256:a7b08558af07bcccca994b01e1c84f1d14a2156e0099fcf7fcf73f52d082791e AS suite3270builder

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    wget \
    build-essential \
    automake \
    libxt-dev \
    libxmu-headers \
    xfonts-utils \
    libxaw7-dev \
    libncurses-dev \
    tclsh \
    tcl8.6-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

RUN wget -q \
    "https://sourceforge.net/projects/x3270/files/x3270/3.6ga4/suite3270-3.6ga4-src.tgz/download" \
    -O suite3270.tgz \
    && tar xzf suite3270.tgz

WORKDIR /build/suite3270-3.6

COPY suite3270-full.patch .

# Keep suite3270's own notice (the leading comment of a source file) for the image.
RUN sed -n '1,/\*\//p' Common/ctlr.c > /suite3270.txt \
    && grep -q 'Redistribution' /suite3270.txt

RUN patch -p1 < suite3270-full.patch \
    && ./configure --enable-static \
    && make s3270 \
    && install -m 755 obj/*/s3270/s3270 /usr/local/bin/s3270


# ============================================================
# Stage 2: Phosphor runtime image
# ============================================================
FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09

LABEL org.opencontainers.image.title="Phosphor"
LABEL org.opencontainers.image.description="Mainframe TN3270 security assessment tool"
LABEL org.opencontainers.image.source="https://github.com/incendiary/Phosphor"
LABEL org.opencontainers.image.licenses="GPL-3.0-only"

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy patched s3270 binary from builder stage
COPY --from=suite3270builder /usr/local/bin/s3270 /app/lin_Binaries/s3270
COPY --from=suite3270builder /suite3270.txt /app/licenses/suite3270.txt

# Install Python dependencies before copying source so this layer is cached
COPY requirements.txt .
RUN pip3 install --no-cache-dir --break-system-packages -r requirements.txt

# Copy only what runs: anything else in the build directory (results database,
# saved screens, scanner settings) stays out of the image.
COPY phosphor.py default.xml LICENSE THIRD_PARTY_NOTICES.md ./
COPY inc/ inc/
COPY py3270/ py3270/

# Fails the build if a file the program imports was left out.
RUN python3 phosphor.py --help > /dev/null

# Phosphor runs headless (s3270) inside Docker.
ENTRYPOINT ["python3", "phosphor.py"]
