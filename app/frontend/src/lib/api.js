"use server";
import { getSession } from "./auth";

export const api = (method, url, payload = {}) =>
  new Promise(async (resolve, reject) => {
    const _session = await getSession();
    const headers = {
      "Content-Type": "application/json",
    };
    if (_session) {
      const { token: authToken } = _session;
      headers["Authorization"] = `Bearer ${authToken}`;
    }
    const fetchProps = {
      method,
      headers,
    };
    if (typeof payload === "object" && Object.keys(payload).length) {
      fetchProps["body"] = JSON.stringify(payload);
    }
    fetch(`${process.env.WEBDOMAIN}/api/v1${url}`, fetchProps)
      .then((res) => res.json())
      .then((res) => resolve(res))
      .catch((err) => reject(err));
  });

// Like `api`, but resolves the raw response body as text instead of JSON — for
// endpoints that return a non-JSON payload (e.g. the CS CSV export). Rejects
// with an Error carrying the HTTP status on a non-2xx response.
export const apiText = (method, url, payload = {}) =>
  new Promise(async (resolve, reject) => {
    const _session = await getSession();
    const headers = {};
    if (_session) {
      const { token: authToken } = _session;
      headers["Authorization"] = `Bearer ${authToken}`;
    }
    const fetchProps = {
      method,
      headers,
    };
    if (typeof payload === "object" && Object.keys(payload).length) {
      fetchProps["body"] = JSON.stringify(payload);
    }
    try {
      const res = await fetch(
        `${process.env.WEBDOMAIN}/api/v1${url}`,
        fetchProps,
      );
      const raw = await res.text();
      if (!res.ok) {
        return reject(new Error(`HTTP ${res.status}: ${raw.slice(0, 200)}`));
      }
      return resolve(raw);
    } catch (err) {
      return reject(err);
    }
  });

// Setup API call with form data (for file uploads)
export const getSourceFileBase64 = async (activityId) => {
  const _session = await getSession();
  const headers = {};
  if (_session) {
    const { token: authToken } = _session;
    headers["Authorization"] = `Bearer ${authToken}`;
  }
  const res = await fetch(
    `${process.env.WEBDOMAIN}/api/v1/activity/${activityId}/source-file`,
    { headers },
  );
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  const arrayBuffer = await res.arrayBuffer();
  const base64 = Buffer.from(arrayBuffer).toString("base64");
  const contentType =
    res.headers.get("content-type") || "application/octet-stream";

  const contentDisposition = res.headers.get("content-disposition");
  let filename = "source_file";
  if (contentDisposition) {
    const filenameMatch = contentDisposition.match(/filename="?([^"]+)"?/);
    if (filenameMatch) {
      filename = filenameMatch[1];
    }
  }

  return { base64, contentType, filename };
};

export const setupApiFormData = async (method, url, formData) => {
  const headers = {
    "X-Setup-Secret": process.env.SETUP_SECRET_KEY,
  };

  const fetchProps = {
    method,
    headers,
    body: formData,
  };

  try {
    const response = await fetch(
      `${process.env.WEBDOMAIN}/api/v1${url}`,
      fetchProps,
    );
    if (!response.ok) {
      const err = new Error(await response.text());
      err.status = response.status;
      throw err;
    }
    return await response.json();
  } catch (error) {
    throw error;
  }
};

// Create-or-update the instance SiteConfig from the setup wizard. Runs
// server-side so the HTTP status is available here (it does not survive the
// server-action boundary back to the client). With a uuid it updates; if that
// uuid is stale and 404s (e.g. the SiteConfig was reset while the browser kept
// APP_CONFIG), it recovers by creating a fresh config instead of 500-ing.
export const saveSetupConfig = async (formData, uuid) => {
  if (uuid) {
    try {
      return await setupApiFormData("PUT", `/manage-setup/${uuid}`, formData);
    } catch (err) {
      if (err?.status !== 404) {
        throw err;
      }
      // stale uuid -> fall through and create
    }
  }
  return await setupApiFormData("POST", "/setup", formData);
};
