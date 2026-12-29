const API_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ||
  "http://localhost:8000";

export const TOKEN_KEY = "boardwise_token";

export class ApiError extends Error {
  status: number;
  code: string;
  details?: { field: string; message: string }[];
  constructor(
    status: number,
    code: string,
    message: string,
    details?: { field: string; message: string }[],
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
}

function handleUnauthorized() {
  setToken(null);
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("boardwise:unauthorized"));
  }
}

interface Envelope<T> {
  data: T | null;
  error: {
    code: string;
    message: string;
    details?: { field: string; message: string }[];
  } | null;
}

export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = getToken();
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(options.headers || {}),
      },
    });
  } catch {
    throw new ApiError(
      0,
      "network_error",
      "We could not reach the server. Check that the backend is running, then try again.",
    );
  }
  let body: Envelope<T> | null = null;
  try {
    body = (await response.json()) as Envelope<T>;
  } catch {
    body = null;
  }
  if (!response.ok || !body || body.error) {
    if (response.status === 401) handleUnauthorized();
    throw new ApiError(
      response.status,
      body?.error?.code || "request_failed",
      body?.error?.message || "The server returned an error with no message.",
      body?.error?.details,
    );
  }
  return body.data as T;
}

/** Upload with real progress reporting (fetch cannot report upload progress). */
export function uploadFile(
  file: File,
  name: string,
  onProgress: (percent: number) => void,
): Promise<import("./types").DataSource> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file);
    if (name.trim()) form.append("name", name.trim());
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_URL}/api/data-sources/upload`);
    const token = getToken();
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };
    xhr.onload = () => {
      let body: Envelope<import("./types").DataSource> | null = null;
      try {
        body = JSON.parse(xhr.responseText) as Envelope<
          import("./types").DataSource
        >;
      } catch {
        body = null;
      }
      if (xhr.status >= 200 && xhr.status < 300 && body && !body.error) {
        resolve(body.data as import("./types").DataSource);
      } else {
        if (xhr.status === 401) handleUnauthorized();
        reject(
          new ApiError(
            xhr.status,
            body?.error?.code || "upload_failed",
            body?.error?.message ||
              "The upload failed. Check the file and try again.",
            body?.error?.details,
          ),
        );
      }
    };
    xhr.onerror = () =>
      reject(
        new ApiError(
          0,
          "network_error",
          "We could not reach the server. Check that the backend is running, then try again.",
        ),
      );
    xhr.send(form);
  });
}

/**
 * Download a file that needs the auth header. A plain anchor cannot
 * send Authorization, so fetch the file as a blob first, then click a
 * temporary anchor pointing at the blob URL. The filename comes from
 * the server Content-Disposition header when present.
 */
export async function downloadFile(
  path: string,
  fallbackFilename: string,
): Promise<void> {
  const token = getToken();
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
  } catch {
    throw new ApiError(
      0,
      "network_error",
      "We could not reach the server. Check that the backend is running, then try again.",
    );
  }
  if (!response.ok) {
    if (response.status === 401) handleUnauthorized();
    let message = "The download failed. Please try again.";
    try {
      const body = (await response.json()) as Envelope<unknown>;
      if (body?.error?.message) message = body.error.message;
    } catch {
      // Keep the plain message above.
    }
    throw new ApiError(response.status, "download_failed", message);
  }
  const disposition = response.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename="?([^";]+)"?/);
  const filename = match ? match[1] : fallbackFilename;
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
