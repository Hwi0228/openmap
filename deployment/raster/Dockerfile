FROM maptiler/tileserver-gl:latest

# TileServer GL renders the OpenMap MapLibre style into PNG tiles.
RUN mkdir -p /data/fonts /data/sprites /data/styles /data/data
COPY config.json /data/config.json

EXPOSE 8080

CMD ["--bind", "0.0.0.0", "--port", "8080", "--config", "/data/config.json", "--fetch-timeout", "30000"]
