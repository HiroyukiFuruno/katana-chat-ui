ARG NATIVE_BASE_IMAGE=rust:1.100.1-bookworm
FROM ${NATIVE_BASE_IMAGE}
ARG NATIVE_BASE_IMAGE
RUN printf '%s' "$NATIVE_BASE_IMAGE" | grep -Eq '^(docker.io/library/)?rust@sha256:[0-9a-f]{64}$'
ARG COV_TOOL_SHA=ec696360f94e7fca7ab941f4ac234edb5e6172c3132eff7fd6458b240f8d22b9
RUN rustup toolchain install 1.100.1 --profile minimal --component llvm-tools-preview
RUN curl --fail --location --retry 3 https://github.com/taiki-e/cargo-llvm-cov/releases/download/v0.9.4/cargo-llvm-cov-aarch64-unknown-linux-gnu.tar.gz --output /tmp/cargo-llvm-cov.tar.gz \
    && echo "${COV_TOOL_SHA}  /tmp/cargo-llvm-cov.tar.gz" | sha256sum --check \
    && tar -xzf /tmp/cargo-llvm-cov.tar.gz -C /usr/local/bin \
    && /usr/local/bin/cargo-llvm-cov llvm-cov --version
RUN apt-get update && apt-get install -y --no-install-recommends \
    clang cmake pkg-config libclang-dev libfontconfig1-dev libfreetype6-dev \
    libx11-dev libx11-xcb-dev libxcb1-dev libxcb-shape0-dev libxcb-xfixes0-dev \
    libxcb-xkb-dev libxcb-render0-dev libxcb-randr0-dev libxcb-sync-dev \
    libxkbcommon-dev libxkbcommon-x11-dev libxcb-imdkit-dev libwayland-dev \
    libasound2-dev libgtk-3-dev libssl-dev libvulkan-dev \
    xvfb xauth x11-utils xdotool imagemagick mesa-vulkan-drivers libgl1-mesa-dri \
    fonts-dejavu-core fonts-noto-cjk x11-apps openbox xclip \
    ca-certificates openssl python3 python3-pil curl dbus-x11 ibus ibus-mozc
RUN printf '%s\n' 'deb http://deb.debian.org/debian bookworm-backports main' > /etc/apt/sources.list.d/kcu-backports.list \
    && apt-get update && apt-get install -y --no-install-recommends -t bookworm-backports mesa-vulkan-drivers=25.0.7-2~bpo12+1
RUN dpkg --compare-versions "$(dpkg-query -W -f='${Version}' ca-certificates)" ge '20250419~deb12u2' \
    && update-ca-certificates --fresh
RUN set -eu; for tool in python3 Xvfb dbus-run-session dbus-monitor ibus-daemon ibus gsettings xdotool import identify openbox timeout ldd; do command -v "$tool"; done; \
    test -x /usr/lib/ibus-mozc/ibus-engine-mozc
RUN mkdir -p /tmp/.X11-unix && chmod 1777 /tmp/.X11-unix \
    && useradd --create-home --uid 10002 kcu-coverage
ENV LIBGL_ALWAYS_SOFTWARE=1
ENV RUSTUP_TOOLCHAIN=1.100.1 CARGO_HOME=/cov-cargo CARGO_TARGET_DIR=/cov-target \
    CARGO_BUILD_JOBS=2 CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0 \
    LANG=C.UTF-8 LC_ALL=C.UTF-8 PATH=/usr/local/bin:/usr/local/cargo/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin
USER kcu-coverage
WORKDIR /workspace
