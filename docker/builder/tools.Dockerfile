### Tools Image ###
FROM debian-base AS tools

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && apt-get --no-install-recommends --allow-downgrades -y \
    install \
    wget \
    curl \
    perl-base \
    libtinfo6 \
    git \
    socat \
    python3-botocore \
    awscli \
    gnupg2 \
    pigz

# Trust the Google signing key only for this package source.
RUN curl -fsSL https://packages.cloud.google.com/apt/doc/apt-key.gpg -o /tmp/cloud-key && \
    gpg --batch --dearmor -o /usr/share/keyrings/cloud.google.gpg /tmp/cloud-key && \
    rm /tmp/cloud-key && \
    echo "deb [signed-by=/usr/share/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" > /etc/apt/sources.list.d/google-cloud-sdk.list && \
    apt-get update && \
    apt-get -y install google-cloud-cli && \
    gcloud --version

RUN ln -s /usr/bin/python3 /usr/local/bin/python
COPY --link docker/tools/boto.cfg /etc/boto.cfg

RUN wget https://storage.googleapis.com/pub/gsutil.tar.gz -O- | tar --gzip --directory /opt --extract && ln -s /opt/gsutil/gsutil /usr/local/bin
RUN cd /usr/local/bin && wget "https://storage.googleapis.com/kubernetes-release/release/v1.18.6/bin/linux/amd64/kubectl" -O kubectl && chmod +x kubectl

COPY --link --from=tools-builder /libra2/dist/libra2-debugger /usr/local/bin/libra2-debugger
COPY --link --from=tools-builder /libra2/dist/libra2 /usr/local/bin/libra2
COPY --link --from=tools-builder /libra2/dist/libra2-openapi-spec-generator /usr/local/bin/libra2-openapi-spec-generator
COPY --link --from=tools-builder /libra2/dist/libra2-fn-check-client /usr/local/bin/libra2-fn-check-client
COPY --link --from=tools-builder /libra2/dist/libra2-transaction-emitter /usr/local/bin/libra2-transaction-emitter
COPY --link --from=tools-builder /libra2/dist/libra2-api-tester /usr/local/bin/libra2-api-tester

# Copy the example module to publish for api-tester
COPY --link --from=tools-builder /libra2/libra2-move/framework/libra2-framework /libra2-move/framework/libra2-framework
COPY --link --from=tools-builder /libra2/libra2-move/framework/libra2-stdlib /libra2-move/framework/libra2-stdlib
COPY --link --from=tools-builder /libra2/libra2-move/framework/move-stdlib /libra2-move/framework/move-stdlib
COPY --link --from=tools-builder /libra2/libra2-move/move-examples/hello_blockchain /libra2-move/move-examples/hello_blockchain

### Get Libra2 Move releases for genesis ceremony
RUN mkdir -p /libra2-framework/move
COPY --link --from=tools-builder /libra2/dist/head.mrb /libra2-framework/move/head.mrb

# add build info
ARG BUILD_DATE
ENV BUILD_DATE ${BUILD_DATE}
ARG GIT_TAG
ENV GIT_TAG ${GIT_TAG}
ARG GIT_BRANCH
ENV GIT_BRANCH ${GIT_BRANCH}
ARG GIT_SHA
ENV GIT_SHA ${GIT_SHA}
