import { useState, useRef, type DragEvent } from "react";
import { uploadResumes, type ResumeDetail } from "../api";
import type { Tab } from "./HistoryPage";

interface ResumeItem {
  id: string;
  filename: string;
  status: string;
  upload_batch: string;
}

interface Props {
  resumes: ResumeItem[];
  details: Record<string, ResumeDetail>;
  onNavigate: (tab: Tab) => void;
  onUploaded: () => void;
}

const PROCESSING_STATUSES = new Set([
  "queued",
  "ingested",
  "extracted",
  "enriched",
]);

export default function UploadPage({
  resumes,
  details,
  onNavigate,
  onUploaded,
}: Props) {
  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  const total = resumes.length;
  const inProgress = resumes.filter((r) =>
    PROCESSING_STATUSES.has(r.status)
  ).length;
  const completed = resumes.filter((r) => r.status === "scored").length;
  const failed = resumes.filter((r) => r.status === "failed").length;
  const flagged = Object.values(details).filter(
    (d) => d.score?.red_flag || d.score?.hard_red_flag
  ).length;

  function addFiles(incoming: FileList | null) {
    if (!incoming) return;
    const arr = Array.from(incoming).filter((f) => {
      const name = f.name.toLowerCase();
      return (
        name.endsWith(".pdf") ||
        name.endsWith(".docx") ||
        name.endsWith(".txt")
      );
    });
    setFiles((prev) => [...prev, ...arr]);
  }

  function removeFile(index: number) {
    setFiles((prev) => prev.filter((_, i) => i !== index));
  }

  function handleDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    addFiles(e.dataTransfer.files);
  }

  async function handleUpload() {
    if (files.length === 0) return;
    setUploading(true);
    setError("");
    try {
      const dt = new DataTransfer();
      files.forEach((f) => dt.items.add(f));
      await uploadResumes(dt.files);
      setFiles([]);
      onUploaded();
    } catch {
      setError("Upload failed. Please try again.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="upload-page">
      <h1 className="page-title">Upload</h1>

      <div className="dashlets">
        <button className="dashlet" onClick={() => onNavigate("all")}>
          <div className="dashlet-label">Total</div>
          <div className="dashlet-count">{total}</div>
        </button>
        <button
          className="dashlet processing"
          onClick={() => onNavigate("processing")}
        >
          <div className="dashlet-label">In Progress</div>
          <div className="dashlet-count">{inProgress}</div>
        </button>
        <button
          className="dashlet completed"
          onClick={() => onNavigate("completed")}
        >
          <div className="dashlet-label">Completed</div>
          <div className="dashlet-count">{completed}</div>
        </button>
        <button
          className="dashlet failed"
          onClick={() => onNavigate("completed")}
        >
          <div className="dashlet-label">Failed</div>
          <div className="dashlet-count">{failed}</div>
        </button>
        <button
          className="dashlet flagged"
          onClick={() => onNavigate("flagged")}
        >
          <div className="dashlet-label">Flagged</div>
          <div className="dashlet-count">{flagged}</div>
        </button>
      </div>

      <div className="upload-card">
        <div
          className={`upload-zone large${dragging ? " drag-over" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          onClick={() => inputRef.current?.click()}
        >
          <div className="upload-icon-large">
            <svg viewBox="0 0 24 24" fill="currentColor" width="56" height="56">
              <path d="M19.35 10.04C18.67 6.59 15.64 4 12 4 9.11 4 6.6 5.64 5.35 8.04 2.34 8.36 0 10.91 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.65-4.96zM14 13v4h-4v-4H7l5-5 5 5h-3z" />
            </svg>
          </div>
          <p className="drop-text">Drop files here</p>
          <p className="drop-hint">or click to browse &middot; PDF, DOCX, TXT</p>
          <input
            ref={inputRef}
            type="file"
            multiple
            accept=".pdf,.docx,.txt"
            hidden
            onChange={(e) => addFiles(e.target.files)}
          />
        </div>

        {files.length > 0 && (
          <>
            <ul className="file-list">
              {files.map((f, i) => (
                <li key={i}>
                  <span>{f.name}</span>
                  <button
                    className="file-remove"
                    onClick={() => removeFile(i)}
                  >
                    &times;
                  </button>
                </li>
              ))}
            </ul>

            {error && <div className="login-error">{error}</div>}

            <div className="upload-actions">
              <button
                className="btn-primary"
                onClick={handleUpload}
                disabled={uploading}
              >
                {uploading
                  ? "Uploading..."
                  : `Upload ${files.length} file${files.length !== 1 ? "s" : ""}`}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
