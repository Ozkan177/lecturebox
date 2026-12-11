import { useCallback, useEffect, useState } from "react";
import { createNote, getDownloadUrl, listNotes, uploadToS3 } from "./api";
import { trackEvent } from "./analytics";
import { initAuth, signIn, signOut } from "./auth";
import { missingConfig } from "./config";

const MAX_BYTES = 10 * 1024 * 1024; // same limit as the presigned POST policy
const POLL_MS = 3000;

export default function App() {
  const [account, setAccount] = useState(null);
  const [authReady, setAuthReady] = useState(false);
  const [authError, setAuthError] = useState("");

  useEffect(() => {
    if (missingConfig.length) return;
    initAuth()
      .then(setAccount)
      .catch((e) => setAuthError(e.message))
      .finally(() => setAuthReady(true));
  }, []);

  if (missingConfig.length) {
    return <Shell><p className="error">Missing build settings: {missingConfig.join(", ")}.</p></Shell>;
  }
  if (!authReady) return <Shell><p className="muted">Loading…</p></Shell>;

  return (
    <Shell account={account}>
      {authError && <p className="error">Sign-in failed: {authError}</p>}
      {account ? (
        <Notes />
      ) : (
        <section className="card intro">
          <h2>Share your lecture notes</h2>
          <p>Upload a PDF, and LectureBox reads its page count and a short preview so classmates know what is inside.</p>
          <button className="primary" onClick={() => signIn()}>Sign in with Microsoft</button>
        </section>
      )}
    </Shell>
  );
}

function Shell({ account, children }) {
  return (
    <>
      <header className="topbar">
        <h1>LectureBox</h1>
        {account && (
          <div className="user">
            <span>{account.name || account.username}</span>
            <button onClick={() => signOut()}>Sign out</button>
          </div>
        )}
      </header>
      <main>{children}</main>
    </>
  );
}

function Notes() {
  const [notes, setNotes] = useState(null);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      setNotes(await listNotes());
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // While a note is being processed by the Lambda, poll until it becomes ready or failed.
  const processing = notes?.some((n) => n.status === "pending");
  useEffect(() => {
    if (!processing) return undefined;
    const timer = setTimeout(refresh, POLL_MS);
    return () => clearTimeout(timer);
  }, [processing, notes, refresh]);

  return (
    <>
      <UploadForm onUploaded={refresh} />
      <section className="card">
        <div className="row">
          <h2>Notes</h2>
          <button onClick={refresh}>Refresh</button>
        </div>
        {error && <p className="error">{error}</p>}
        {notes === null && !error && <p className="muted">Loading notes…</p>}
        {notes?.length === 0 && <p className="muted">No notes yet. Upload the first one.</p>}
        <ul className="notes">
          {notes?.map((note) => <NoteItem key={note.id} note={note} />)}
        </ul>
      </section>
    </>
  );
}

function UploadForm({ onUploaded }) {
  const [title, setTitle] = useState("");
  const [course, setCourse] = useState("");
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState({ text: "", error: false });

  async function submit(event) {
    event.preventDefault();
    if (!file) return;
    if (file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
      setMessage({ text: "Only PDF files are accepted.", error: true });
      return;
    }
    if (file.size > MAX_BYTES) {
      setMessage({ text: "The file is larger than 10 MB.", error: true });
      return;
    }
    setBusy(true);
    setMessage({ text: "Uploading…", error: false });
    try {
      const { upload } = await createNote({ title: title.trim(), course: course.trim(), filename: file.name });
      await uploadToS3(upload, file);
      trackEvent("upload_note", { course: course.trim(), size_kb: Math.round(file.size / 1024) });
      setMessage({ text: "Uploaded. Processing takes a few seconds.", error: false });
      setTitle("");
      setCourse("");
      setFile(null);
      event.target.reset();
      onUploaded();
    } catch (e) {
      setMessage({ text: e.message, error: true });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>Upload a note</h2>
      <form onSubmit={submit} className="upload">
        <label>
          Title
          <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} required />
        </label>
        <label>
          Course
          <input value={course} onChange={(e) => setCourse(e.target.value)} maxLength={100} required placeholder="e.g. CSE 401" />
        </label>
        <label>
          PDF file (max 10 MB)
          <input type="file" accept="application/pdf,.pdf" onChange={(e) => setFile(e.target.files[0] || null)} required />
        </label>
        <button className="primary" type="submit" disabled={busy}>{busy ? "Uploading…" : "Upload"}</button>
      </form>
      {message.text && <p className={message.error ? "error" : "muted"}>{message.text}</p>}
    </section>
  );
}

function NoteItem({ note }) {
  const [error, setError] = useState("");

  async function download() {
    try {
      const url = await getDownloadUrl(note.id);
      trackEvent("download_note", { course: note.course });
      window.location.assign(url); // presigned GET with Content-Disposition: attachment
    } catch (e) {
      setError(e.message);
    }
  }

  const status = note.status === "pending" ? "processing" : note.status;
  return (
    <li className="note">
      <div className="row">
        <div>
          <h3>{note.title}</h3>
          <p className="muted">
            {note.course} · {note.ownerName} · {new Date(note.createdAt).toLocaleString()}
          </p>
        </div>
        <span className={`badge ${status}`}>{status}</span>
      </div>
      {note.status === "ready" && (
        <>
          <p className="muted">
            {note.pageCount} page{note.pageCount === 1 ? "" : "s"} · {formatSize(note.sizeBytes)}
          </p>
          {note.preview && <blockquote>{note.preview}</blockquote>}
        </>
      )}
      <button onClick={download} disabled={note.status !== "ready"}>Download</button>
      {error && <p className="error">{error}</p>}
    </li>
  );
}

function formatSize(bytes) {
  if (!bytes) return "0 KB";
  return bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}
