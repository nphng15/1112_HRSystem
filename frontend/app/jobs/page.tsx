"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import {
  listJobs,
  createJob,
  uploadResume,
  runScreening,
  getScreening,
  bulkUploadResumes,
  getRankerConfig,
  setRankerConfig,
} from "@/lib/api";
import { useUser } from "@/components/AppShell";
import type { Job, ScreeningResult, RankerConfig } from "@/lib/types";

export default function JobsPage() {
  const isAdmin = useUser()?.role === "admin";
  const [jobs, setJobs] = useState<Job[]>([]);
  const [sel, setSel] = useState<Job | null>(null);
  const [results, setResults] = useState<ScreeningResult[]>([]);
  const [screening, setScreening] = useState(false);
  const [msg, setMsg] = useState("");
  const [msgType, setMsgType] = useState<"info" | "error">("info");
  const [rankerCfg, setRankerCfg] = useState<RankerConfig | null>(null);
  const [activeRanker, setActiveRanker] = useState<string>("greedy");
  const [swapping, setSwapping] = useState(false);
  const [topK, setTopK] = useState<number>(10);
  const fullTopK = activeRanker === "greedy" || activeRanker === "confit-v2"; // Neural/FSE-GNN chỉ chấm Top-30
  const [visibleCount, setVisibleCount] = useState<number>(10);

  useEffect(() => {
    getRankerConfig()
      .then((rc) => {
        setRankerCfg(rc);
        setActiveRanker(rc.ranker);
      })
      .catch(() => {});
    listJobs()
      .then((data) => {
        setJobs(data);
        if (data.length > 0 && !sel) {
          pick(data[0]);
        }
      })
      .catch((e) => {
        setMsg(e.message);
        setMsgType("error");
      });
  }, []);

  async function pick(j: Job) {
    setSel(j);
    try {
      const r = await getScreening(j.job_id);
      setResults(r.results || []);
    } catch {
      setResults([]);
    }
  }

  async function handleSwapRanker(nextRanker: string) {
    if (!isAdmin) {
      // Model mặc định của hệ thống do Admin đặt; HR chỉ chọn cho lần xếp hạng của mình.
      setActiveRanker(nextRanker);
      return;
    }
    setSwapping(true);
    setMsg("");
    try {
      const updated = await setRankerConfig({ ranker: nextRanker });
      setRankerCfg(updated);
      setActiveRanker(updated.ranker);
      setMsg(
        `Đã chuyển model matching sang: ${updated.ranker}${updated.available ? "" : " (chưa có file model)"}`
      );
      setMsgType(updated.available ? "info" : "error");
    } catch (e: any) {
      setMsg(e.message);
      setMsgType("error");
    } finally {
      setSwapping(false);
    }
  }

  async function doScreening(overrideTopK?: number) {
    if (!sel) return;
    const k = overrideTopK ?? topK;
    setScreening(true);
    setMsg("");
    try {
      const r = await runScreening(sel.job_id, k, true, activeRanker);
      setResults(r.results || []);
      setVisibleCount(k);
      setMsg(
        `Đã hoàn tất sàng lọc (${r.ranker || activeRanker}, Top-${k}) cho ${r.count ?? r.results?.length ?? 0} hồ sơ ứng viên`
      );
      setMsgType("info");
    } catch (e: any) {
      setMsg(e.message);
      setMsgType("error");
    }
    setScreening(false);
  }

  async function handleShowMore() {
    const nextK = fullTopK ? Math.min(topK < 30 ? 30 : 50, 100) : 30;
    setTopK(nextK);
    if (results.length > visibleCount) {
      setVisibleCount(Math.max(visibleCount + 20, nextK));
    } else {
      await doScreening(nextK);
    }
  }

  return (
    <div className="p-8 w-full space-y-7">
      {/* Header */}
      <header className="pb-2 border-b border-edge">
        <h1 className="text-xl font-bold tracking-tight text-white sm:text-2xl">
          Jobs & Semantic Screening
        </h1>
        <p className="text-xs text-slate-400 mt-0.5">
          Quản lý bản mô tả công việc (JD), nạp hồ sơ CV ẩn danh hóa PII và xếp hạng Top-K ứng viên (Module 1)
        </p>
      </header>

      {msg && (
        <div
          className={`rounded-md border px-4 py-3 text-xs flex items-center justify-between ${
            msgType === "error"
              ? "border-danger/40 bg-danger/10 text-danger-light"
              : "border-teal/40 bg-teal/10 text-teal-light"
          }`}
        >
          <span>{msg}</span>
          <button onClick={() => setMsg("")} className="text-slate-400 hover:text-white">
            ✕
          </button>
        </div>
      )}

      {/* Main Grid: Cột trái (Forms) - Cột phải (Danh sách & Kết quả) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-7">
        {/* Cột trái: 4 cols */}
        <div className="lg:col-span-5 space-y-5">
          <NewJobForm
            onCreated={(j) => {
              setJobs((p) => [j, ...p]);
              setSel(j);
              setResults([]);
              setMsg(`Đã tạo thành công vị trí: ${j.title}`);
              setMsgType("info");
            }}
          />

          <UploadCvForm
            jobId={sel?.job_id}
            jobTitle={sel?.title}
            onDone={(m, isErr) => {
              setMsg(m);
              setMsgType(isErr ? "error" : "info");
              if (!isErr && sel) pick(sel);
            }}
          />

          <BulkUploadForm
            jobId={sel?.job_id}
            jobTitle={sel?.title}
            onDone={(m, isErr) => {
              setMsg(m);
              setMsgType(isErr ? "error" : "info");
              if (!isErr && sel) pick(sel);
            }}
          />
        </div>

        {/* Cột phải: 7 cols */}
        <div className="lg:col-span-7 space-y-5">
          {/* Card danh sách Jobs */}
          <div className="rounded-lg border border-edge bg-panel overflow-hidden">
            <div className="px-5 py-3 border-b border-edge flex items-center justify-between bg-ink/30">
              <span className="text-xs font-semibold text-white">Vị trí tuyển dụng ({jobs.length})</span>
              <span className="text-[11px] text-slate-400">Chọn vị trí để xem kết quả sàng lọc</span>
            </div>

            <div className="max-h-52 overflow-y-auto divide-y divide-edge">
              {jobs.length === 0 ? (
                <div className="p-6 text-center text-xs text-slate-500">
                  Chưa có vị trí tuyển dụng nào. Hãy nhấn "Tạo vị trí tuyển dụng mới" ở cột trái.
                </div>
              ) : (
                jobs.map((j) => {
                  const isSelected = sel?.job_id === j.job_id;
                  return (
                    <button
                      key={j.job_id}
                      onClick={() => {
                        setMsg("");
                        pick(j);
                      }}
                      className={`w-full text-left px-5 py-3 transition-colors flex items-start justify-between gap-3 ${
                        isSelected
                          ? "bg-accent/15 border-l-2 border-accent-light"
                          : "hover:bg-panelLight/40"
                      }`}
                    >
                      <div className="min-w-0 flex-1">
                        <div
                          className={`text-xs font-semibold truncate ${
                            isSelected ? "text-accent-light" : "text-slate-200"
                          }`}
                        >
                          {j.title}
                        </div>
                        <div className="text-[11px] text-slate-400 truncate mt-0.5">
                          {j.required_skills ? `Kỹ năng: ${j.required_skills}` : j.description}
                        </div>
                      </div>

                      <div className="text-right shrink-0 font-mono text-[11px] text-slate-400">
                        <span>α={j.alpha_weight} / β={j.beta_weight}</span>
                      </div>
                    </button>
                  );
                })
              )}
            </div>
          </div>

          {/* Bảng kết quả Top-K Screening */}
          {sel ? (
            <div className="rounded-lg border border-edge bg-panel overflow-hidden shadow-sm">
              <div className="px-5 py-3.5 border-b border-edge flex items-center justify-between bg-ink/30">
                <div>
                  <div className="text-xs font-semibold text-white flex items-center gap-2">
                    <span>Xếp hạng Top-K ứng viên</span>
                    <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-panel border border-edge text-slate-300">
                      {sel.title}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    {rankerCfg?.rankers.find((r) => r.id === activeRanker)?.hint ||
                      "Thuật toán Greedy One-to-One Matching kết hợp SBERT Document Similarity"}
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <select
                    aria-label="Chọn model matching"
                    value={activeRanker}
                    disabled={screening || swapping}
                    onChange={(e) => handleSwapRanker(e.target.value)}
                    className="inp py-1.5 px-2.5 text-xs font-mono w-48"
                  >
                    {(rankerCfg?.rankers || [
                      { id: "greedy", label: "Greedy + SBERT", available: true },
                      { id: "neural", label: "Neural Ranker (CE)", available: true },
                      { id: "fsegnn-pjf", label: "FSE-GNN-PJF", available: false },
                      { id: "confit-v2", label: "ConFit v2", available: false },
                    ]).map((rk) => (
                      <option key={rk.id} value={rk.id}>
                        {rk.label} {rk.available ? "" : "(chưa có model)"}
                      </option>
                    ))}
                  </select>

                  <select
                    aria-label="Số lượng Top-K"
                    value={topK}
                    disabled={screening || swapping}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      setTopK(val);
                      setVisibleCount(val);
                    }}
                    className="inp py-1.5 px-2 text-xs font-mono w-24"
                  >
                    <option value={10}>Top 10</option>
                    <option value={20}>Top 20</option>
                    <option value={30}>Top 30</option>
                    {fullTopK && <option value={50}>Top 50</option>}
                    {fullTopK && <option value={100}>Top 100</option>}
                  </select>

                  <button
                    onClick={() => doScreening()}
                    disabled={screening || swapping}
                    className="btn-primary text-xs"
                  >
                  {screening ? (
                    <>
                      <svg className="w-3.5 h-3.5 animate-spin" viewBox="0 0 24 24" fill="none">
                        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                      </svg>
                      Đang xử lý…
                    </>
                  ) : (
                    <>
                      <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z" />
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                      </svg>
                      Chạy Screening
                    </>
                  )}
                  </button>
                </div>
              </div>

              <div className="divide-y divide-edge max-h-[30rem] overflow-y-auto">
                {results.length === 0 ? (
                  <div className="p-8 text-center text-xs text-slate-500 space-y-1">
                    <p>Chưa có kết quả sàng lọc cho vị trí này.</p>
                    <p>Hãy tải lên CV ở cột bên trái và nhấn nút "Chạy Screening" ở trên.</p>
                  </div>
                ) : (
                  results.slice(0, visibleCount).map((r, idx) => {
                    const sCv = r.s_cv_final ?? r.s_cv ?? 0;
                    return (
                      <div key={`${r.resume_id}-${idx}`} className="p-4 hover:bg-panelLight/30 transition-colors">
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex items-center gap-3">
                            <span className="w-7 h-7 rounded-md bg-accent/20 border border-accent/40 text-accent-light text-xs font-bold font-mono flex items-center justify-center shrink-0">
                              #{r.rank}
                            </span>
                            <div>
                              <div className="text-xs font-semibold text-white">
                                {r.full_name || r.original_filename || `Hồ sơ #${r.resume_id.slice(0, 8)}`}
                              </div>
                              {r.email && (
                                <div className="text-[11px] text-slate-400 font-mono">{r.email}</div>
                              )}
                            </div>
                          </div>

                          <div className="text-right">
                            <div className="text-sm font-bold font-mono text-teal-light">
                              {sCv.toFixed(3)}
                            </div>
                            <div className="text-[10px] text-slate-500">S_CV Final</div>
                          </div>
                        </div>

                        {/* Chi tiết điểm thành phần */}
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-3 pt-2.5 border-t border-edge/60 text-[11px] font-mono">
                          <div className="bg-ink/50 p-1.5 rounded border border-edge/50">
                            <span className="text-slate-500 block text-[10px]">SBERT Doc:</span>
                            <span className="text-slate-200">
                              {(r.s_cv_sbert ?? r.doc_sim ?? 0).toFixed(3)}
                            </span>
                          </div>
                          <div className="bg-ink/50 p-1.5 rounded border border-edge/50">
                            <span className="text-slate-500 block text-[10px]">Greedy Skill:</span>
                            <span className="text-slate-200">
                              {(r.s_cv_greedy ?? r.skill_coverage ?? 0).toFixed(3)}
                            </span>
                          </div>
                          <div className="bg-ink/50 p-1.5 rounded border border-edge/50">
                            <span className="text-slate-500 block text-[10px]">TF-IDF:</span>
                            <span className="text-slate-400">
                              {r.s_cv_tfidf != null ? r.s_cv_tfidf.toFixed(3) : "—"}
                            </span>
                          </div>
                          <div className="bg-ink/50 p-1.5 rounded border border-edge/50">
                            <span className="text-slate-500 block text-[10px]">ATS Keyword:</span>
                            <span className="text-slate-400">
                              {r.s_cv_keyword != null ? r.s_cv_keyword.toFixed(3) : "—"}
                            </span>
                          </div>
                        </div>

                        {/* Kỹ năng khớp (Matched skills) */}
                        {r.matched_skills && r.matched_skills.length > 0 && (
                          <div className="mt-2.5 flex flex-wrap gap-1.5">
                            <span className="text-[10px] text-slate-500 self-center mr-1">
                              Kỹ năng khớp ({r.matched_skills.length}):
                            </span>
                            {r.matched_skills.slice(0, 6).map((ms, idx) => (
                              <span
                                key={idx}
                                className="badge bg-ink border border-edge text-slate-300 text-[10px] font-mono"
                                title={`Tương đồng: ${ms.similarity.toFixed(2)}`}
                              >
                                {ms.jd_skill}
                                <span className="text-teal-light ml-0.5">
                                  ≈{Math.round(ms.similarity * 100)}%
                                </span>
                              </span>
                            ))}
                            {r.matched_skills.length > 6 && (
                              <span className="text-[10px] text-slate-500 self-center">
                                +{r.matched_skills.length - 6} khác
                              </span>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>

              {results.length > 0 && (
                <div className="px-5 py-3 border-t border-edge bg-ink/20 flex items-center justify-between gap-3">
                  <span className="text-[11px] font-mono text-slate-400">
                    Đang hiển thị {Math.min(visibleCount, results.length)} / {results.length} ứng viên
                    {!fullTopK ? " (Neural/FSE-GNN tối đa Top-30)" : ""}
                  </span>
                  <div className="flex items-center gap-2">
                    {visibleCount > 10 && (
                      <button
                        type="button"
                        onClick={() => {
                          setVisibleCount(10);
                          setTopK(10);
                        }}
                        className="btn-ghost text-xs py-1 px-2.5"
                      >
                        Thu gọn Top 10
                      </button>
                    )}
                    {(visibleCount < results.length ||
                      (fullTopK ? topK < 50 : topK < 30)) && (
                      <button
                        type="button"
                        onClick={handleShowMore}
                        disabled={screening}
                        className="btn-ghost text-xs py-1 px-3 border border-accent/40 text-accent-light hover:bg-accent/15"
                      >
                        {screening
                          ? "Đang tải thêm…"
                          : results.length > visibleCount
                          ? `Xem thêm (${results.length - visibleCount} ứng viên)`
                          : `Xem nhiều hơn (Top ${fullTopK ? (topK < 30 ? 30 : 50) : 30})`}
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-edge p-10 text-center text-xs text-slate-500">
              Chọn một vị trí công việc từ danh sách phía trên để xem và kích hoạt sàng lọc.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// -------------------------------------------------------------
// Component: Tạo vị trí tuyển dụng mới
// -------------------------------------------------------------
function NewJobForm({ onCreated }: { onCreated: (j: Job) => void }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [f, setF] = useState({
    title: "",
    description: "",
    required_skills: "",
    must_have_skills: "",
    nice_to_have: "",
    company_context: "",
    alpha: 0.6,
    beta: 0.4,
  });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!f.title.trim()) return;
    setBusy(true);
    try {
      const res = await createJob(f);
      onCreated(res);
      setOpen(false);
      setF({
        title: "",
        description: "",
        required_skills: "",
        must_have_skills: "",
        nice_to_have: "",
        company_context: "",
        alpha: 0.6,
        beta: 0.4,
      });
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="w-full rounded-lg border border-dashed border-edge hover:border-accent-light p-4 text-center transition-all duration-150 group"
      >
        <div className="flex items-center justify-center gap-2 text-xs font-medium text-slate-300 group-hover:text-accent-light">
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          Tạo Vị trí Tuyển dụng (Job Posting) Mới
        </div>
        <p className="text-[11px] text-slate-500 mt-1">
          Thiết lập yêu cầu kỹ năng, bối cảnh văn hóa & trọng số dung hợp α/β
        </p>
      </button>
    );
  }

  const update = (k: keyof typeof f) => (e: any) =>
    setF({ ...f, [k]: e.target.value });

  return (
    <form
      onSubmit={submit}
      className="rounded-lg border border-edge bg-panel p-5 space-y-3.5 shadow-sm"
    >
      <div className="flex items-center justify-between pb-2 border-b border-edge">
        <span className="text-xs font-semibold text-white">Tạo Job Description Mới</span>
        <button
          type="button"
          onClick={() => setOpen(false)}
          className="text-slate-400 hover:text-white text-xs"
        >
          Đóng
        </button>
      </div>

      <div className="space-y-1">
        <label className="text-[11px] text-slate-400 font-medium">Chức danh công việc *</label>
        <input
          className="inp"
          required
          placeholder="Ví dụ: Senior Machine Learning Engineer"
          value={f.title}
          onChange={update("title")}
        />
      </div>

      <div className="space-y-1">
        <label className="text-[11px] text-slate-400 font-medium">Mô tả công việc</label>
        <textarea
          className="inp h-16 resize-none"
          placeholder="Mô tả phạm vi trách nhiệm và yêu cầu cơ bản…"
          value={f.description}
          onChange={update("description")}
        />
      </div>

      <div className="space-y-1">
        <label className="text-[11px] text-slate-400 font-medium">
          Kỹ năng yêu cầu (phân cách bằng dấu phẩy)
        </label>
        <input
          className="inp"
          placeholder="Python, PyTorch, Docker, Kubernetes, CI/CD"
          value={f.required_skills}
          onChange={update("required_skills")}
        />
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div className="space-y-1">
          <label className="text-[11px] text-slate-400 font-medium">Must-have (Bắt buộc)</label>
          <input
            className="inp text-xs"
            placeholder="Kỹ năng hỏi trước"
            value={f.must_have_skills}
            onChange={update("must_have_skills")}
          />
        </div>
        <div className="space-y-1">
          <label className="text-[11px] text-slate-400 font-medium">Nice-to-have (Ưu tiên)</label>
          <input
            className="inp text-xs"
            placeholder="Kỹ năng hỏi thêm"
            value={f.nice_to_have}
            onChange={update("nice_to_have")}
          />
        </div>
      </div>

      <div className="space-y-1">
        <label className="text-[11px] text-slate-400 font-medium">
          Bối cảnh doanh nghiệp & Văn hóa (Company Context)
        </label>
        <textarea
          className="inp h-14 resize-none text-xs"
          placeholder="Văn hóa làm việc, phúc lợi, sứ mệnh nhóm (AI Interviewer sẽ trích xuất để đối thoại)"
          value={f.company_context}
          onChange={update("company_context")}
        />
      </div>

      {/* Trọng số Alpha / Beta */}
      <div className="p-3 bg-ink/50 rounded-md border border-edge text-xs space-y-2">
        <div className="flex justify-between text-slate-300 font-medium">
          <span>Trọng số dung hợp điểm tuyển dụng:</span>
          <span className="font-mono text-accent-light">
            α={f.alpha} / β={f.beta}
          </span>
        </div>
        <div className="flex gap-3 items-center">
          <label className="flex-1 text-[11px] text-slate-400">
            α (Trọng số Hồ sơ CV)
            <input
              type="number"
              step="0.05"
              min="0"
              max="1"
              className="inp mt-1 font-mono text-xs"
              value={f.alpha}
              onChange={(e) => {
                const val = parseFloat(e.target.value) || 0;
                const safeVal = Math.max(0, Math.min(1, val));
                setF({
                  ...f,
                  alpha: safeVal,
                  beta: Number((1 - safeVal).toFixed(2)),
                });
              }}
            />
          </label>

          <label className="flex-1 text-[11px] text-slate-400">
            β (Trọng số Phỏng vấn)
            <input
              type="number"
              className="inp mt-1 font-mono text-xs bg-ink/40 text-slate-400"
              value={f.beta}
              readOnly
            />
          </label>
        </div>
      </div>

      <div className="flex gap-2 pt-1">
        <button
          type="submit"
          disabled={busy || !f.title.trim()}
          className="btn-primary flex-1"
        >
          {busy ? "Đang tạo…" : "Lưu Vị trí Tuyển dụng"}
        </button>
        <button
          type="button"
          onClick={() => setOpen(false)}
          className="btn-ghost"
        >
          Hủy
        </button>
      </div>
    </form>
  );
}

// -------------------------------------------------------------
// Component: Tải lên CV đơn lẻ
// -------------------------------------------------------------
function UploadCvForm({
  jobId,
  jobTitle,
  onDone,
}: {
  jobId?: string;
  jobTitle?: string;
  onDone: (msg: string, isErr?: boolean) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");

  async function onFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      const r = await uploadResume(file, {
        full_name: name.trim() || undefined,
        email: email.trim() || undefined,
        job_id: jobId,
      });
      onDone(
        `Đã nạp thành công CV ${file.name} (ID: ${r.resume_id.slice(0, 8)})`,
        false
      );
      setName("");
      setEmail("");
    } catch (err: any) {
      onDone(err.message, true);
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  }

  return (
    <div className="rounded-lg border border-edge bg-panel p-5 space-y-3.5 shadow-sm">
      <div className="flex items-center justify-between pb-2 border-b border-edge">
        <div>
          <span className="text-xs font-semibold text-white">Nạp Hồ sơ CV (Đơn lẻ)</span>
          <p className="text-[11px] text-slate-400">
            {jobId ? (
              <>
                Gắn trực tiếp vào vị trí: <b className="text-slate-200">{jobTitle}</b>
              </>
            ) : (
              "Lưu vào kho hồ sơ chung"
            )}
          </p>
        </div>
        <span className="badge bg-teal-muted text-teal-light border border-teal/30">
          PII SHIELD
        </span>
      </div>

      <div className="grid grid-cols-2 gap-2.5">
        <input
          className="inp text-xs"
          placeholder="Họ và tên ứng viên"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <input
          className="inp text-xs"
          placeholder="Email liên hệ"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
      </div>

      <label
        className={`block rounded-md border border-dashed border-edge py-5 text-center transition-all duration-150 ${
          busy
            ? "opacity-50 cursor-not-allowed bg-ink/20"
            : "hover:border-accent-light hover:bg-panelLight/40 cursor-pointer"
        }`}
      >
        <div className="text-xs font-medium text-slate-300">
          {busy ? "Đang phân tích cú pháp & lọc PII…" : "Nhấp để chọn file CV (.pdf, .docx, .txt)"}
        </div>
        <div className="text-[10px] text-slate-500 mt-0.5">
          Tự động ẩn danh hóa tên, email, sđt trước khi vector hóa
        </div>
        <input
          type="file"
          className="hidden"
          accept=".pdf,.docx,.txt"
          onChange={onFile}
          disabled={busy}
        />
      </label>
    </div>
  );
}

// -------------------------------------------------------------
// Component: Tải lên hàng loạt CV (Bulk Upload)
// -------------------------------------------------------------
function BulkUploadForm({
  jobId,
  jobTitle,
  onDone,
}: {
  jobId?: string;
  jobTitle?: string;
  onDone: (msg: string, isErr?: boolean) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [detail, setDetail] = useState("");

  async function onFiles(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;
    setBusy(true);
    setDetail(`0/${files.length} hồ sơ…`);
    try {
      const r = await bulkUploadResumes(files, jobId, (done, total) => {
        setDetail(`Đang nạp ${done}/${total} hồ sơ…`);
      });
      const ok = r.uploaded;
      const fail = r.failed;
      const failedReasons = (r.results || [])
        .filter((x: any) => !x.ok)
        .slice(0, 3)
        .map((x: any) => `${x.file}: ${x.reason}`)
        .join("; ");
      setDetail(
        `${ok} thành công${fail > 0 ? ` · ${fail} thất bại (${failedReasons})` : ""}`
      );
      onDone(`Nạp hàng loạt: ${ok}/${files.length} hồ sơ hoàn tất`, fail > 0 && ok === 0);
    } catch (err: any) {
      onDone(err.message, true);
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  }

  return (
    <div className="rounded-lg border border-edge bg-panel p-5 space-y-3.5 shadow-sm">
      <div className="flex items-center justify-between pb-2 border-b border-edge">
        <div>
          <span className="text-xs font-semibold text-white">Nạp Hàng loạt CV (Bulk Ingestion)</span>
          <p className="text-[11px] text-slate-400">
            Tải nhiều file một lần phục vụ đánh giá quy mô lớn
          </p>
        </div>
        <span className="text-[10px] font-mono text-slate-400">R1 PIPELINE</span>
      </div>

      <label
        className={`block rounded-md border border-dashed border-edge py-5 text-center transition-all duration-150 ${
          busy
            ? "opacity-50 cursor-not-allowed bg-ink/20"
            : "hover:border-accent-light hover:bg-panelLight/40 cursor-pointer"
        }`}
      >
        <div className="text-xs font-medium text-slate-300">
          {busy ? "Đang xử lý gói file…" : "Chọn nhiều tệp (.pdf, .docx, .txt)"}
        </div>
        <div className="text-[10px] text-slate-500 mt-0.5">
          Tối đa hàng chục hồ sơ song song
        </div>
        <input
          type="file"
          className="hidden"
          multiple
          accept=".pdf,.docx,.txt"
          onChange={onFiles}
          disabled={busy}
        />
      </label>

      {detail && (
        <div className="text-[11px] font-mono text-teal-light text-center">
          {detail}
        </div>
      )}
    </div>
  );
}
