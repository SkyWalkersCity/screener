import { useState, useEffect, useCallback } from "react";
import { useAuth } from "./auth";
import Login from "./pages/Login";
import TopBar from "./components/TopBar";
import Sidebar, { type View } from "./components/Sidebar";
import UploadPage from "./pages/UploadPage";
import HistoryPage, { type Tab } from "./pages/HistoryPage";
import { listResumes, getResume, type ResumeDetail } from "./api";

interface ResumeItem {
  id: string;
  filename: string;
  status: string;
  upload_batch: string;
}

const POLL_MS = 4000;

export default function App() {
  const { token } = useAuth();
  const [view, setView] = useState<View>("upload");
  const [historyTab, setHistoryTab] = useState<Tab>("all");
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [details, setDetails] = useState<Record<string, ResumeDetail>>({});
  const [loading, setLoading] = useState(true);

  const fetchList = useCallback(async () => {
    if (!token) return;
    try {
      const data = await listResumes();
      setResumes(data);
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (!token) return;
    fetchList();
    const id = setInterval(fetchList, POLL_MS);
    return () => clearInterval(id);
  }, [fetchList, token]);

  // Pre-fetch details for scored resumes (needed for badges + dashlet counts)
  useEffect(() => {
    resumes.forEach((r) => {
      if (r.status === "scored" && !details[r.id]) {
        getResume(r.id).then((d) =>
          setDetails((prev) => ({ ...prev, [r.id]: d }))
        );
      }
    });
  }, [resumes]); // eslint-disable-line react-hooks/exhaustive-deps

  const fetchDetail = useCallback(
    async (id: string) => {
      if (details[id]) return details[id];
      const d = await getResume(id);
      setDetails((prev) => ({ ...prev, [id]: d }));
      return d;
    },
    [details]
  );

  const goToHistory = useCallback((tab: Tab) => {
    setHistoryTab(tab);
    setView("history");
  }, []);

  if (!token) return <Login />;

  return (
    <>
      <TopBar />
      <div className="app-layout">
        <Sidebar view={view} onView={setView} />
        <main className="main-content">
          {view === "upload" ? (
            <UploadPage
              resumes={resumes}
              details={details}
              onNavigate={goToHistory}
              onUploaded={fetchList}
            />
          ) : (
            <HistoryPage
              resumes={resumes}
              details={details}
              loading={loading}
              activeTab={historyTab}
              onTab={setHistoryTab}
              fetchDetail={fetchDetail}
            />
          )}
        </main>
      </div>
    </>
  );
}
