# Simulated IoT node (Lab4): the same aquazone_core logic as the ESP32 firmware.
# Build context: Lab4/firmware; the extra context "deploy" is Lab5/simulator.
FROM debian:bookworm-slim AS build
RUN apt-get update \
 && apt-get install -y --no-install-recommends g++ make \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY . .
RUN make clean && make test && make sim

FROM debian:bookworm-slim
RUN useradd --system --uid 10002 node && mkdir -p /var/lib/aquazone && chown node /var/lib/aquazone
COPY --from=build /src/build/aquazone-sim /usr/local/bin/aquazone-sim
COPY --from=deploy --chmod=755 entrypoint.sh /usr/local/bin/entrypoint.sh
USER node
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
