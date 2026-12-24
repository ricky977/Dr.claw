# Dr.Claw 2.3.0 Multi-User Offline-Ready Image (Linux amd64 / CentOS Docker)
ARG NODE_IMAGE=node:22.23.4-slim
ARG UV_IMAGE=agentscope-registry.ap-southeast-1.cr.aliyuncs.com/agentscope/uv:0.13.4
ARG NPM_REGISTRY=https://registry.npmmirror.com
ARG PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple

# -----------------------------------------------------------------------------
# Stage 1: build console frontend (zero external CDN links).
# -----------------------------------------------------------------------------
FROM ${NODE_IMAGE} AS console-builder
ARG NPM_REGISTRY
WORKDIR /app
COPY console /app/console
COPY src/qwenpaw/plugins/frontend /app/src/qwenpaw/plugins/frontend
RUN cd /app/console \
    && npm config set registry "${NPM_REGISTRY}" \
    && NODE_OPTIONS="--max-old-space-size=16384" npm ci --include=dev \
    && NODE_OPTIONS="--max-old-space-size=16384" npm run build

# Alias for uv binary so COPY --from can reference a build-arg image.
FROM ${UV_IMAGE} AS uv-src

# -----------------------------------------------------------------------------
# Stage 2: runtime image with Python 3.11, Hub isolation, Chromium & medical tools
# -----------------------------------------------------------------------------
FROM ${NODE_IMAGE}

ARG NPM_REGISTRY
ARG PIP_INDEX_URL
ARG QWENPAW_MANAGED_RUNTIME_BOUNDARY_VERSION
LABEL io.drclaw.version="2.3.0" \
      io.qwenpaw.managed-runtime-boundary.version=${QWENPAW_MANAGED_RUNTIME_BOUNDARY_VERSION}

# Verify Node runtime matches .nvmrc
COPY .nvmrc /tmp/qwenpaw-node-version
RUN expected_version="v$(tr -d '[:space:]' < /tmp/qwenpaw-node-version)" \
  && actual_version="$(node --version)" \
  && if [ "${actual_version}" != "${expected_version}" ]; then \
       echo "Node version mismatch: expected ${expected_version}, got ${actual_version}" >&2; \
       exit 1; \
     fi \
  && rm /tmp/qwenpaw-node-version

ENV NODE_ENV=production
ENV WORKSPACE_DIR=/app
ENV DRCLAW_WORKING_DIR=/app/working
ENV DRCLAW_SECRET_DIR=/app/working.secret
ENV DRCLAW_BACKUP_DIR=/app/working.backups
ENV QWENPAW_WORKING_DIR=/app/working
ENV QWENPAW_SECRET_DIR=/app/working.secret
ENV QWENPAW_BACKUP_DIR=/app/working.backups

ARG DRCLAW_DISABLED_CHANNELS="imessage"
ENV DRCLAW_DISABLED_CHANNELS=${DRCLAW_DISABLED_CHANNELS}
ENV QWENPAW_DISABLED_CHANNELS=${DRCLAW_DISABLED_CHANNELS}
ARG DRCLAW_ENABLED_CHANNELS=""
ENV DRCLAW_ENABLED_CHANNELS=${DRCLAW_ENABLED_CHANNELS}
ENV QWENPAW_ENABLED_CHANNELS=${DRCLAW_ENABLED_CHANNELS}

ARG DEBIAN_FRONTEND=noninteractive
ARG APT_MIRROR=http://mirrors.aliyun.com

# Switch Debian apt mirror for reliable domestic builds and enable automatic retries
RUN if [ -n "${APT_MIRROR}" ]; then \
      sed -i "s|http://deb.debian.org|${APT_MIRROR}|g; s|https://deb.debian.org|${APT_MIRROR}|g" \
        /etc/apt/sources.list.d/debian.sources /etc/apt/sources.list 2>/dev/null || true; \
    fi \
  && printf 'Acquire::Retries "5";\nAcquire::http::Timeout "30";\nAcquire::https::Timeout "30";\n' \
       > /etc/apt/apt.conf.d/99-drclaw-retries

# Base runtime, desktop/browser XVFB, and bubblewrap for Hub multi-user isolation
RUN apt-get update && apt-get install -y --fix-missing \
    ca-certificates \
    curl \
    bubblewrap \
    python3 \
    python3-dev \
    python3-venv \
    build-essential \
    libssl-dev \
    libffi-dev \
    git \
    supervisor \
    vim \
    gettext-base \
    xfce4 \
    xfce4-terminal \
    xvfb \
    dbus-x11 \
    fonts-wqy-zenhei \
    fonts-wqy-microhei \
  && update-ca-certificates \
  && rm -rf /var/lib/apt/lists/* \
  && apt-get clean

# Upgrade apt sources to HTTPS (avoids plain HTTP port-80 resets on large deb packages)
RUN sed -i "s|http://mirrors.aliyun.com|https://mirrors.aliyun.com|g; s|http://deb.debian.org|https://mirrors.aliyun.com|g" \
      /etc/apt/sources.list.d/debian.sources /etc/apt/sources.list 2>/dev/null || true \
  && printf 'Acquire::Retries "10";\nAcquire::http::Timeout "60";\nAcquire::https::Timeout "60";\n' \
       > /etc/apt/apt.conf.d/99-drclaw-retries

# System Chromium for offline Playwright / Browser tools
RUN apt-get update && apt-get install -y --fix-missing \
    chromium \
    chromium-sandbox \
    libx11-xcb1 \
    libxcomposite1 \
    libxdamage1 \
    libxext6 \
    libxfixes3 \
    libxi6 \
    libxtst6 \
    libnss3 \
    libglib2.0-0 \
    libdrm2 \
    libgbm1 \
    libasound2 \
    fonts-liberation \
    libu2f-udev \
  && rm -rf /var/lib/apt/lists/* \
  && apt-get clean

# Medical document / PDF / Office / OCR / Audio-Video system toolchain
RUN apt-get update && apt-get install -y --fix-missing \
    libreoffice \
    poppler-utils \
    qpdf \
    pdftk-java \
    tesseract-ocr \
    tesseract-ocr-chi-sim \
    tesseract-ocr-chi-tra \
    tesseract-ocr-eng \
    pandoc \
    imagemagick \
    ffmpeg \
  && rm -rf /var/lib/apt/lists/* \
  && apt-get clean

RUN sed -i 's/^CHROMIUM_FLAGS=""/CHROMIUM_FLAGS="--no-sandbox"/' /usr/bin/chromium

ENV PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/usr/bin/chromium
ENV PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1
ENV DRCLAW_RUNNING_IN_CONTAINER=1
ENV QWENPAW_RUNNING_IN_CONTAINER=1

WORKDIR ${WORKSPACE_DIR}

# Verify Debian's Python satisfies >=3.11,<3.14 and create /app/venv
COPY --from=uv-src /uv /bin/uv
RUN python3 -c 'import sys; assert (3, 11) <= sys.version_info[:2] < (3, 14), sys.version' \
  && python3 -m venv /app/venv
ENV PATH="/app/venv/bin:$PATH"

COPY pyproject.toml setup.py MANIFEST.in README.md ./
COPY scripts/pack ./scripts/pack
COPY plugins/channel ./plugins/channel
COPY src ./src
COPY plugins/hub ./plugins/hub
COPY packages/qwenpawmail-mcp/src/qwenpawmail_mcp ./packages/qwenpawmail-mcp/src/qwenpawmail_mcp
COPY docs/ ./src/qwenpaw/docs/
COPY --from=console-builder /app/console/dist/ ./src/qwenpaw/console/

# Validate channel contracts, build wheel, and pre-install ALL [channels,hub] + medical + OpenIM deps
RUN UV_INDEX_URL="${PIP_INDEX_URL}" UV_EXTRA_INDEX_URL="https://pypi.org/simple" UV_INDEX_STRATEGY="unsafe-best-match" \
      uv pip install --python /app/venv/bin/python --no-cache-dir \
      "pip>=24.0" "certifi>=2026.10.19" "setuptools<82" wheel -r scripts/pack/channel-contract-requirements.txt \
    && python scripts/pack/validate_channel_contracts.py \
    && python -c 'import setuptools.build_meta as b; b.build_wheel("/tmp/drclaw-wheel")' \
    && set -- /tmp/drclaw-wheel/*.whl \
    && UV_INDEX_URL="${PIP_INDEX_URL}" UV_EXTRA_INDEX_URL="https://pypi.org/simple" UV_INDEX_STRATEGY="unsafe-best-match" \
      uv pip install --python /app/venv/bin/python --no-cache-dir "$1[channels,hub]" \
    && rm -rf ./build /tmp/drclaw-wheel

# Install global npm packages used by document generation skills
RUN npm config set registry "${NPM_REGISTRY}" \
    && npm install -g pptxgenjs docx react-icons react react-dom sharp \
    && npm cache clean --force

# Lock runtime defaults for pure offline multi-user operation
ENV DRCLAW_OFFLINE_MODE=true
ENV DRCLAW_CHANNEL_PRESET=channels-full
ENV QWENPAW_CHANNEL_PRESET=channels-full
ENV DRCLAW_RUNTIME_MODE=hub
ENV DRCLAW_PORT=8088
ENV QWENPAW_PORT=8088
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
ENV UV_OFFLINE=1

COPY deploy/hub.yaml /etc/drclaw/hub.yaml
COPY deploy/config/supervisord.conf.template /etc/supervisor/conf.d/supervisord.conf.template
COPY --chmod=755 deploy/entrypoint.sh /entrypoint.sh

EXPOSE 8088

CMD ["/entrypoint.sh"]
