"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Form,
  Input,
  Button,
  Space,
  Upload,
  Checkbox,
  Select,
  Divider,
  Table,
  Radio,
  Flex,
  Typography,
} from "antd";
import { api, saveSetupConfig } from "@/lib/api";
import { indexedDBStorage, storage } from "@/lib";
import { calculateGeoJSONCenter, extractGeoJSONProperties } from "@/lib/geo";
import { useAppContext, useAppDispatch } from "@/context/AppContextProvider";
import { THEME_PRESETS, DEFAULT_THEME } from "@/static/config";

const { useForm } = Form;
const { Title } = Typography;

const Step1Page = () => {
  const [loading, setLoading] = useState(false);
  const [preloading, setPreloading] = useState(true);
  const [countries, setCountries] = useState([]);
  const [geoProperties, setGeoProperties] = useState([]);
  const [geoPropIsLoaded, setGeoPropIsLoaded] = useState(false);
  const [db, setDB] = useState(null);
  const [admNameSelection, setAdmNameSelection] = useState(null);
  // Optional: which GeoJSON property maps to Administration.region /.zone
  // (zone = agrological/climatic zone). Nullable, so no required rule.
  const [regionSelection, setRegionSelection] = useState(null);
  const [zoneSelection, setZoneSelection] = useState(null);
  const [mapCenter, setMapCenter] = useState(null);
  const [form] = useForm();
  const router = useRouter();

  const { setupGeoData } = useAppContext();
  const appDispatch = useAppDispatch();

  const onFinish = async (values) => {
    setLoading(true);
    try {
      // Process the form data to handle file uploads properly
      const formData = new FormData();
      // Handle simple fields
      if (values.name) {
        formData.append("name", values.name);
      }
      if (values.country) {
        formData.append("country", values.country);
      }
      // DIH-9: brand theme (stored by name). Module flags are not set here:
      // the single source is the backend env DIH_MODULES (DIH-2), surfaced
      // read-only via appConfig.modules.
      formData.append("theme", values.theme || DEFAULT_THEME.name);
      // DIH-6: the admin-unit noun (singular/plural) shown across the UI.
      formData.append(
        "admin_label",
        JSON.stringify({
          one: values.admin_label_one,
          many: values.admin_label_many,
        }),
      );
      // Handle file upload for geojson_file
      if (values.geojson_file && values.geojson_file?.[0]) {
        const file = values.geojson_file[0];
        if (file?.originFileObj) {
          formData.append("geojson_file", file.originFileObj);
        }
      }
      // Handle organizations array
      if (values.organizations && values.organizations.length > 0) {
        values.organizations.forEach((org, index) => {
          if (org.name)
            formData.append(`organizations[${index}][name]`, org.name);
          if (org.website)
            formData.append(`organizations[${index}][website]`, org.website);
          if (org.is_twg) {
            formData.append(`organizations[${index}][is_twg]`, "true");
          }
          if (org.is_collaborator) {
            formData.append(`organizations[${index}][is_collaborator]`, "true");
          }
          // DIH-9: exactly one host per instance (single-choice).
          if (values.host_index === index) {
            formData.append(`organizations[${index}][is_host]`, "true");
          }
          // Handle logo file. The Form.Item uses valuePropName="fileList", so
          // org.logo is the fileList ARRAY (like geojson_file above) — read
          // [0] directly. Reading org.logo.fileList was always undefined, so
          // the logo was silently never sent (saved as null).
          const logoFile = org.logo?.[0];
          if (logoFile?.originFileObj) {
            formData.append(
              `organizations[${index}][logo]`,
              logoFile.originFileObj,
            );
          }
        });
      }
      if (admNameSelection) {
        formData.append("map_name_key", admNameSelection);
      }
      if (regionSelection) {
        formData.append("region_key", regionSelection);
      }
      if (zoneSelection) {
        formData.append("zone_key", zoneSelection);
      }
      if (mapCenter) {
        formData.append("map_center", JSON.stringify(mapCenter));
      }
      // Create-or-update is decided server-side (saveSetupConfig): a stale
      // stored uuid 404s on PUT and is recovered with a POST there, where the
      // HTTP status is available (it does not survive the server-action
      // boundary back to this client component).
      const appStorage = storage.get("APP_CONFIG");
      const data = await saveSetupConfig(formData, appStorage?.uuid);
      // Store data into localStorage + context, then continue.
      storage.set("APP_CONFIG", data);
      appDispatch({
        type: "SET_APP_CONFIG",
        payload: data,
      });
      router.push("/setup/step-2");
    } catch (error) {
      console.error("Error:", error);
    } finally {
      setLoading(false);
    }
  };

  // DIH-9: antd Form.List renumbers positions on remove, but host_index holds
  // a fixed position. Re-point it so the host doesn't silently shift to another
  // org (or dangle) when the host or an earlier org is removed.
  const handleRemoveOrganization = (remove, name) => {
    const hostIndex = form.getFieldValue("host_index");
    if (hostIndex === name) {
      form.setFieldsValue({ host_index: 0 });
    } else if (typeof hostIndex === "number" && hostIndex > name) {
      form.setFieldsValue({ host_index: hostIndex - 1 });
    }
    remove(name);
  };

  const onFirstLoad = useCallback(async () => {
    if (!preloading) {
      return;
    }
    const appStorage = storage.get("APP_CONFIG");

    if (appStorage) {
      appDispatch({
        type: "SET_APP_CONFIG",
        payload: appStorage,
      });
      // If appStorage exists, set form values
      const hostIndex =
        appStorage.organizations?.findIndex((o) => o.is_host) ?? -1;
      form.setFieldsValue({
        name: appStorage.name || "",
        admin_label_one: appStorage.admin_label?.one || "",
        admin_label_many: appStorage.admin_label?.many || "",
        theme: appStorage.theme || DEFAULT_THEME.name,
        host_index: hostIndex >= 0 ? hostIndex : 0,
        // Note: File inputs cannot be set programmatically for security reasons
        organizations: appStorage.organizations?.map((org) => ({
          name: org.name || "",
          website: org.website || "",
          is_twg: org.is_twg || false,
          is_collaborator: org.is_collaborator || false,
        })) || [{}],
      });
    }

    const indexDB = await indexedDBStorage.dbPromise();
    if (indexDB) {
      setDB(indexDB);
      // Load existing GeoJSON data if available
      try {
        const geoStorage = await indexedDBStorage.get(indexDB, "APP_GEOJSON");
        if (geoStorage) {
          appDispatch({ type: "SET_SETUP_GEODATA", payload: geoStorage });
          // Recalculate center from stored GeoJSON
          const center = calculateGeoJSONCenter(geoStorage);
          if (center) {
            setMapCenter(center);
          }
        }
      } catch (error) {
        console.error("Error loading stored GeoJSON data:", error);
      }
    }
    setPreloading(false);
  }, [form, preloading, appDispatch]);

  const fetchCountries = useCallback(async () => {
    try {
      const _countries = await api("GET", "/countries");
      setCountries(_countries);
    } catch (error) {
      console.error("Error fetching countries:", error);
    }
  }, []);
  const onSetGeoProperties = useCallback(() => {
    if (setupGeoData && !geoPropIsLoaded) {
      const propArray = extractGeoJSONProperties(setupGeoData);
      if (propArray.length > 0) {
        setGeoProperties(propArray);
        setGeoPropIsLoaded(true);
      }
    }
  }, [setupGeoData, geoPropIsLoaded]);

  const getTransposedTableData = useCallback(() => {
    if (!geoProperties || geoProperties.length === 0) return [];

    // Create the transposed data structure
    const transposedData = [
      {
        key: "values",
        property: "Value",
        ...geoProperties.reduce((acc, prop, index) => {
          acc[`field_${index}`] = prop.value;
          return acc;
        }, {}),
      },
      {
        key: "adm_name",
        property: "Which is ADM Name?",
        ...geoProperties.reduce((acc, prop, index) => {
          acc[`field_${index}`] = (
            <Radio
              checked={admNameSelection === prop.name}
              onChange={() => setAdmNameSelection(prop.name)}
            />
          );
          return acc;
        }, {}),
      },
      {
        key: "region",
        property: "Which is Region? (optional)",
        ...geoProperties.reduce((acc, prop, index) => {
          acc[`field_${index}`] = (
            <Radio
              checked={regionSelection === prop.name}
              onChange={() => setRegionSelection(prop.name)}
            />
          );
          return acc;
        }, {}),
      },
      {
        key: "zone",
        property: "Which is Agrological Zone? (optional)",
        ...geoProperties.reduce((acc, prop, index) => {
          acc[`field_${index}`] = (
            <Radio
              checked={zoneSelection === prop.name}
              onChange={() => setZoneSelection(prop.name)}
            />
          );
          return acc;
        }, {}),
      },
    ];

    return transposedData;
  }, [geoProperties, admNameSelection, regionSelection, zoneSelection]);

  const getTransposedTableColumns = useCallback(() => {
    if (!geoProperties || geoProperties.length === 0) return [];

    const columns = [
      {
        title: "Property",
        dataIndex: "property",
        key: "property",
        fixed: "left",
        width: 150,
      },
    ];

    // Add columns for each field
    geoProperties.forEach((prop, index) => {
      columns.push({
        title: prop.name,
        dataIndex: `field_${index}`,
        key: `field_${index}`,
        align: "center",
      });
    });

    return columns;
  }, [geoProperties]);

  useEffect(() => {
    onSetGeoProperties();
  }, [onSetGeoProperties]);

  useEffect(() => {
    onFirstLoad();
  }, [onFirstLoad]);

  useEffect(() => {
    fetchCountries();
  }, [fetchCountries]);

  return (
    <div>
      <div className="w-full flex flex-col items-center mb-4">
        <p className="w-full max-w-3xl text-center text-md">
          Configure and customize your{" "}
          <strong>Advanced Drought Monitoring Platform</strong> — designed for
          real-time insights, early warning alerts, and data-driven decision
          making.
        </p>
      </div>
      <Form
        name="step1"
        layout="vertical"
        className="w-full flex flex-col items-center"
        onFinish={onFinish}
        form={form}
        initialValues={{
          organizations: [{}],
          theme: DEFAULT_THEME.name,
          host_index: 0,
        }}
      >
        <div className="w-full max-w-3xl mb-6">
          <Form.Item
            label="Application Name"
            name="name"
            help={
              "The public-facing name of your drought monitoring dashboard."
            }
            rules={[
              { required: true, message: "Please input the application name" },
            ]}
          >
            <Input placeholder="Application Name" />
          </Form.Item>
          <Form.Item
            label="Country"
            name="country"
            help="Select the primary country for your drought monitoring operations."
            rules={[{ required: true, message: "Please input the country" }]}
          >
            <Select placeholder="Select Country" showSearch>
              {countries?.map((country) => (
                <Select.Option key={country?.alpha_2} value={country?.name}>
                  {country?.name}
                </Select.Option>
              ))}
            </Select>
          </Form.Item>
          <Form.Item
            label="Administrative unit label (singular)"
            name="admin_label_one"
            help="The word for one administrative area, e.g. District, Constituency, Woreda."
            rules={[
              { required: true, message: "Please input the singular label" },
            ]}
          >
            <Input placeholder="e.g. District" />
          </Form.Item>
          <Form.Item
            label="Administrative unit label (plural)"
            name="admin_label_many"
            help="The plural form shown in lists and summaries, e.g. Districts, Constituencies."
            rules={[
              { required: true, message: "Please input the plural label" },
            ]}
          >
            <Input placeholder="e.g. Districts" />
          </Form.Item>
          <Form.Item
            label="Brand theme"
            name="theme"
            help="Pick a preset theme; each is tuned to stay readable."
          >
            <Radio.Group>
              <Space wrap>
                {THEME_PRESETS.map((t) => (
                  <Radio.Button
                    key={t.name}
                    value={t.name}
                    style={{ height: "auto" }}
                  >
                    <span className="inline-flex items-center gap-2 py-1">
                      <span
                        className="inline-block w-4 h-4 rounded-sm border border-neutral-300"
                        style={{ background: t.background }}
                      />
                      {t.name}
                    </span>
                  </Radio.Button>
                ))}
              </Space>
            </Radio.Group>
          </Form.Item>
          <Form.Item
            label="Country Boundary (GeoJSON)"
            name="geojson_file"
            valuePropName="fileList"
            help="Define your operational area by uploading your country’s geographic boundary."
            extra={
              <Space>
                <i>Don’t have GeoJSON?</i>
                <span>
                  Use{" "}
                  <a
                    href="https://gadm.org/download_country.html"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <strong>gadm.org</strong>
                  </a>{" "}
                  to get the GeoJSON for administration level-2.
                </span>
              </Space>
            }
            getValueFromEvent={(e) => (Array.isArray(e) ? e : e && e.fileList)}
            rules={[
              { required: true, message: "Please upload the country boundary" },
            ]}
          >
            <Upload.Dragger
              multiple={false}
              accept="application/geo+json,application/json,.geojson,.json"
              beforeUpload={(file) => {
                // Validate file type
                const isGeoJson =
                  file.type === "application/geo+json" ||
                  file.type === "application/json";
                if (!isGeoJson) {
                  form.setFields([
                    {
                      name: "geojson_file",
                      errors: ["You can only upload GeoJSON files"],
                    },
                  ]);
                  return Upload.LIST_IGNORE;
                }
                // Prevent automatic upload
                return false;
              }}
              onChange={(info) => {
                // Store GeoJSON content in localStorage for later use
                if (info.file) {
                  const file = info.file;
                  const reader = new FileReader();
                  reader.onload = (e) => {
                    try {
                      const geojsonContent = JSON.parse(e.target.result);

                      // Calculate the center of the GeoJSON
                      const center = calculateGeoJSONCenter(geojsonContent);
                      setMapCenter(center); // Update state

                      // Store in indexedDB
                      if (db) {
                        indexedDBStorage.set(db, "APP_GEOJSON", geojsonContent);
                        setGeoPropIsLoaded(false); // Reset to re-extract properties
                        // Reset radio selections when new file is uploaded
                        setAdmNameSelection(null);
                        setRegionSelection(null);
                        setZoneSelection(null);
                      }
                      // Set geoData in context
                      appDispatch({
                        type: "SET_SETUP_GEODATA",
                        payload: geojsonContent,
                      });
                    } catch (err) {
                      console.error("Error parsing GeoJSON file:", err);
                    }
                  };
                  reader.readAsText(file);
                }
              }}
              maxCount={1}
            >
              <p className="ant-upload-drag-icon">
                <span>📁</span>
              </p>
              <p className="ant-upload-text">
                Click or drag file to this area to upload
              </p>
              <p className="ant-upload-hint">
                Support for a single GeoJSON file.
              </p>
            </Upload.Dragger>
          </Form.Item>
          {geoProperties.length > 0 && (
            <div style={{ marginBottom: 24 }}>
              <h3>GeoJSON Properties Configuration</h3>
              <Table
                dataSource={getTransposedTableData()}
                columns={getTransposedTableColumns()}
                pagination={false}
                scroll={{ x: "max-content" }}
                bordered
                size="small"
              />
              {admNameSelection && (
                <div style={{ marginTop: 16 }}>
                  <p>
                    <strong>Selected ADM Name:</strong>{" "}
                    {admNameSelection || "None"}
                  </p>
                  {regionSelection && (
                    <p>
                      <strong>Selected Region:</strong> {regionSelection}
                    </p>
                  )}
                  {zoneSelection && (
                    <p>
                      <strong>Selected Agrological Zone:</strong>{" "}
                      {zoneSelection}
                    </p>
                  )}
                </div>
              )}
            </div>
          )}
          {mapCenter && (
            <div style={{ marginBottom: 24 }}>
              <h3>Map Center (Calculated from GeoJSON)</h3>
              <div className="p-3 bg-blue-50 border border-blue-200 rounded">
                <p>
                  <strong>Latitude:</strong> {mapCenter.lat.toFixed(6)}°
                </p>
                <p>
                  <strong>Longitude:</strong> {mapCenter.lng.toFixed(6)}°
                </p>
                <p className="text-sm text-gray-600 mt-2">
                  <em>
                    This center point is automatically calculated from your
                    uploaded GeoJSON boundary.
                  </em>
                </p>
              </div>
            </div>
          )}
        </div>
        <Divider>
          <Title level={4}>Organizations</Title>
        </Divider>
        <p className="text-sm">
          Personalize your platform with your organization’s logo (PNG
          recommended, max 1MB per file).
        </p>
        <Form.Item
          name="host_index"
          className="w-full max-w-3xl"
          help="Marks one organization as the host for this instance. (Host branding in the app header is applied in a later release.)"
        >
          <Radio.Group className="w-full">
            <Form.List name="organizations">
              {(fields, { add, remove }) => (
                <div className="w-full flex flex-col gap-4">
                  {fields.map(({ key, name, ...restField }) => (
                    // image upload input
                    <div key={key} className="p-4 border rounded-lg">
                      <Flex justify="space-between">
                        <Form.Item
                          {...restField}
                          label="Organization Logo"
                          name={[name, "logo"]}
                          valuePropName="fileList"
                          getValueFromEvent={(e) =>
                            Array.isArray(e) ? e : e && e.fileList
                          }
                          help="Upload the logo of the organization."
                          rules={[
                            { required: true, message: "Please upload a logo" },
                          ]}
                        >
                          <Upload
                            accept="image/*"
                            beforeUpload={() => false}
                            maxCount={1}
                            listType="picture-card"
                          >
                            <div>
                              <span>📷</span>
                              <div style={{ marginTop: 8 }}>Upload</div>
                            </div>
                          </Upload>
                        </Form.Item>
                        <span>
                          <Button
                            onClick={() =>
                              handleRemoveOrganization(remove, name)
                            }
                            type="dashed"
                            danger
                          >
                            Remove
                          </Button>
                        </span>
                      </Flex>
                      <Form.Item
                        {...restField}
                        name={[name, "name"]}
                        label="Organization Name"
                        rules={[
                          {
                            required: true,
                            message: "Please input the organization name",
                          },
                        ]}
                      >
                        <Input placeholder="Organization Name" />
                      </Form.Item>
                      <Form.Item
                        {...restField}
                        name={[name, "website"]}
                        label="Organization Website"
                        rules={[
                          {
                            required: true,
                            message: "Please input the organization website",
                          },
                          {
                            type: "url",
                            message: "Please enter a valid URL",
                          },
                        ]}
                      >
                        <Input placeholder="Organization Website" type="url" />
                      </Form.Item>
                      <Form.Item
                        {...restField}
                        name={[name, "is_twg"]}
                        help="This organization is part of the Technical Working Group as a Reviewer."
                        valuePropName="checked"
                      >
                        <Checkbox>Is Technical Working Group</Checkbox>
                      </Form.Item>
                      <Form.Item
                        {...restField}
                        name={[name, "is_collaborator"]}
                        help="This organization will be listed as a collaborator on the platform."
                        valuePropName="checked"
                      >
                        <Checkbox>Is Collaborator</Checkbox>
                      </Form.Item>
                      <Radio value={name}>Is Host Organization</Radio>
                    </div>
                  ))}
                  <Form.Item>
                    <Button onClick={() => add()}>Add Logo</Button>
                  </Form.Item>
                </div>
              )}
            </Form.List>
          </Radio.Group>
        </Form.Item>
        <Divider />
        <Flex justify="end" className="w-full">
          <Button type="primary" htmlType="submit" loading={loading}>
            Next
          </Button>
        </Flex>
      </Form>
    </div>
  );
};

export default Step1Page;
