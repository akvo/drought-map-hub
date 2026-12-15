"use client";

import React, { useState, useCallback, useEffect, useMemo } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  GeoJSON,
  TileLayer,
  useMap,
  Rectangle,
  Tooltip,
  Marker,
} from "react-leaflet";
import { Button, Form, Space, InputNumber, Divider, Flex } from "antd";
import { useAppContext, useAppDispatch } from "@/context/AppContextProvider";
import { indexedDBStorage, setupApiFormData } from "@/lib";
import {
  calculateBoundingBox,
  toLeafletBounds,
  unwrapAntimeridian,
} from "@/lib/geo";
import DynamicMap from "@/components/Map/DynamicMap";

const { useForm } = Form;

const BoundingBoxLayer = ({
  boundingBox,
  onBoundingBoxChange,
  isEditable = false,
}) => {
  if (!boundingBox) {
    return null;
  }

  // Convert bounding box [west, south, east, north] to Leaflet bounds.
  // Antimeridian-aware: a crossing box (west > east) is unwrapped past 180°.
  const bounds = toLeafletBounds(boundingBox);

  const tooltipContent = `
    North: ${boundingBox[3].toFixed(6)}°
    South: ${boundingBox[1].toFixed(6)}°
    East: ${boundingBox[2].toFixed(6)}°
    West: ${boundingBox[0].toFixed(6)}°
  `;

  return (
    <>
      <Rectangle
        bounds={bounds}
        pathOptions={{
          fillColor: isEditable ? "#ff0000" : "#ff7800", // Red when editable, orange when not
          fillOpacity: 0.1,
          color: isEditable ? "#ff0000" : "#ff7800",
          weight: 2,
          dashArray: isEditable ? "5, 5" : "10, 10", // Different dash pattern when editable
        }}
      >
        <Tooltip permanent={false} direction="top">
          <div style={{ whiteSpace: "pre-line", minWidth: "200px" }}>
            {isEditable ? (
              <>
                <h5>
                  <i>Drag corners to resize bounding box.</i>
                </h5>
              </>
            ) : (
              <>
                <strong>Bounding Box:</strong>
                {tooltipContent}
              </>
            )}
          </div>
        </Tooltip>
      </Rectangle>

      {/* Editable corner markers */}
      {isEditable && onBoundingBoxChange && (
        <EditableCorners
          boundingBox={boundingBox}
          onBoundingBoxChange={onBoundingBoxChange}
        />
      )}
    </>
  );
};

const EditableCorners = ({ boundingBox, onBoundingBoxChange }) => {
  const map = useMap();

  const createDivIcon = useCallback(() => {
    if (map && map.L) {
      return map.L.divIcon({
        className: "corner-marker",
        html: '<div style="width: 12px; height: 12px; background: #ff0000; border: 3px solid white; border-radius: 50%; cursor: move; box-shadow: 0 2px 4px rgba(0,0,0,0.3);"></div>',
        iconSize: [18, 18],
        iconAnchor: [9, 9],
      });
    } else if (typeof window !== "undefined" && window.L) {
      return window.L.divIcon({
        className: "corner-marker",
        html: '<div style="width: 12px; height: 12px; background: #ff0000; border: 3px solid white; border-radius: 50%; cursor: move; box-shadow: 0 2px 4px rgba(0,0,0,0.3);"></div>',
        iconSize: [18, 18],
        iconAnchor: [9, 9],
      });
    }
    return null;
  }, [map]);

  const handleCornerDrag = useCallback(
    (corner, newPosition) => {
      const [west, south, east, north] = boundingBox;
      let newBoundingBox;

      switch (corner) {
        case "nw": // Northwest corner
          newBoundingBox = [newPosition.lng, south, east, newPosition.lat];
          break;
        case "ne": // Northeast corner
          newBoundingBox = [west, south, newPosition.lng, newPosition.lat];
          break;
        case "sw": // Southwest corner
          newBoundingBox = [newPosition.lng, newPosition.lat, east, north];
          break;
        case "se": // Southeast corner
          newBoundingBox = [west, newPosition.lat, newPosition.lng, north];
          break;
        default:
          return;
      }

      // Ensure bounds are valid (west < east, south < north)
      const validBounds = [
        Math.min(newBoundingBox[0], newBoundingBox[2]), // west
        Math.min(newBoundingBox[1], newBoundingBox[3]), // south
        Math.max(newBoundingBox[0], newBoundingBox[2]), // east
        Math.max(newBoundingBox[1], newBoundingBox[3]), // north
      ];

      onBoundingBoxChange(validBounds);
    },
    [boundingBox, onBoundingBoxChange],
  );

  // EditableCorners only renders for non-crossing boxes (edit is disabled when
  // the box straddles the antimeridian), so west < east always holds here.
  const [west, south, east, north] = boundingBox;
  const icon = createDivIcon();

  if (!icon) return null;

  return (
    <>
      {/* Northwest corner */}
      <Marker
        position={[north, west]}
        icon={icon}
        draggable={true}
        eventHandlers={{
          dragend: (e) => {
            const newPos = e.target.getLatLng();
            handleCornerDrag("nw", newPos);
          },
        }}
      />

      {/* Northeast corner */}
      <Marker
        position={[north, east]}
        icon={icon}
        draggable={true}
        eventHandlers={{
          dragend: (e) => {
            const newPos = e.target.getLatLng();
            handleCornerDrag("ne", newPos);
          },
        }}
      />

      {/* Southwest corner */}
      <Marker
        position={[south, west]}
        icon={icon}
        draggable={true}
        eventHandlers={{
          dragend: (e) => {
            const newPos = e.target.getLatLng();
            handleCornerDrag("sw", newPos);
          },
        }}
      />

      {/* Southeast corner */}
      <Marker
        position={[south, east]}
        icon={icon}
        draggable={true}
        eventHandlers={{
          dragend: (e) => {
            const newPos = e.target.getLatLng();
            handleCornerDrag("se", newPos);
          },
        }}
      />
    </>
  );
};

const MapController = ({ boundingBox, triggerZoom }) => {
  const map = useMap();

  useEffect(() => {
    if (!boundingBox || !map || triggerZoom === 0) {
      return;
    }

    const timeoutId = setTimeout(() => {
      try {
        map.fitBounds(
          toLeafletBounds(boundingBox), // antimeridian-aware [lat, lng] bounds
          {
            padding: [20, 20], // Add some padding around the bounds
            maxZoom: 10, // Prevent zooming too far in
          },
        );

        // Invalidate size to ensure proper rendering
        map.invalidateSize();
      } catch (error) {
        console.error("Error fitting bounds:", error);
      }
    }, 200); // Increased delay to ensure map is ready

    return () => clearTimeout(timeoutId);
  }, [map, boundingBox, triggerZoom]);

  return null; // This component doesn't render anything
};

const Step2Page = () => {
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [boundingBox, setBoundingBox] = useState(null);
  const [triggerZoom, setTriggerZoom] = useState(0); // Use a counter instead of boolean
  const [showBoundingBox, setShowBoundingBox] = useState(true); // Show bounding box by default
  const [isEditingBounds, setIsEditingBounds] = useState(false); // Edit mode for bounding box
  const { setupGeoData: geoData } = useAppContext();
  // Display-only copy: unwrap antimeridian-crossing geometry (e.g. Fiji's
  // -179° islands -> 181°) so the polygons sit inside the unwrapped viewport.
  // Deep-clone first — unwrapAntimeridian mutates in place, and the form bounds
  // are computed from the original (wrapped) coordinates.
  const displayGeoData = useMemo(
    () =>
      geoData
        ? unwrapAntimeridian(JSON.parse(JSON.stringify(geoData)))
        : geoData,
    [geoData],
  );
  const appDispatch = useAppDispatch();

  const [form] = useForm();
  const router = useRouter();

  // Function to manually trigger zoom
  const handleManualZoom = useCallback(() => {
    setTriggerZoom((prev) => prev + 1); // Increment to trigger new zoom
  }, []);

  // Handle bounding box changes from the editable rectangle
  const handleBoundingBoxChange = useCallback(
    (newBoundingBox) => {
      setBoundingBox(newBoundingBox);

      // Update form fields with new values
      form.setFieldsValue({
        s_lat: newBoundingBox[1],
        w_lon: newBoundingBox[0],
        n_lat: newBoundingBox[3],
        e_lon: newBoundingBox[2],
      });
    },
    [form],
  );

  // Handle form field changes to update bounding box
  const handleFormChange = useCallback(
    (changedFields, allFields) => {
      const values = form.getFieldsValue();
      if (values.s_lat && values.w_lon && values.n_lat && values.e_lon) {
        const newBoundingBox = [
          values.w_lon, // west
          values.s_lat, // south
          values.e_lon, // east
          values.n_lat, // north
        ];
        setBoundingBox(newBoundingBox);
      }
    },
    [form],
  );

  const handleOnFinish = async (values) => {
    setSubmitting(true);
    try {
      const formData = new FormData();
      formData.append("s_lat", values.s_lat);
      formData.append("w_lon", values.w_lon);
      formData.append("n_lat", values.n_lat);
      formData.append("e_lon", values.e_lon);
      await setupApiFormData("POST", "/bbox-setup", formData);
      router.push("/setup/step-3");
    } catch (error) {
      console.error("Error submitting form:", error);
    } finally {
      setSubmitting(false);
    }
  };

  const loadMap = useCallback(async () => {
    if (!loading) {
      return;
    }
    let geoDataToUse = geoData;
    // Load the map with the GeoDataLayer
    const db = await indexedDBStorage.dbPromise();
    if (db) {
      const geoStorage = await indexedDBStorage.get(db, "APP_GEOJSON");
      if (!geoData && geoStorage) {
        appDispatch({ type: "SET_SETUP_GEODATA", payload: geoStorage });
        geoDataToUse = geoStorage;
      }
      if (!geoDataToUse) {
        console.warn("No geo data available to calculate bounding box");
        setLoading(false);
        router.push("/setup/step-1");
        return;
      }
    }
    try {
      const bbox = calculateBoundingBox(geoDataToUse);
      if (!bbox) {
        console.warn("No coordinates in geo data to calculate bounding box");
        setLoading(false);
        return;
      }
      setBoundingBox(bbox);

      // Pre-fill the form fields with the bounding box values
      form.setFieldsValue({
        s_lat: bbox[1],
        w_lon: bbox[0],
        n_lat: bbox[3],
        e_lon: bbox[2],
      });

      setLoading(false);
    } catch (error) {
      console.error("Error calculating bounding box:", error);
      setLoading(false);
    }
  }, [geoData, appDispatch, form, loading, router]);

  useEffect(() => {
    loadMap();
  }, [loadMap]);

  // Trigger zoom when data is loaded (only once)
  useEffect(() => {
    if (!loading && boundingBox && triggerZoom === 0) {
      setTriggerZoom(1); // Trigger initial zoom
    }
  }, [loading, boundingBox, triggerZoom]);

  // A box that straddles the antimeridian (east < west). Corner-dragging can't
  // cross the dateline, so for these the map pans instead and bounds are edited
  // via the numeric fields below.
  const isCrossing = Boolean(boundingBox && boundingBox[2] < boundingBox[0]);

  return (
    <div>
      <div className="w-full flex flex-col items-center mb-4">
        <p className="w-full max-w-3xl text-center text-md">
          Precisely define the geographic scope for drought analytics. This
          ensures your <strong>CDI (Composite Drought Index) generation</strong>{" "}
          runs accurately across your region of interest.
        </p>
      </div>
      {isEditingBounds && (
        <div className="mb-2 p-3 bg-yellow-50 border border-yellow-200 rounded">
          <strong>Edit Mode:</strong> Drag the red corner markers to resize the
          bounding box. The form fields will update automatically.
        </div>
      )}

      {/* Map controls */}
      {!loading && boundingBox && (
        <div className="mb-4">
          <Space>
            <Button
              type="default"
              onClick={handleManualZoom}
              disabled={!boundingBox}
            >
              Zoom to Area
            </Button>
            <Button
              type={showBoundingBox ? "primary" : "default"}
              onClick={() => setShowBoundingBox(!showBoundingBox)}
            >
              {showBoundingBox ? "Hide" : "Show"} Bounding Box
            </Button>
            <Button
              type={isEditingBounds ? "primary" : "default"}
              onClick={() => setIsEditingBounds(!isEditingBounds)}
              disabled={!showBoundingBox || isCrossing}
              title={
                isCrossing
                  ? "This area crosses the antimeridian — pan the map to inspect it and edit the bounds in the fields below."
                  : undefined
              }
            >
              {isEditingBounds ? "Stop Editing" : "Edit Bounds"}
            </Button>
          </Space>
        </div>
      )}

      {!loading && (
        <div
          style={{ height: `calc(100vh - 320px)` }}
          role="figure"
          className="w-full mb-4"
        >
          <DynamicMap
            zoom={4}
            minZoom={3}
            scrollWheelZoom={false}
            center={[0, 0]}
            boundingBox={boundingBox}
            dragging={isCrossing}
          >
            {() => (
              <>
                <TileLayer
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                <GeoJSON
                  key="geodata"
                  data={displayGeoData}
                  style={{
                    weight: 2,
                    color: "#3388ff",
                    fillOpacity: 0.2,
                    fillColor: "#3388ff",
                  }}
                />
                {showBoundingBox && (
                  <BoundingBoxLayer
                    boundingBox={boundingBox}
                    onBoundingBoxChange={handleBoundingBoxChange}
                    isEditable={isEditingBounds && !isCrossing}
                  />
                )}
                <MapController
                  boundingBox={boundingBox}
                  triggerZoom={triggerZoom}
                />
              </>
            )}
          </DynamicMap>
        </div>
      )}
      <Form
        form={form}
        onFinish={handleOnFinish}
        onFieldsChange={handleFormChange}
      >
        <Space className="mb-4">
          <Form.Item
            label="South Latitude"
            name="s_lat"
            rules={[
              { required: true, message: "South latitude is required" },
              {
                type: "number",
                min: -90,
                max: 90,
                message: "Must be between -90 and 90",
              },
            ]}
          >
            <InputNumber
              step={0.000001}
              precision={6}
              style={{ width: "150px" }}
            />
          </Form.Item>
          <Form.Item
            label="West Longitude"
            name="w_lon"
            rules={[
              { required: true, message: "West longitude is required" },
              {
                type: "number",
                min: -180,
                max: 180,
                message: "Must be between -180 and 180",
              },
            ]}
          >
            <InputNumber
              step={0.000001}
              precision={6}
              style={{ width: "150px" }}
            />
          </Form.Item>
        </Space>
        <br />
        <Space>
          <Form.Item
            label="North Latitude"
            name="n_lat"
            rules={[
              { required: true, message: "North latitude is required" },
              {
                type: "number",
                min: -90,
                max: 90,
                message: "Must be between -90 and 90",
              },
            ]}
          >
            <InputNumber
              step={0.000001}
              precision={6}
              style={{ width: "150px" }}
            />
          </Form.Item>
          <Form.Item
            label="East Longitude"
            name="e_lon"
            rules={[
              { required: true, message: "East longitude is required" },
              {
                type: "number",
                min: -180,
                max: 180,
                message: "Must be between -180 and 180",
              },
            ]}
          >
            <InputNumber
              step={0.000001}
              precision={6}
              style={{ width: "150px" }}
            />
          </Form.Item>
        </Space>
        <Divider />
        <Flex align="center" justify="space-between" className="w-full">
          <Link href="/setup/step-1">
            <Button type="default">Previous</Button>
          </Link>
          <Button type="primary" htmlType="submit" loading={submitting}>
            Next
          </Button>
        </Flex>
      </Form>
    </div>
  );
};

export default Step2Page;
