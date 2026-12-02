#!/usr/bin/env python3
"""Build the standalone speed-camera map from the decoded Taiwan CSV."""

import argparse
import csv
import json
from pathlib import Path
from stat import S_IMODE
from tempfile import NamedTemporaryFile


DIRECTORY = Path(__file__).resolve().parent
DEFAULT_SOURCE = DIRECTORY / "Speedcam_Data_TWN_taiwan.csv"
MAP_FILENAME = "Speedcam_Data_TWN_map.html"
REQUIRED_FIELDS = {"latitude", "longitude", "value_16"}

MAP_TEMPLATE = r'''<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>台灣測速照相地圖</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/maplibre-gl@5.6.2/dist/maplibre-gl.css">
  <script src="https://cdn.jsdelivr.net/npm/maplibre-gl@5.6.2/dist/maplibre-gl.js"></script>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      height: 100vh;
      height: 100dvh;
      display: grid;
      grid-template-rows: auto minmax(0, 1fr);
      background: #f8faf9;
      color: #16302c;
      font: 15px/1.55 system-ui, "Noto Sans TC", sans-serif;
    }
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 2px 22px;
      padding: 10px clamp(12px, 3vw, 26px);
      border-bottom: 1px solid #dce8e3;
    }
    h1 { font-size: 21px; letter-spacing: .03em; margin: 0; }
    header p { font-size: 13px; margin: 0; color: #49645e; }
    .place-search {
      position: relative;
      z-index: 2;
      flex: 1 1 290px;
      max-width: 440px;
      margin: 5px 0;
    }
    .search-controls { display: flex; gap: 6px; }
    .search-controls input {
      flex: 1;
      min-width: 0;
      padding: 7px 10px;
      border: 1px solid #adc6bf;
      border-radius: 6px;
      background: #fff;
      color: inherit;
      font: inherit;
      font-size: 16px;
    }
    .search-controls button {
      padding: 7px 13px;
      border: 0;
      border-radius: 6px;
      background: #106855;
      color: #fff;
      font: inherit;
      cursor: pointer;
    }
    .search-controls button:disabled { opacity: .65; cursor: wait; }
    .search-panel {
      position: absolute;
      inset: calc(100% + 5px) 0 auto;
      max-height: min(50vh, 24rem);
      overflow-y: auto;
      border: 1px solid #dce8e3;
      border-radius: 6px;
      background: #fff;
      box-shadow: 0 4px 12px #16302c1a;
    }
    .search-panel p { padding: 8px 11px; }
    #search-results { list-style: none; margin: 0; padding: 0; }
    #search-results button {
      width: 100%;
      padding: 8px 11px;
      border: 0;
      border-top: 1px solid #dce8e3;
      background: transparent;
      color: inherit;
      text-align: start;
      font: inherit;
      cursor: pointer;
    }
    #search-results button:hover, #search-results button:focus-visible { background: #e8f4ef; }
    #search-results strong, #search-results small { display: block; }
    #search-results small { color: #49645e; }
    main { position: relative; isolation: isolate; }
    #map { position: absolute; inset: 0; background: #e1eef3; }
    #status {
      position: absolute;
      inset: 14px auto auto 14px;
      max-width: calc(100% - 70px);
      margin: 0;
      padding: 6px 11px;
      background: #fff;
      border-radius: 4px;
    }
    .maplibregl-popup-content { min-width: 210px; padding: 15px 22px 13px 15px; }
    .maplibregl-popup-content h2 { font-size: 15px; margin: 0; }
    .maplibregl-popup-content p { margin: 4px 0; }
    .maplibregl-popup-content a { color: #135d50; }
    .maplibregl-popup-close-button { width: 24px; height: 24px; font-size: 18px; }
    @media (pointer: coarse) {
      .maplibregl-ctrl-group button { width: 44px; height: 44px; }
      .search-controls input, .search-controls button { min-height: 44px; }
    }
  </style>
</head>
<body>
  <header>
    <h1>台灣測速照相地圖</h1>
    <form id="place-search" class="place-search" role="search" aria-label="地點搜尋">
      <div class="search-controls">
        <input id="search-query" type="search" aria-label="搜尋地區或道路" placeholder="搜尋地區或道路" maxlength="100" required disabled>
        <button id="search-submit" type="submit" disabled>搜尋</button>
      </div>
      <div id="search-panel" class="search-panel" hidden>
        <p id="search-message" role="status"></p>
        <ul id="search-results" aria-label="地點搜尋結果"></ul>
      </div>
    </form>
    <p id="counts"></p>
  </header>
  <main>
    <div id="map" role="region" aria-label="台灣測速照相點位互動地圖"></div>
    <p id="status" role="status">正在載入 OpenStreetMap 底圖…</p>
  </main>
  <script id="camera-data" type="application/json">
__CAMERA_DATA__
  </script>
  <script>
    const rows = JSON.parse(document.getElementById("camera-data").textContent);
    const formatCount = new Intl.NumberFormat("zh-TW");
    const total = rows.reduce((sum, [, , speeds]) => sum + speeds.length, 0);
    document.getElementById("counts").textContent =
      `${formatCount.format(rows.length)} 個座標 · ${formatCount.format(total)} 筆紀錄`;
    const status = document.getElementById("status");

    function setupSearch(map) {
      const form = document.getElementById("place-search");
      const input = document.getElementById("search-query");
      const submit = document.getElementById("search-submit");
      const panel = document.getElementById("search-panel");
      const message = document.getElementById("search-message");
      const results = document.getElementById("search-results");
      let marker;
      let request;

      input.disabled = false;
      submit.disabled = false;
      form.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !panel.hidden) {
          event.preventDefault();
          panel.hidden = true;
          input.focus();
        }
      });
      document.addEventListener("pointerdown", (event) => {
        if (!form.contains(event.target)) panel.hidden = true;
      });

      function showResults(features) {
        const labels = new Set();
        for (const {properties, geometry} of features) {
          if (geometry?.type !== "Point") continue;
          const {name, street, district, county, city, state, type, extent} = properties;
          const title = name || street || district || city || county;
          if (!title) continue;
          const context = [...new Set([city, county, state, district].filter(part => part && part !== title))].join(" · ");
          const label = context ? `${title}（${context}）` : title;
          if (labels.has(label)) continue;
          labels.add(label);

          const entry = document.createElement("li");
          const button = document.createElement("button");
          const heading = document.createElement("strong");
          button.type = "button";
          heading.textContent = title;
          button.append(heading);
          if (context) {
            const subtitle = document.createElement("small");
            subtitle.textContent = context;
            button.append(subtitle);
          }
          button.addEventListener("click", () => {
            const coordinates = geometry.coordinates;
            marker?.remove();
            marker = new maplibregl.Marker({color: "#3468ae"}).setLngLat(coordinates).addTo(map);
            marker.getElement().setAttribute("aria-label", label);
            const isArea = ["city", "county", "district", "locality", "state"].includes(type);
            if (isArea && extent?.length === 4 && extent.every(Number.isFinite)) {
              const [west, north, east, south] = extent;
              map.fitBounds([[west, Math.min(south, north)], [east, Math.max(south, north)]], {padding: 45, maxZoom: 14});
            } else {
              map.flyTo({center: coordinates, zoom: isArea ? 13 : 15.5});
            }
            input.value = title;
            panel.hidden = true;
            map.getCanvas().focus();
          });
          entry.append(button);
          results.append(entry);
          if (labels.size === 6) break;
        }
        message.textContent = labels.size
          ? `找到 ${labels.size} 個結果，請選擇地點。`
          : "找不到地點。可加上縣市、行政區或道路段名再搜尋。";
      }

      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const query = input.value.trim()
          .replace(/台(?=北|中|南|東|灣)/g, "臺")
          .replace(/^(.{2,3}?[市縣])(?=\S)/u, "$1 ");
        if (!query || request) return;
        panel.hidden = false;
        results.replaceChildren();
        message.textContent = "搜尋中…";
        submit.disabled = true;
        request = new AbortController();
        const timeout = setTimeout(() => request.abort(), 8000);
        try {
          const url = new URL("https://photon.komoot.io/api/");
          url.search = new URLSearchParams({q: query, countrycode: "TW", limit: 12});
          if (/(?:大道|路|街|巷|弄|[一二三四五六七八九十\d]+段)$/u.test(query)) {
            url.searchParams.set("layer", "street");
          }
          const response = await fetch(url, {signal: request.signal});
          if (!response.ok) throw new Error(`Search service response ${response.status}`);
          const {features} = await response.json();
          showResults(features);
        } catch {
          message.textContent = "搜尋服務暫時無法使用，請稍後再試。";
        } finally {
          clearTimeout(timeout);
          request = undefined;
          submit.disabled = false;
        }
      });
    }

    function showPoint(feature, map) {
      const {longitude, latitude} = feature.properties;
      const speeds = JSON.parse(feature.properties.speeds);
      const limits = [...new Set(speeds)].sort((a, b) => a - b);
      const content = document.createElement("div");
      const title = document.createElement("h2");
      title.textContent = "測速照相點位";
      const coords = document.createElement("p");
      const streetView = document.createElement("a");
      const lat = latitude.toFixed(6);
      const lon = longitude.toFixed(6);
      const streetViewUrl = new URL("https://www.google.com/maps/@");
      streetViewUrl.search = new URLSearchParams({api: "1", map_action: "pano", viewpoint: `${lat},${lon}`});
      streetView.href = streetViewUrl.href;
      streetView.target = "_blank";
      streetView.rel = "noopener";
      streetView.textContent = `${lat}°, ${lon}°`;
      streetView.title = "在 Google 街景中查看";
      streetView.setAttribute("aria-label", `${streetView.textContent}，在 Google 街景中查看`);
      coords.append(streetView);
      const detail = document.createElement("p");
      detail.textContent = `推定速限 ${limits.join(" / ")} km/h · ${speeds.length} 筆紀錄`;
      const link = document.createElement("a");
      link.href = `https://www.openstreetmap.org/?mlat=${latitude}&mlon=${longitude}#map=18/${latitude}/${longitude}`;
      link.target = "_blank";
      link.rel = "noopener";
      link.textContent = "在 OpenStreetMap 查看";
      content.append(title, coords, detail, link);

      new maplibregl.Popup().setLngLat([longitude, latitude]).setDOMContent(content).addTo(map);
    }

    function initializeMap() {
      const bounds = new maplibregl.LngLatBounds();
      const features = rows.map(([latitude, longitude, speeds]) => {
        const coordinates = [longitude, latitude];
        bounds.extend(coordinates);
        return {
          type: "Feature",
          geometry: {type: "Point", coordinates},
          properties: {latitude, longitude, speeds: JSON.stringify(speeds)}
        };
      });
      const map = new maplibregl.Map({
        container: "map",
        style: "https://tiles.openfreemap.org/styles/liberty",
        bounds,
        fitBoundsOptions: {padding: 44, maxZoom: 8},
        maxZoom: 20,
        renderWorldCopies: false,
        dragRotate: false,
        pitchWithRotate: false,
        locale: {
          "NavigationControl.ZoomIn": "放大",
          "NavigationControl.ZoomOut": "縮小"
        }
      });
      map.touchZoomRotate.disableRotation();
      map.addControl(new maplibregl.NavigationControl({showCompass: false}), "top-right");
      map.addControl(new maplibregl.ScaleControl({unit: "metric"}), "bottom-left");
      setupSearch(map);
      map.on("error", () => {
        if (!map.isStyleLoaded() && !map.getSource("cameras")) {
          status.textContent = "底圖載入失敗，請確認網路連線後重新整理。";
        }
      });

      map.on("style.load", () => {
        status.hidden = true;
        map.addSource("cameras", {
          type: "geojson",
          data: {type: "FeatureCollection", features},
          cluster: true,
          clusterMaxZoom: 14,
          clusterRadius: 44
        });
        map.addLayer({
          id: "camera-clusters",
          type: "circle",
          source: "cameras",
          filter: ["has", "point_count"],
          paint: {
            "circle-color": ["step", ["get", "point_count"], "#167b68", 50, "#106855", 200, "#104b40"],
            "circle-radius": ["step", ["get", "point_count"], 14, 50, 18, 200, 22],
            "circle-stroke-color": "#fff",
            "circle-stroke-width": 2
          }
        });
        map.addLayer({
          id: "camera-counts",
          type: "symbol",
          source: "cameras",
          filter: ["has", "point_count"],
          layout: {
            "text-field": ["get", "point_count_abbreviated"],
            "text-font": ["Noto Sans Regular"],
            "text-size": 12,
            "text-allow-overlap": true
          },
          paint: {"text-color": "#fff"}
        });
        map.addLayer({
          id: "camera-points",
          type: "circle",
          source: "cameras",
          filter: ["!", ["has", "point_count"]],
          paint: {
            "circle-color": "#bc5425",
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 7, 4, 16, 7],
            "circle-stroke-color": "#fff",
            "circle-stroke-width": 1.5
          }
        });
        for (const id of ["camera-clusters", "camera-points"]) {
          map.on("mouseenter", id, () => { map.getCanvas().style.cursor = "pointer"; });
          map.on("mouseleave", id, () => { map.getCanvas().style.cursor = ""; });
        }
        map.on("click", "camera-clusters", async ({features: [cluster]}) => {
          const zoom = await map.getSource("cameras").getClusterExpansionZoom(cluster.properties.cluster_id);
          map.easeTo({center: cluster.geometry.coordinates, zoom: Math.max(zoom, map.getZoom() + 1)});
        });
        map.on("click", "camera-points", ({features: [point]}) => showPoint(point, map));
      });
    }

    try {
      initializeMap();
    } catch (error) {
      status.textContent = "地圖無法載入，請確認網路連線，並使用支援 WebGL 的瀏覽器。";
      console.error(error);
    }
  </script>
</body>
</html>
'''


def load_points(source):
    """Group identical coordinates, preserving one speed value per CSV record."""
    points = {}
    with source.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        missing = REQUIRED_FIELDS.difference(reader.fieldnames or ())
        if missing:
            raise ValueError(f"Missing CSV columns: {', '.join(sorted(missing))}")

        for row in reader:
            try:
                latitude = float(row["latitude"])
                longitude = float(row["longitude"])
                speed = int(row["value_16"])
                if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                    raise ValueError("Coordinates are outside the valid range")
                if not 0 <= speed <= 255:
                    raise ValueError("value_16 must be an unsigned byte")
            except (TypeError, ValueError) as error:
                raise ValueError(f"CSV line {reader.line_num}: {error}") from error
            points.setdefault((latitude, longitude), []).append(speed)

    if not points:
        raise ValueError("The CSV has no point records")
    return points


def write_map(output, points):
    data = [[latitude, longitude, speeds] for (latitude, longitude), speeds in points.items()]
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
    html = MAP_TEMPLATE.replace("__CAMERA_DATA__", payload, 1)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", dir=output.parent, delete=False
    ) as handle:
        temporary_path = Path(handle.name)
        try:
            handle.write(html)
            handle.close()
            if output.exists():
                temporary_path.chmod(S_IMODE(output.stat().st_mode))
            temporary_path.replace(output)
        finally:
            temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", default=DEFAULT_SOURCE)
    parser.add_argument("-o", "--output", type=Path, help="Output HTML path")
    args = parser.parse_args()
    output = args.output or args.source.with_name(MAP_FILENAME)

    try:
        if output.resolve() == args.source.resolve():
            raise ValueError("The output path must differ from the input CSV")
        points = load_points(args.source)
        write_map(output, points)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))

    records = sum(len(speeds) for speeds in points.values())
    print(f"{output} ({len(points):,} locations, {records:,} records)")


if __name__ == "__main__":
    main()
