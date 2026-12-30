FROM golang:1.25-bookworm AS build
WORKDIR /src
COPY chaincode/blockrelief/go.mod chaincode/blockrelief/go.sum chaincode/blockrelief/blockrelief_v2.go ./chaincode/blockrelief/
COPY frontend/bangladesh-boundary.geojson ./frontend/
COPY demo ./demo
RUN sh demo/stage.sh /sandbox
WORKDIR /sandbox
ENV CGO_ENABLED=0
RUN go test -mod=readonly ./... && go build -mod=readonly -trimpath -ldflags="-s -w" -o /server .

FROM scratch
WORKDIR /app
COPY --from=build /server ./server
COPY --from=build /sandbox/web ./web
USER 65532:65532
EXPOSE 10000
ENTRYPOINT ["/app/server"]
