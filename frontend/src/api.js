import { getAccessToken } from "./auth";
import { config } from "./config";

async function request(path, { method = "GET", body } = {}) {
  const headers = { Authorization: `Bearer ${await getAccessToken()}` };
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const response = await fetch(`${config.apiUrl}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const data = await response.json();
      if (typeof data.detail === "string") detail = data.detail;
    } catch {
      // keep statusText
    }
    throw new Error(`API error ${response.status}: ${detail}`);
  }
  return response.json();
}

export async function listNotes() {
  return (await request("/notes")).notes;
}

/** Creates the note and returns { note, upload: { url, fields } } (presigned S3 POST). */
export function createNote({ title, course, filename }) {
  return request("/notes", { method: "POST", body: { title, course, filename } });
}

export async function getDownloadUrl(noteId) {
  return (await request(`/notes/${encodeURIComponent(noteId)}/download`)).url;
}

/** Sends the file straight to S3: the presigned fields first, the file last. */
export async function uploadToS3(upload, file) {
  const form = new FormData();
  for (const [name, value] of Object.entries(upload.fields)) form.append(name, value);
  form.append("file", file);
  const response = await fetch(upload.url, { method: "POST", body: form });
  if (!response.ok) throw new Error(`Upload to storage failed (${response.status})`);
}
