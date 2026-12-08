import { useEffect, useRef, useState } from "react";
import maplibregl, { type Map as MapLibreMap } from "maplibre-gl";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");

export default function App() {
  const mapElement = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const [apiState, setApiState] = useState<"checking" | "online" | "offline">("checking");

  useEffect(() => {
    fetch(`${API_BASE}/api/health`)
      .then((response) => {
        if (!response.ok) throw new Error("API unavailable");
        setApiState("online");
      })
      .catch(() => setApiState("offline"));
  }, []);

  useEffect(() => {
    if (!mapElement.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: mapElement.current,
      style: {
        version: 8,
        sources: {
          "osm-raster": {
            type: "raster",
            tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            tileSize: 256,
            maxzoom: 19,
            attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap contributors</a>',
          },
        },
        layers: [
          {
            id: "osm-raster",
            type: "raster",
            source: "osm-raster",
            minzoom: 0,
            maxzoom: 19,
          },
        ],
      },
      center: [0, 20],
      zoom: 2,
      minZoom: 1,
      maxZoom: 19,
      attributionControl: { compact: true },
    });

    map.addControl(new maplibregl.NavigationControl(), "bottom-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  return (
    <main className="app-shell">
      <header className="topbar">
        <a className="brand" href="/openmap/" aria-label="OpenMap home">
          <span className="brand-mark">O</span>
          <span>OpenMap</span>
        </a>
        <div className="topbar-meta">
          <span className={`status-dot ${apiState}`} />
          <span>API {apiState === "checking" ? "확인 중" : apiState === "online" ? "연결됨" : "연결 안 됨"}</span>
        </div>
      </header>

      <section className="workspace">
        <aside className="sidebar">
          <div>
            <p className="eyebrow">OPENSTREETMAP-BASED MAPPING</p>
            <h1>하나의 세계,<br />함께 만드는 지도</h1>
            <p className="intro">
              OpenStreetMap의 지도 편집 생태계를 기반으로 국가와 도시, 도로와 철도를 함께 설계하는 프로젝트.
            </p>
          </div>
          <div className="sidebar-divider" />
          <div className="tool-section">
            <p className="section-label">지도 도구</p>
            <div className="tool-button active">
              <span>⌖</span> 지도 탐색
            </div>
            <a className="tool-button editor-link" href="https://github.com/openstreetmap/iD" target="_blank" rel="noreferrer">
              <span>↗</span> iD 편집기 소스
            </a>
            <p className="hint">OpenMap 전용 API 연결 전까지 편집 기능은 비활성화돼.</p>
          </div>
          <div className="sidebar-footer">
            <span className="footer-label">MAP DATA</span>
            <strong>OpenStreetMap 타일 배경</strong>
            <span className="version">OpenMap 자체 객체 데이터는 아직 비어 있음</span>
          </div>
        </aside>
        <section className="map-panel" aria-label="OpenStreetMap-based map viewer">
          <div className="map-toolbar">
            <span className="map-title">세계 지도</span>
            <span className="map-coordinates">OSM · EPSG:3857</span>
          </div>
          <div ref={mapElement} className="map-canvas" />
          <div className="map-empty">
            <strong>OpenMap 객체 데이터는 아직 없어.</strong>
            <span>배경은 OpenStreetMap 타일을 표시하고 있어.</span>
          </div>
        </section>
      </section>
    </main>
  );
}
