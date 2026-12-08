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
        sources: {},
        layers: [
          {
            id: "background",
            type: "background",
            paint: { "background-color": "#e8edf0" },
          },
        ],
      },
      center: [0, 0],
      zoom: 2,
      minZoom: 0,
      maxZoom: 20,
      attributionControl: false,
    });

    map.addControl(new maplibregl.NavigationControl(), "bottom-right");
    map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-left");

    map.on("load", () => {
      map.addSource("openmap", {
        type: "vector",
        tiles: [`${API_BASE}/api/v1/tiles/{z}/{x}/{y}.mvt`],
        minzoom: 0,
        maxzoom: 22,
      });
      map.addLayer({
        id: "ways",
        type: "line",
        source: "openmap",
        "source-layer": "ways",
        paint: {
          "line-color": "#526d82",
          "line-width": ["interpolate", ["linear"], ["zoom"], 3, 1, 12, 3, 18, 7],
        },
      });
      map.addLayer({
        id: "nodes",
        type: "circle",
        source: "openmap",
        "source-layer": "nodes",
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 3, 2, 12, 4, 18, 7],
          "circle-color": "#e08a45",
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 1,
        },
      });
    });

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
            <p className="eyebrow">FICTIONAL WORLD PROJECT</p>
            <h1>하나의 세계,<br />함께 만드는 지도</h1>
            <p className="intro">
              국가와 도시, 도로와 철도, 행정구역을 직접 설계하는 공동 창작 지도 프로젝트.
            </p>
          </div>
          <div className="sidebar-divider" />
          <div className="tool-section">
            <p className="section-label">지도 편집</p>
            <button className="tool-button active" type="button" disabled>
              <span>⌖</span> 지도 탐색
            </button>
            <button className="tool-button" type="button" disabled>
              <span>＋</span> 객체 추가
            </button>
            <button className="tool-button" type="button" disabled>
              <span>◇</span> 영역 생성
            </button>
            <p className="hint">편집 도구는 다음 개발 단계에서 활성화돼.</p>
          </div>
          <div className="sidebar-footer">
            <span className="footer-label">PROJECT STATUS</span>
            <strong>초기 기반 구성 중</strong>
            <span className="version">OpenMap 0.1.0</span>
          </div>
        </aside>
        <section className="map-panel" aria-label="Fictional world map">
          <div className="map-toolbar">
            <span className="map-title">세계 지도</span>
            <span className="map-coordinates">EPSG:3857 · Web Mercator</span>
          </div>
          <div ref={mapElement} className="map-canvas" />
          <div className="map-empty">
            <strong>아직 등록된 지도 객체가 없어.</strong>
            <span>첫 번째 지형과 도로를 추가할 준비가 됐어.</span>
          </div>
        </section>
      </section>
    </main>
  );
}
