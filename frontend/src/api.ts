const API = "";

function authHeaders(): Record<string, string> {
  const token = localStorage.getItem("token");
  if (!token) return {};
  return { Authorization: `Bearer ${token}` };
}

export async function login(
  email: string,
  password: string
): Promise<string> {
  const body = new URLSearchParams({ username: email, password });
  const res = await fetch(`${API}/auth/login`, {
    method: "POST",
    body,
  });
  if (!res.ok) throw new Error("invalid credentials");
  const data = await res.json();
  const token: string = data.access_token;
  localStorage.setItem("token", token);
  return token;
}

export async function uploadResumes(
  files: FileList
): Promise<{ upload_batch: string; resume_ids: string[] }> {
  const form = new FormData();
  for (let i = 0; i < files.length; i++) {
    form.append("files", files[i]);
  }
  const res = await fetch(`${API}/resumes`, {
    method: "POST",
    headers: authHeaders(),
    body: form,
  });
  if (!res.ok) throw new Error("upload failed");
  return res.json();
}

export async function listResumes(
  batch?: string
): Promise<
  { id: string; filename: string; status: string; upload_batch: string }[]
> {
  const qs = batch ? `?batch=${batch}` : "";
  const res = await fetch(`${API}/resumes${qs}`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("fetch failed");
  return res.json();
}

export interface ResumeDetail {
  id: string;
  filename: string;
  status: string;
  upload_batch: string;
  parsed_urls: string[];
  extraction: {
    skills: string[];
    experience: { role: string; company: string; start: string; end: string; description: string }[];
    projects: { name: string; description: string }[];
    validated_urls: {
      url: string;
      kind: string;
      owned_by_candidate: boolean;
      reason: string;
    }[];
  } | null;
  profiles: {
    source: string;
    status: string;
    raw_payload: Record<string, unknown>;
    error_reason: string | null;
  }[];
  score: {
    presence_score: number;
    developer_score: number;
    skill_score: number;
    total: number;
    breakdown: {
      row_id: string;
      matrix: string;
      verdict: string;
      weight: number;
      points: number;
      evidence: string;
      source: string;
    }[];
    percentile: number;
    gold_badge: boolean;
    red_flag: boolean;
    hard_red_flag: boolean;
  } | null;
}

export async function getResume(id: string): Promise<ResumeDetail> {
  const res = await fetch(`${API}/resumes/${id}`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("fetch failed");
  return res.json();
}

export async function getBatchSummary(batchId: string): Promise<{
  upload_batch: string;
  counts: Record<string, number>;
  top: { resume_id: string; filename: string; total: number }[];
  bottom: { resume_id: string; filename: string; total: number }[];
}> {
  const res = await fetch(`${API}/batches/${batchId}/summary`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("fetch failed");
  return res.json();
}
