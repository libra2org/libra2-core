#syntax=docker/dockerfile:1.4

FROM rust as rust-base
WORKDIR /libra2


RUN rm -f /etc/apt/apt.conf.d/docker-clean; echo 'Binary::apt::APT::Keep-Downloaded-Packages "true";' > /etc/apt/apt.conf.d/keep-cache
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && apt-get --no-install-recommends install -y \
        binutils \
        clang \
        cmake \
        curl \
        git \
        libdw-dev \
        libpq-dev \
        libssl-dev \
        libudev-dev \
        lld \
        pkg-config \
        protobuf-compiler

### Build Rust code ###
FROM rust-base as builder-base

# Confirm that this Dockerfile is being invoked from an appropriate builder.
# See https://github.com/libra2org/libra2-core/pull/2471
# See https://github.com/libra2org/libra2-core/pull/2472
ARG BUILT_VIA_BUILDKIT
ENV BUILT_VIA_BUILDKIT $BUILT_VIA_BUILDKIT
RUN test -n "$BUILT_VIA_BUILDKIT" || (printf "===\nREAD ME\n===\n\nYou likely just tried run a docker build using this Dockerfile using\nthe standard docker builder (e.g. docker build). The standard docker\nbuild command uses a builder that does not respect our .dockerignore\nfile, which will lead to a build failure. To build, you should instead\nrun a command like one of these:\n\ndocker/docker-bake-rust-all.sh\ndocker/docker-bake-rust-all.sh indexer\n\nIf you are 100 percent sure you know what you're doing, you can add this flag:\n--build-arg BUILT_VIA_BUILDKIT=true\n\nFor more information, see https://github.com/libra2org/libra2-core/\n\nThanks!" && false)

# cargo profile and features
ARG PROFILE
ENV PROFILE ${PROFILE}
ARG FEATURES
ENV FEATURES ${FEATURES}
ARG CARGO_TARGET_DIR
ENV CARGO_TARGET_DIR ${CARGO_TARGET_DIR}

# Keep all three builders on the pinned workspace toolchain.
ENV CARGO_BUILD_JOBS=3 CARGO_INCREMENTAL=0 CARGO_PROFILE_RELEASE_DEBUG=0 CARGO_PROFILE_PERFORMANCE_DEBUG=0
ENV CXXFLAGS="-include cstdint"
RUN --mount=type=secret,id=GIT_CREDENTIALS,target=/root/.git-credentials \
    git config --global credential.helper store

COPY --link . /libra2/
# Fail before any of the three builders starts compiling dependencies.
RUN test -s crates/genesis-v2/charter.json && test -s crates/genesis-v2/src/lab/enterprise.json && test -d ecosystem/indexer-processor-sdk/src/postgres/db/migrations

FROM builder-base as libra2-node-builder

RUN --mount=type=secret,id=GIT_CREDENTIALS,target=/root/.git-credentials \
    --mount=type=cache,target=/usr/local/cargo/git,id=libra2-cargo-git-cache \
    --mount=type=cache,target=/usr/local/cargo/registry,id=libra2-cargo-registry-cache \
    --mount=type=cache,target=/libra2/target,id=libra2-target,sharing=locked \
    docker/builder/build-node.sh

FROM builder-base as tools-builder

RUN --mount=type=secret,id=GIT_CREDENTIALS,target=/root/.git-credentials \
    --mount=type=cache,target=/usr/local/cargo/git,id=libra2-cargo-git-cache \
    --mount=type=cache,target=/usr/local/cargo/registry,id=libra2-cargo-registry-cache \
    --mount=type=cache,target=/libra2/target,id=libra2-target,sharing=locked \
    docker/builder/build-tools.sh

FROM builder-base as indexer-builder

RUN --mount=type=secret,id=GIT_CREDENTIALS,target=/root/.git-credentials \
    --mount=type=cache,target=/usr/local/cargo/git,id=libra2-cargo-git-cache \
    --mount=type=cache,target=/usr/local/cargo/registry,id=libra2-cargo-registry-cache \
    --mount=type=cache,target=/libra2/target,id=libra2-target,sharing=locked \
    docker/builder/build-indexer.sh
