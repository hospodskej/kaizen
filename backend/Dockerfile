# Backend image: builds the web app and the Go server, then copies only the results into
# a tiny final image. Build from the repository root (it needs web/ and backend/):
#   docker build -f backend/Dockerfile -t kaizen-backend .
#
# Each FROM starts a *stage*. Only the last stage ships; the build tools stay behind.

# --- Stage 1: build the Svelte web app into static files ---------------------------------
FROM node:22.23.5-alpine AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# --- Stage 2: compile the Go server into one static binary -------------------------------
FROM golang:1.27.4-alpine AS backend
WORKDIR /src/backend
COPY backend/go.mod ./
RUN go mod download
COPY backend/ ./
ARG VERSION=dev
# CGO_ENABLED=0 makes a fully static binary that runs without any system libraries.
RUN CGO_ENABLED=0 go build -trimpath \
    -ldflags "-s -w -X github.com/hospodskej/kaizen/backend/internal/version.Version=${VERSION}" \
    -o /out/kaizen-backend ./cmd/kaizen-backend
# An empty folder for the planner's data. The final image has no shell to create it, so
# it's made here and copied over below, owned by the image's unprivileged user.
RUN mkdir -p /out/data

# --- Stage 3: the final image: just the binary and the web files -------------------------
# distroless has no shell or package manager: less to attack. "nonroot" runs as a normal user.
FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=backend /out/kaizen-backend /kaizen-backend
COPY --from=web /src/web/dist /web
# --chown: owned by "nonroot" (user 65532). A Docker volume mounted on /data starts as a
# copy of this folder, ownership included, so the server can write its data there.
COPY --from=backend --chown=nonroot:nonroot /out/data /data
ENV KAIZEN_ADDR=0.0.0.0:8080 \
    KAIZEN_WEB_DIR=/web \
    KAIZEN_ML_URL=http://ml:8001 \
    KAIZEN_DATA_DIR=/data
EXPOSE 8080
ENTRYPOINT ["/kaizen-backend"]
