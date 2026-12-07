import { useEffect } from "react";
import Leaflet from "leaflet";
import * as ReactLeaflet from "react-leaflet";
import "leaflet/dist/leaflet.css";

import styles from "./Map.module.scss";

const { MapContainer, useMap } = ReactLeaflet;

const PRINTING_CLASS = "printing";

const isPrinting = () =>
  typeof document !== "undefined" &&
  document.documentElement.classList.contains(PRINTING_CLASS);

const contentBounds = (map) => {
  let bounds = null;
  map.eachLayer((layer) => {
    if (typeof layer.getBounds !== "function") {
      return;
    }
    const b = layer.getBounds();
    if (!b?.isValid?.()) {
      return;
    }
    bounds = bounds ? bounds.extend(b) : Leaflet.latLngBounds(b);
  });
  return bounds;
};

// Keeps a map correctly sized inside flex/dashboard layouts (invalidateSize on
// resize), and re-fits each map to its content during a National Overview PDF
// export (INS-PDF-1 D-10): the print branch only fires while the document
// carries the `printing` class, which only the overview download button sets.
const ResizeHandler = () => {
  const map = useMap();

  useEffect(() => {
    let savedView = null;

    const invalidate = () => {
      map.invalidateSize();

      if (isPrinting()) {
        const bounds = contentBounds(map);
        if (bounds) {
          if (!savedView) {
            savedView = {
              center: map.getCenter(),
              zoom: map.getZoom(),
              zoomSnap: map.options.zoomSnap,
            };
          }
          map.options.zoomSnap = 0;
          map.fitBounds(bounds, { animate: false, padding: [12, 12] });
        }
        return;
      }

      if (savedView) {
        map.options.zoomSnap = savedView.zoomSnap;
        map.setView(savedView.center, savedView.zoom, { animate: false });
        savedView = null;
      }
    };

    invalidate();
    const observer = new ResizeObserver(invalidate);
    observer.observe(map.getContainer());
    return () => observer.disconnect();
  }, [map]);

  return null;
};

const Map = ({ children, className, width, height, ...rest }) => {
  let mapClassName = styles.map;

  if (className) {
    mapClassName = `${mapClassName} ${className}`;
  }

  useEffect(() => {
    (async function init() {
      delete Leaflet.Icon.Default.prototype._getIconUrl;
      Leaflet.Icon.Default.mergeOptions({
        iconRetinaUrl: "/leaflet/images/marker-icon-2x.png",
        iconUrl: "/leaflet/images/marker-icon.png",
        shadowUrl: "/leaflet/images/marker-shadow.png",
      });
    })();
  }, []);

  return (
    <MapContainer className={mapClassName} attributionControl={false} {...rest}>
      <ResizeHandler />
      {children(ReactLeaflet, Leaflet)}
    </MapContainer>
  );
};

export default Map;
