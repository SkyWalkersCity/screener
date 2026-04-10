import { useState } from "react";
import { type ResumeDetail } from "../api";

interface ResumeItem {
  id: string;
  filename: string;
  status: string;
  upload_batch: string;
}

export type Tab = "all" | "processing" | "completed" | "flagged";

const PROCESSING_STATUSES = new Set([
  "queued",
  "ingested",
  "extracted",
  "enriched",
]);
const COMPLETED_STATUSES = new Set(["scored", "failed"]);

const MATRIX_LABELS: Record<string, string> = {
  presence: "Presence (20%)",
  developer_presence: "Developer Presence (50%)",
  skill_match: "Skill Match (30%)",
};

// Map each rubric row to its data source platform
const ROW_PLATFORM: Record<string, string> = {
  link_validity: "web",
  presence_count: "web",
  linkedin_experience_match: "linkedin",
  profile_completeness: "web",
  original_repos: "github",
  activity_recency: "github",
  contribution_frequency: "github",
  repo_quality: "github",
  stars: "github",
  repo_diversity: "github",
  software_roles: "linkedin",
  experience_depth: "linkedin",
  authorship: "blog",
  technical_depth: "blog",
  exact_match: "github",
  similar_tech: "github",
  depth_of_usage: "github",
  skills_listed: "linkedin",
  role_alignment: "linkedin",
};

const ROW_LABELS: Record<string, string> = {
  link_validity: "Link Validity",
  presence_count: "Platform Presence",
  linkedin_experience_match: "Experience Match",
  profile_completeness: "Profile Completeness",
  original_repos: "Original Repos",
  activity_recency: "Activity Recency",
  contribution_frequency: "Commit Frequency",
  repo_quality: "Repo Quality",
  stars: "Star Count",
  repo_diversity: "Repo Diversity",
  software_roles: "Software Roles",
  experience_depth: "Experience Depth",
  authorship: "Blog Authorship",
  technical_depth: "Technical Depth",
  exact_match: "Exact Skill Match",
  similar_tech: "Similar Tech",
  depth_of_usage: "Depth of Usage",
  skills_listed: "Skills Listed",
  role_alignment: "Role Alignment",
};

function SourceIcon({ platform }: { platform: string }) {
  if (platform === "github")
    return (
      <svg className="source-icon" viewBox="0 0 24 24" fill="currentColor">
        <path d="M12 2C6.477 2 2 6.477 2 12c0 4.42 2.865 8.166 6.839 9.489.5.092.682-.217.682-.482 0-.237-.008-.866-.013-1.7-2.782.604-3.369-1.34-3.369-1.34-.454-1.156-1.11-1.463-1.11-1.463-.908-.62.069-.608.069-.608 1.003.07 1.531 1.03 1.531 1.03.892 1.529 2.341 1.087 2.91.831.092-.646.35-1.086.636-1.337-2.22-.253-4.555-1.11-4.555-4.943 0-1.091.39-1.984 1.029-2.683-.103-.253-.446-1.27.098-2.647 0 0 .84-.269 2.75 1.025A9.578 9.578 0 0112 6.836a9.59 9.59 0 012.504.337c1.909-1.294 2.747-1.025 2.747-1.025.546 1.377.203 2.394.1 2.647.64.699 1.028 1.592 1.028 2.683 0 3.842-2.339 4.687-4.566 4.935.359.309.678.919.678 1.852 0 1.336-.012 2.415-.012 2.743 0 .267.18.578.688.48C19.138 20.163 22 16.418 22 12c0-5.523-4.477-10-10-10z" />
      </svg>
    );
  if (platform === "linkedin")
    return (
      <svg className="source-icon" viewBox="0 0 24 24" fill="currentColor">
        <path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433a2.062 2.062 0 01-2.063-2.065 2.064 2.064 0 112.063 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z" />
      </svg>
    );
  if (platform === "blog")
    return (
      <svg className="source-icon" viewBox="0 0 24 24" fill="currentColor">
        <path d="M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm-5 14H7v-2h7v2zm3-4H7v-2h10v2zm0-4H7V7h10v2z" />
      </svg>
    );
  return (
    <svg className="source-icon" viewBox="0 0 24 24" fill="currentColor">
      <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z" />
    </svg>
  );
}

function fileExt(filename: string): string {
  const dot = filename.lastIndexOf(".");
  if (dot === -1) return "txt";
  return filename.slice(dot + 1).toLowerCase();
}

function statusLabel(status: string): string {
  const map: Record<string, string> = {
    queued: "Queued",
    ingested: "Parsing",
    extracted: "Enriching",
    enriched: "Scoring",
    scored: "Scored",
    failed: "Failed",
  };
  return map[status] || status;
}

function statusClass(status: string): string {
  if (status === "scored") return "scored";
  if (status === "failed") return "failed";
  if (status === "queued") return "queued";
  return "processing";
}

function scoreColor(val: number | null | undefined): string {
  if (val == null) return "";
  if (val >= 60) return "high";
  if (val >= 30) return "mid";
  return "low";
}

function groupByMatrix(
  breakdown: NonNullable<ResumeDetail["score"]>["breakdown"]
) {
  const groups: Record<string, typeof breakdown> = {};
  for (const row of breakdown) {
    const m = row.matrix;
    if (!groups[m]) groups[m] = [];
    groups[m].push(row);
  }
  return groups;
}

interface Props {
  resumes: ResumeItem[];
  details: Record<string, ResumeDetail>;
  loading: boolean;
  activeTab: Tab;
  onTab: (t: Tab) => void;
  fetchDetail: (id: string) => Promise<ResumeDetail>;
}

export default function HistoryPage({
  resumes,
  details,
  loading,
  activeTab,
  onTab,
  fetchDetail,
}: Props) {
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [loadingDetail, setLoadingDetail] = useState<string | null>(null);

  async function toggleExpand(id: string) {
    if (expandedId === id) {
      setExpandedId(null);
      return;
    }
    setExpandedId(id);
    if (!details[id]) {
      setLoadingDetail(id);
      try {
        await fetchDetail(id);
      } finally {
        setLoadingDetail(null);
      }
    }
  }

  const filtered = resumes.filter((r) => {
    if (activeTab === "processing") return PROCESSING_STATUSES.has(r.status);
    if (activeTab === "completed") return COMPLETED_STATUSES.has(r.status);
    if (activeTab === "flagged") {
      const d = details[r.id];
      if (!d?.score) return false;
      return d.score.red_flag || d.score.hard_red_flag;
    }
    return true;
  });

  const counts = {
    all: resumes.length,
    processing: resumes.filter((r) => PROCESSING_STATUSES.has(r.status)).length,
    completed: resumes.filter((r) => COMPLETED_STATUSES.has(r.status)).length,
    flagged: Object.values(details).filter(
      (d) => d.score?.red_flag || d.score?.hard_red_flag
    ).length,
  };

  const total = resumes.length;
  const doneCount = resumes.filter((r) =>
    COMPLETED_STATUSES.has(r.status)
  ).length;
  const pct = total > 0 ? (doneCount / total) * 100 : 0;
  const showProgress = total > 0 && doneCount < total;

  if (loading) {
    return (
      <div className="empty-state">
        <p>Loading...</p>
      </div>
    );
  }

  if (resumes.length === 0) {
    return (
      <div className="empty-state">
        <div className="empty-icon">&#128196;</div>
        <p>
          No resumes yet. Go to <strong>Upload</strong> to get started.
        </p>
      </div>
    );
  }

  return (
    <div className="history-page">
      <h1 className="page-title">History</h1>

      {showProgress && (
        <div className="progress-bar" style={{ width: `${pct}%` }} />
      )}

      <div className="tabs">
        {(["all", "processing", "completed", "flagged"] as Tab[]).map((tab) => (
          <button
            key={tab}
            className={`tab${activeTab === tab ? " active" : ""}`}
            onClick={() => onTab(tab)}
          >
            {tab.charAt(0).toUpperCase() + tab.slice(1)}
            <span className="tab-count">{counts[tab]}</span>
          </button>
        ))}
      </div>

      <div className="resume-table">
        <div className="table-header">
          <span>Name</span>
          <span>Status</span>
          <span>Score</span>
          <span>Presence</span>
          <span>Dev</span>
          <span>Skill</span>
          <span>Badges</span>
        </div>

        {filtered.length === 0 && (
          <div className="empty-state" style={{ padding: "40px 24px" }}>
            <p>No resumes in this tab.</p>
          </div>
        )}

        {filtered.map((r) => {
          const d = details[r.id];
          const sc = d?.score;
          const isExpanded = expandedId === r.id;
          const ext = fileExt(r.filename || "file.txt");

          return (
            <div key={r.id}>
              <div
                className={`resume-row${isExpanded ? " expanded" : ""}${
                  sc?.hard_red_flag || sc?.red_flag ? " flagged" : ""
                }`}
                onClick={() => toggleExpand(r.id)}
              >
                <span className="row-name">
                  <span className={`file-icon ${ext}`}>{ext.toUpperCase()}</span>
                  {r.filename || r.id.slice(0, 8)}
                </span>
                <span className="row-status">
                  <span className={`status-pill ${statusClass(r.status)}`}>
                    {PROCESSING_STATUSES.has(r.status) && (
                      <span className="status-dot" />
                    )}
                    {statusLabel(r.status)}
                  </span>
                </span>
                <span className="row-score">
                  {sc
                    ? sc.total.toFixed(1)
                    : r.status === "scored"
                      ? "..."
                      : ""}
                </span>
                <span className="row-sub-score">
                  {sc ? sc.presence_score.toFixed(0) : ""}
                </span>
                <span className="row-sub-score">
                  {sc ? sc.developer_score.toFixed(0) : ""}
                </span>
                <span className="row-sub-score">
                  {sc ? sc.skill_score.toFixed(0) : ""}
                </span>
                <span className="row-badges">
                  {sc?.gold_badge && (
                    <span className="badge badge-gold">Gold</span>
                  )}
                  {sc?.hard_red_flag && (
                    <span className="badge badge-hard-red">Flag</span>
                  )}
                  {sc?.red_flag && !sc?.hard_red_flag && (
                    <span className="badge badge-red">Low</span>
                  )}
                </span>
              </div>

              {isExpanded && (
                <div className="detail-panel">
                  {loadingDetail === r.id && (
                    <p
                      style={{
                        color: "var(--text-secondary)",
                        fontSize: 13,
                      }}
                    >
                      Loading details...
                    </p>
                  )}

                  {d && sc && (
                    <>
                      <div className="detail-grid">
                        <div className="detail-score-card">
                          <h4>Presence</h4>
                          <div
                            className={`score-val ${scoreColor(sc.presence_score)}`}
                          >
                            {sc.presence_score.toFixed(1)}
                          </div>
                        </div>
                        <div className="detail-score-card">
                          <h4>Developer</h4>
                          <div
                            className={`score-val ${scoreColor(sc.developer_score)}`}
                          >
                            {sc.developer_score.toFixed(1)}
                          </div>
                        </div>
                        <div className="detail-score-card">
                          <h4>Skill Match</h4>
                          <div
                            className={`score-val ${scoreColor(sc.skill_score)}`}
                          >
                            {sc.skill_score.toFixed(1)}
                          </div>
                        </div>
                      </div>

                      <div className="detail-grid">
                        <div className="detail-score-card">
                          <h4>Total</h4>
                          <div className={`score-val ${scoreColor(sc.total)}`}>
                            {sc.total.toFixed(1)}
                          </div>
                        </div>
                        <div className="detail-score-card">
                          <h4>Percentile</h4>
                          <div className="score-val">
                            {sc.percentile != null
                              ? `${(sc.percentile * 100).toFixed(0)}%`
                              : "N/A"}
                          </div>
                        </div>
                        <div className="detail-score-card">
                          <h4>Badges</h4>
                          <div
                            style={{
                              display: "flex",
                              gap: 6,
                              marginTop: 4,
                            }}
                          >
                            {sc.gold_badge && (
                              <span className="badge badge-gold">
                                Gold - Top 10%
                              </span>
                            )}
                            {sc.hard_red_flag && (
                              <span className="badge badge-hard-red">
                                Hard Red Flag
                              </span>
                            )}
                            {sc.red_flag && !sc.hard_red_flag && (
                              <span className="badge badge-red">
                                Bottom 10%
                              </span>
                            )}
                            {!sc.gold_badge &&
                              !sc.red_flag &&
                              !sc.hard_red_flag && (
                                <span
                                  style={{
                                    color: "var(--text-dim)",
                                    fontSize: 13,
                                  }}
                                >
                                  None
                                </span>
                              )}
                          </div>
                        </div>
                      </div>

                      {Object.entries(groupByMatrix(sc.breakdown)).map(
                        ([matrix, rows]) => (
                          <div key={matrix}>
                            <div className="detail-section-label">
                              {MATRIX_LABELS[matrix] || matrix}
                            </div>
                            {rows.map((row) => (
                              <div key={row.row_id} className="rule-row">
                                <span
                                  className={`rule-verdict ${row.verdict.toLowerCase()}`}
                                >
                                  {row.verdict === "REWARD"
                                    ? "+"
                                    : row.verdict === "PENALIZE"
                                      ? "\u2212"
                                      : row.verdict === "NEUTRAL"
                                        ? "\u2013"
                                        : "?"}
                                </span>
                                <span
                                  className={`rule-source-icon ${ROW_PLATFORM[row.row_id] || "web"}`}
                                >
                                  <SourceIcon
                                    platform={ROW_PLATFORM[row.row_id] || "web"}
                                  />
                                </span>
                                <span className="rule-name">
                                  {ROW_LABELS[row.row_id] ||
                                    row.row_id.replace(/_/g, " ")}
                                </span>
                                <span
                                  className={`rule-verdict-label ${row.verdict.toLowerCase()}`}
                                >
                                  {row.verdict === "REWARD"
                                    ? "Pass"
                                    : row.verdict === "PENALIZE"
                                      ? "Fail"
                                      : row.verdict === "NEUTRAL"
                                        ? "Neutral"
                                        : "N/A"}
                                </span>
                                <span className="rule-evidence">
                                  {row.evidence}
                                </span>
                              </div>
                            ))}
                          </div>
                        )
                      )}

                      {d.extraction?.validated_urls &&
                        d.extraction.validated_urls.length > 0 && (
                          <div className="detail-urls">
                            <div className="detail-section-label">
                              Validated URLs
                            </div>
                            {d.extraction.validated_urls.map((u, i) => (
                              <div key={i} className="url-row">
                                <span
                                  className={
                                    u.owned_by_candidate
                                      ? "url-owned"
                                      : "url-not-owned"
                                  }
                                >
                                  {u.owned_by_candidate ? "\u2713" : "\u2717"}
                                </span>
                                <a
                                  href={u.url}
                                  target="_blank"
                                  rel="noreferrer"
                                  onClick={(e) => e.stopPropagation()}
                                >
                                  {u.url}
                                </a>
                                <span className="url-reason">{u.reason}</span>
                              </div>
                            ))}
                          </div>
                        )}
                    </>
                  )}

                  {d && !sc && (
                    <p
                      style={{
                        color: "var(--text-secondary)",
                        fontSize: 13,
                      }}
                    >
                      {r.status === "failed"
                        ? "Processing failed."
                        : "Score not yet available."}
                    </p>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
