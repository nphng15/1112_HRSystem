"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { listJobs, createJob, uploadResume, runScreening, getScreening, bulkUploadResumes } from "@/lib/api";
import type { Job, ScreeningResult } from "@/lib/types";
import ScoreBar from "@/components/ScoreBar";

export default function JobsPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [sel, setSel] = useState<Job | null>(null);
  const [results, setResults] = useState<ScreeningResult[]>([]);
  const [screening, setScreening] = useState(false);
  const [msg, setMsg] = useState("");

  useEffect(() => { listJobs().then(setJobs).catch((e) => setMsg(e.message)); }, []);

  async function pick(j: Job) {
    setSel(j);
    setMsg("");
    const r = await getScreening(j.job_id).catch(() => ({ results: [] }));
    setResults(r.results);
  }

  async function doScreening() {
    if (!sel) return;
    setScreening(true); setMsg("");
    try {
      const r = await runScreening(sel.job_id, 10, true);
      setResults(r.results);
      setMsg(`Screened ${r.count} ứng viên`);
    } catch (e: any) { setMsg(e.message); }
    setScreening(false);
  }

  return (
    <div className="p-6 space-y-6"><header><h1 className="text-2xl font-bold text-white">Jobs & Screening</h1><p className="text-sm text-slate-400">Tạo JD  upload CV  chạy Module 1  Top-K</p></header><div className="grid grid-cols-3 gap-6">{/* cột trái: tạo job + upload CV */}
        <div className="space-y-4"><NewJobForm onCreated={(j) => { setJobs((p) => [j, ...p]); setSel(j); }} /><UploadCvForm jobId={sel?.job_id} onDone={(m) => setMsg(m)} /><BulkUploadForm jobId={sel?.job_id} onDone={(m) => setMsg(m)} /></div>{/* cột phải: job list + screening results */}
        <div className="col-span-2 space-y-4"><div className="rounded-lg border border-edge bg-panel"><div className="px-4 py-3 border-b border-edge font-semibold text-white text-sm">Jobs ({jobs.length})
            </div><div className="max-h-44 overflow-y-auto divide-y divide-edge">{jobs.map((j) => (
                <button key={j.job_id} onClick={() => pick(j)}
                  className={`w-full text-left px-4 py-2.5 text-sm transition-colors ${
                    sel?.job_id === j.job_id ? "bg-accent/10 text-accent": "text-slate-300 hover:bg-edge/50"}`}><div className="font-medium truncate">{j.title}</div><div className="text-xs text-slate-500 truncate">α={j.alpha_weight} β={j.beta_weight} · {j.required_skills?.slice(0, 60)}</div></button>))}
            </div></div>{sel && (
            <div className="rounded-lg border border-edge bg-panel"><div className="px-4 py-3 border-b border-edge flex items-center justify-between"><div className="font-semibold text-white text-sm">Top-K — {sel.title}</div><button onClick={doScreening} disabled={screening}
                  className="rounded bg-accent px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">{screening ? "Đang chạy…": "Run Screening"}
                </button></div><div className="divide-y divide-edge max-h-[26rem] overflow-y-auto">{results.length === 0 && (
                  <div className="p-6 text-center text-slate-500 text-sm">Chưa có kết quả — upload CV rồi Run Screening.</div>)}
                {results.map((r) => (
                  <div key={r.resume_id} className="px-4 py-3"><div className="flex items-center gap-3"><span className="w-7 h-7 rounded bg-accent/15 text-accent text-xs font-bold flex items-center justify-center">{r.rank}
                      </span><div className="flex-1 min-w-0"><div className="text-sm text-white truncate">{r.full_name || r.original_filename || r.resume_id.slice(0, 8)}</div><div className="text-[11px] text-slate-500">s_cv={r.s_cv_final?.toFixed(3) ?? r.s_cv?.toFixed(3)} ·
                          { ""}sbert={r.s_cv_sbert?.toFixed(3) ?? r.doc_sim?.toFixed(3)} ·
                          { ""}greedy={r.s_cv_greedy?.toFixed(3) ?? r.skill_coverage?.toFixed(3)}
                        </div></div>{r.matched_skills?.length > 0 && (
                        <div className="text-[10px] text-slate-500 text-right">{r.matched_skills.length} skills khớp
                        </div>)}
                    </div></div>))}
              </div></div>)}

          {msg && <div className="rounded bg-cyan/10 text-cyan px-4 py-2 text-sm">{msg}</div>}
        </div></div></div>);
}

function NewJobForm({ onCreated }: { onCreated: (j: Job) => void }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [f, setF] = useState({ title: "", description: "", required_skills: "", alpha: 0.6, beta: 0.4 });

  async function submit() {
    setBusy(true);
    try { onCreated(await createJob(f)); setOpen(false); }
    finally { setBusy(false); }
  }

  if (!open) return (
    <button onClick={() => setOpen(true)}
      className="w-full rounded-lg border border-dashed border-edge py-6 text-sm text-slate-400 hover:border-accent hover:text-accent transition-colors">+ Tạo Job Description
    </button>);

  return (
    <div className="rounded-lg border border-edge bg-panel p-4 space-y-3"><div className="font-semibold text-white text-sm">New Job</div><input className="inp"placeholder="Title *"value={f.title}
        onChange={(e) => setF({ ...f, title: e.target.value })} /><textarea className="inp h-20"placeholder="Description"value={f.description}
        onChange={(e) => setF({ ...f, description: e.target.value })} /><input className="inp"placeholder="Required skills (comma sep)"value={f.required_skills}
        onChange={(e) => setF({ ...f, required_skills: e.target.value })} /><div className="flex gap-2 text-xs"><label className="flex-1">α <input type="number"step="0.1"min="0"max="1"className="inp mt-1"value={f.alpha} onChange={(e) => setF({ ...f, alpha: +e.target.value, beta: +(1 - +e.target.value).toFixed(2) })} /></label><label className="flex-1">β <input type="number"step="0.1"className="inp mt-1"value={f.beta} readOnly /></label></div><div className="flex gap-2"><button onClick={submit} disabled={busy || !f.title}
          className="flex-1 rounded bg-accent py-1.5 text-xs font-medium text-white disabled:opacity-50">{busy ? "…": "Create"}
        </button><button onClick={() => setOpen(false)} className="rounded bg-edge px-3 py-1.5 text-xs">Cancel</button></div></div>);
}

function UploadCvForm({ jobId, onDone }: { jobId?: string; onDone: (m: string) => void }) {
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");

  async function onFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      const r = await uploadResume(file, { full_name: name, email, job_id: jobId });
      onDone(`Uploaded ${file.name}  resume ${r.resume_id.slice(0, 8)}`);
      setName(""); setEmail("");
    } catch (err: any) { onDone(err.message); }
    setBusy(false);
    e.target.value = "";
  }

  return (
    <div className="rounded-lg border border-edge bg-panel p-4 space-y-3"><div className="font-semibold text-white text-sm">Upload CV {jobId ? "": "(pool)"}</div><input className="inp"placeholder="Full name"value={name} onChange={(e) => setName(e.target.value)} /><input className="inp"placeholder="Email"value={email} onChange={(e) => setEmail(e.target.value)} /><label className={`block rounded border border-dashed border-edge py-5 text-center text-xs cursor-pointer transition-colors
        ${busy ? "opacity-50": "hover:border-accent hover:text-accent text-slate-400"}`}>{busy ? "Đang upload…": "Chọn file .pdf/.docx/.txt"}
        <input type="file"className="hidden"accept=".pdf,.docx,.txt"onChange={onFile} disabled={busy} /></label><p className="text-[10px] text-slate-500">CV sẽ đi qua PII removal  clean trước khi embed. {jobId ? "Gắn vào job đang chọn.": "Vào pool chung."}
      </p></div>);
}

// R1 — Bulk upload nhiều CV 1 lần
function BulkUploadForm({ jobId, onDone }: { jobId?: string; onDone: (m: string) => void }) {
  const [busy, setBusy] = useState(false);
  const [detail, setDetail] = useState("");

  async function onFiles(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;
    setBusy(true); setDetail("");
    try {
      const r = await bulkUploadResumes(files, jobId);
      const ok = r.uploaded, fail = r.failed;
      setDetail(` ${ok} ok` + (fail ? ` ·  ${fail} fail` : ""));
      onDone(`Bulk upload: ${ok}/${files.length} thành công`);
    } catch (err: any) { onDone(err.message); }
    setBusy(false);
    e.target.value = "";
  }

  return (
    <div className="rounded-lg border border-edge bg-panel p-4 space-y-2"><div className="font-semibold text-white text-sm">Bulk Upload {jobId ? "": "(pool)"}</div><label className={`block rounded border border-dashed border-edge py-5 text-center text-xs cursor-pointer transition-colors
        ${busy ? "opacity-50": "hover:border-accent hover:text-accent text-slate-400"}`}>{busy ? "Đang upload…": "Chọn nhiều file (.docx/.pdf/.txt)"}
        <input type="file"className="hidden"multiple accept=".pdf,.docx,.txt"onChange={onFiles} disabled={busy} /></label>{detail && <div className="text-[11px] text-slate-400">{detail}</div>}
    </div>);
}
