export type View = "upload" | "history";

interface Props {
  view: View;
  onView: (v: View) => void;
}

export default function Sidebar({ view, onView }: Props) {
  return (
    <aside className="sidebar">
      <button
        className={`sidebar-item${view === "upload" ? " active" : ""}`}
        onClick={() => onView("upload")}
      >
        <svg viewBox="0 0 24 24" fill="currentColor" width="20" height="20">
          <path d="M19.35 10.04C18.67 6.59 15.64 4 12 4 9.11 4 6.6 5.64 5.35 8.04 2.34 8.36 0 10.91 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.65-4.96zM14 13v4h-4v-4H7l5-5 5 5h-3z" />
        </svg>
        Upload
      </button>
      <button
        className={`sidebar-item${view === "history" ? " active" : ""}`}
        onClick={() => onView("history")}
      >
        <svg viewBox="0 0 24 24" fill="currentColor" width="20" height="20">
          <path d="M13 3c-4.97 0-9 4.03-9 9H1l3.89 3.89.07.14L9 12H6c0-3.87 3.13-7 7-7s7 3.13 7 7-3.13 7-7 7c-1.93 0-3.68-.79-4.94-2.06l-1.42 1.42C8.27 19.99 10.51 21 13 21c4.97 0 9-4.03 9-9s-4.03-9-9-9zm-1 5v5l4.28 2.54.72-1.21-3.5-2.08V8H12z" />
        </svg>
        History
      </button>
    </aside>
  );
}
