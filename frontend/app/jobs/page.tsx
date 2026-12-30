"use client";
import { useEffect, useState } from "react";
import {
  listJobs, createJob, setJobStatus, uploadResume, runScreening, getScreening, bulkUploadResumes, getRankerConfig, setRankerConfig,
} from "@/lib/api";
import { useUser } from "@/components/AppShell";
import { Field, Loading, Modal, Notice, PageHeader, Spinner, score } from "@/components/ui";
import type { Job, ScreeningResult, RankerConfig } from "@/lib/types";

const percent = (x: number) => `${Math.round(x * 100)}%`;

export default function JobsPage() {
  const isAdmin = useUser()?.role === "admin";
  const [jobs, setJobs] = useState<Job[]>([]);
  const [tab, setTab] = useState<"open" | "closed">("open");
  const [selectedId, setSelectedId] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(true);
  const [results, setResults] = useState<ScreeningResult[]>([]);
  const [screening, setScreening] = useState(false);
  const [creating, setCreating] = useState(false);
  const [msg, setMsg] = useState("");
  const [isError, setIsError] = useState(false);
  const [rankerCfg, setRankerCfg] = useState<RankerConfig | null>(null);
  const [activeRanker, setActiveRanker] = useState("confit-v2");
  const [swapping, setSwapping] = useState(false);
  const [topK, setTopK] = useState(10);
  const [visibleCount, setVisibleCount] = useState(10);
  const fullTopK = activeRanker === "greedy" || activeRanker === "confit-v2"; // Neural/FSE-GNN chỉ chấm Top-30

  function say(text: string, error = false) {
    setMsg(text);
    setIsError(error);
  }

  useEffect(() => {
    getRankerConfig().then((rc) => { setRankerCfg(rc); setActiveRanker(rc.ranker); }).catch(() => {});
    listJobs().then(setJobs).catch((e) => say(e.message, true)).finally(() => setLoading(false));
  }, []);

  const closed = tab === "closed";
  const filtered = jobs.filter(j => j.status === tab);
  const sel = filtered.find(j => j.job_id === selectedId) ?? filtered[0];
  const busy = saving || screening || swapping;

  useEffect(() => {
    let active = true;
    setResults([]);
    setVisibleCount(10);
    setTopK(10);
    if (sel) {
      getScreening(sel.job_id)
        .then(r => { if (active) setResults(r.results || []); })
        .catch(e => { if (active) say(e.message, true); });
    }
    return () => { active = false; };
  }, [sel]);

  async function changeStatus() {
    if (!sel || busy) return;
    setConfirming(false);
    setSaving(true);
    try {
      const next = closed ? "open" : "closed";
      const updated = await setJobStatus(sel.job_id, next);
      setJobs(prev => prev.map(j => j.job_id === updated.job_id ? updated : j));
      setTab(next);
      setSelectedId(updated.job_id);
      say(closed ? `Đã mở lại vị trí ${updated.title}.` : `Đã đóng tuyển dụng cho vị trí ${updated.title}.`);
    } catch (e: any) {
      say(e.message, true);
    } finally {
      setSaving(false);
    }
  }

  async function swapRanker(next: string) {
    if (!isAdmin) {
      // Model mặc định của hệ thống do Admin đặt; HR chỉ chọn cho lần xếp hạng của mình.
      setActiveRanker(next);
      return;
    }
    setSwapping(true);
    setMsg("");
    try {
      const updated = await setRankerConfig({ ranker: next });
      setRankerCfg(updated);
      setActiveRanker(updated.ranker);
      const label = updated.rankers.find((r) => r.id === updated.ranker)?.label || updated.ranker;
      say(updated.available ? `Đã chuyển sang mô hình ${label}.` : `Đã chọn ${label} nhưng máy chủ chưa có tệp mô hình.`, !updated.available);
    } catch (e: any) {
      say(e.message, true);
    } finally {
      setSwapping(false);
    }
  }

  async function doScreening(k = topK) {
    if (!sel || closed) return;
    setScreening(true);
    setMsg("");
    try {
      const r = await runScreening(sel.job_id, k, true, activeRanker);
      setResults(r.results || []);
      setVisibleCount(k);
      say(`Đã xếp hạng ${r.count ?? r.results?.length ?? 0} CV cho vị trí ${sel.title}.`);
    } catch (e: any) {
      say(e.message, true);
    }
    setScreening(false);
  }

  async function showMore() {
    const next = fullTopK && topK >= 30 ? 50 : 30;
    setTopK(next);
    if (results.length > visibleCount) setVisibleCount(Math.max(visibleCount + 20, next));
    else await doScreening(next);
  }

  const rankers = rankerCfg?.rankers.length ? rankerCfg.rankers : [{ id: "confit-v2", label: "ConFit v2", hint: "", available: true }];
  const canGrow = visibleCount < results.length || (!closed && topK < (fullTopK ? 50 : 30));

  return (
    <div className="page">
      <PageHeader title="Xếp hạng CV">
        <button type="button" className="btn-primary" disabled={busy || loading} onClick={() => setCreating(true)}>Tạo vị trí mới</button>
      </PageHeader>

      <div className="flex flex-wrap gap-1 border-b border-edge" role="group" aria-label="Trạng thái tuyển dụng">
        {(["open", "closed"] as const).map(status => (
          <button key={status} type="button" aria-pressed={tab === status} disabled={busy || loading}
            onClick={() => { setTab(status); setSelectedId(""); setMsg(""); }}
            className={`flex items-center gap-2 border-b-2 px-3 py-3 font-medium ${
              tab === status ? "border-accent text-accent-light" : "border-transparent text-slate-400 hover:text-strong"}`}>
            {status === "open" ? "Đang tuyển" : "Đã đóng"}
            <span className="rounded-full bg-panel px-2 text-xs tabular-nums">{jobs.filter(j => j.status === status).length}</span>
          </button>
        ))}
      </div>

      {confirming && sel && (
        <Modal title="Đóng tuyển dụng?" onClose={() => setConfirming(false)}>
          <p className="break-words">Vị trí <strong>{sel.title}</strong> sẽ ngừng nhận CV, xếp hạng và tạo phiên phỏng vấn mới.</p>
          <p>Ứng viên vẫn có thể hoàn thành phiên đã tạo. CV, bảng xếp hạng và báo cáo được giữ lại. Bạn có thể mở lại vị trí trong mục Đã đóng.</p>
          <div className="flex flex-wrap justify-end gap-2">
            <button className="btn-ghost" onClick={() => setConfirming(false)}>Hủy</button>
            <button className="btn-primary" onClick={changeStatus}>Đóng tuyển dụng</button>
          </div>
        </Modal>
      )}
      {msg && <Notice error={isError} onClose={() => setMsg("")}>{msg}</Notice>}

      {creating && (
        <NewJobForm onClose={() => setCreating(false)} onCreated={(j) => {
          setJobs((p) => [j, ...p]);
          setTab("open");
          setSelectedId(j.job_id);
          setResults([]);
          setCreating(false);
          say(`Đã tạo vị trí ${j.title}.`);
        }} />
      )}

      {loading ? <Loading>Đang tải vị trí…</Loading> : !sel ? (
        <p className="card p-10 text-center text-slate-400">{closed ? "Chưa có vị trí nào đã đóng." : "Chưa có vị trí đang tuyển. Hãy tạo vị trí mới hoặc mở lại vị trí đã đóng."}</p>
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-[13rem_minmax(0,1fr)]">
          <nav aria-label="Vị trí tuyển dụng" className="card max-h-72 overflow-y-auto p-2 lg:max-h-[36rem]">
            <p className="px-3 py-2 text-xs text-slate-400">{filtered.length} vị trí</p>
            {filtered.map((j) => (
              <button key={j.job_id} type="button" aria-current={sel.job_id === j.job_id} disabled={busy} onClick={() => { setMsg(""); setSelectedId(j.job_id); }}
                className={`block w-full rounded-md px-3 py-2 text-left ${
                  sel.job_id === j.job_id ? "bg-accent-muted font-semibold text-accent-light" : "hover:bg-panelLight"}`}>
                <span className="block break-words">{j.title}</span>
              </button>
            ))}
          </nav>

          <div className="min-w-0 space-y-6">
            <section className="card p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="min-w-0 break-words text-lg font-semibold text-strong">{sel.title}</h2>
                <button type="button" disabled={busy} className={closed ? "btn-primary" : "btn-ghost"}
                  onClick={() => closed ? changeStatus() : setConfirming(true)}>
                  {saving ? "Đang lưu…" : closed ? "Mở lại" : "Đóng tuyển dụng"}
                </button>
              </div>
              {sel.required_skills && <p className="mt-1 text-slate-300">Kỹ năng yêu cầu: {sel.required_skills}</p>}
              <p className="mt-1 text-xs text-slate-400">
                Điểm tổng gồm {percent(sel.alpha_weight)} điểm CV và {percent(sel.beta_weight)} điểm phỏng vấn.
              </p>
              {!closed && <AddCv key={sel.job_id} job={sel} onDone={say} />}
            </section>

            <section className="card">
              <div className="space-y-4 border-b border-edge p-5">
                <h2 className="text-base font-semibold text-strong">Bảng xếp hạng</h2>
                {!closed && <>
                <div className="flex flex-wrap items-end gap-3">
                  <Field label="Mô hình" className="min-w-[12rem] flex-1">
                    <select aria-label="Chọn mô hình xếp hạng" value={activeRanker} disabled={screening || swapping}
                      onChange={(e) => swapRanker(e.target.value)} className="inp">
                      {rankers.map((rk) => <option key={rk.id} value={rk.id}>{rk.label}{rk.available ? "" : " (chưa có mô hình)"}</option>)}
                    </select>
                  </Field>
                  <Field label="Số CV" className="w-28">
                    <select aria-label="Số lượng Top-K" value={topK} disabled={screening || swapping} className="inp"
                      onChange={(e) => { setTopK(+e.target.value); setVisibleCount(+e.target.value); }}>
                      {(fullTopK ? [10, 20, 30, 50, 100] : [10, 20, 30]).map((k) => <option key={k} value={k}>Top {k}</option>)}
                    </select>
                  </Field>
                  <button type="button" onClick={() => doScreening()} disabled={screening || swapping} className="btn-primary">
                    {screening ? <><Spinner /> Đang xếp hạng…</> : "Xếp hạng"}
                  </button>
                </div>
                <p className="text-xs text-slate-400">{rankers.find((r) => r.id === activeRanker)?.hint}</p>
                </>}
              </div>

              {results.length === 0 ? (
                <p className="p-10 text-center text-slate-400">{closed ? "Không có kết quả xếp hạng đã lưu." : "Vị trí này chưa có kết quả. Thêm CV rồi bấm Xếp hạng."}</p>
              ) : (
                <ol className="divide-y divide-edge">
                  {results.slice(0, visibleCount).map((r) => <Row key={r.resume_id} r={r} />)}
                </ol>
              )}

              {results.length > 0 && (
                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-edge px-5 py-3 text-slate-400">
                  <span>Đang hiện {Math.min(visibleCount, results.length)} trong {results.length} CV</span>
                  <div className="flex gap-2">
                    {visibleCount > 10 && (
                      <button type="button" className="btn-ghost" onClick={() => { setVisibleCount(10); setTopK(10); }}>Chỉ hiện 10</button>
                    )}
                    {canGrow && (
                      <button type="button" className="btn-ghost" onClick={showMore} disabled={screening}>
                        {results.length > visibleCount ? "Hiện thêm" : `Xếp hạng Top ${fullTopK && topK >= 30 ? 50 : 30}`}
                      </button>
                    )}
                  </div>
                </div>
              )}
            </section>
          </div>
        </div>
      )}
    </div>
  );
}

function Row({ r }: { r: ScreeningResult }) {
  const final = r.s_cv_final ?? r.s_cv ?? 0;
  const skills = r.matched_skills || [];
  return (
    <li className="grid grid-cols-[2rem_minmax(0,1fr)_auto] gap-x-3 px-5 py-4 sm:grid-cols-[2rem_minmax(0,1fr)_9rem]">
      <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-accent-muted font-semibold tabular-nums text-accent-light">{r.rank}</span>
      <div className="min-w-0">
        <p className="break-words font-medium text-strong">{r.full_name || r.original_filename || `CV ${r.resume_id.slice(0, 8)}`}</p>
        {r.email && <p className="break-words text-xs text-slate-400">{r.email}</p>}
        {r.injection_excerpt && (
          <p className="mt-1 break-words text-xs text-amber-light">CV có đoạn giống lệnh cho AI, cần HR xem lại: “{r.injection_excerpt}”</p>
        )}
      </div>
      <div className="text-right">
        <p className="text-base font-semibold tabular-nums text-strong">{score(final)}</p>
        <div className="ml-auto mt-1 hidden h-2 w-full overflow-hidden rounded-full bg-edge sm:block" aria-hidden="true">
          <div className="h-full bg-accent" style={{ width: percent(Math.max(0, Math.min(1, final))) }} />
        </div>
      </div>
      <details className="col-start-2 col-end-4 mt-2 text-xs text-slate-400">
        <summary className="hover:text-strong">
          {skills.length ? `Khớp ${skills.length} kỹ năng: ${skills.slice(0, 5).map((s) => s.jd_skill).join(", ")}${skills.length > 5 ? "…" : ""}` : "Xem điểm thành phần"}
        </summary>
        <dl className="mt-3 grid grid-cols-2 gap-3 rounded-md bg-panelLight p-3 sm:grid-cols-4">
          {([["Nội dung (SBERT)", r.s_cv_sbert ?? r.doc_sim], ["Kỹ năng (Greedy)", r.s_cv_greedy ?? r.skill_coverage],
            ["TF-IDF", r.s_cv_tfidf], ["Từ khóa", r.s_cv_keyword]] as const).map(([label, value]) => (
            <div key={label}><dt>{label}</dt><dd className="text-sm font-medium tabular-nums text-strong">{score(value)}</dd></div>
          ))}
        </dl>
        {skills.length > 0 && (
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {skills.map((s, i) => (
              <li key={i} className="badge bg-panelLight text-slate-300" title={`Trong CV: ${s.cv_skill}`}>{s.jd_skill} {percent(s.similarity)}</li>
            ))}
          </ul>
        )}
      </details>
    </li>
  );
}

function NewJobForm({ onCreated, onClose }: { onCreated: (j: Job) => void; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [f, setF] = useState({
    title: "", description: "", required_skills: "", must_have_skills: "", nice_to_have: "", company_context: "", alpha: 0.6, beta: 0.4,
  });
  const text = (k: "title" | "description" | "required_skills" | "must_have_skills" | "nice_to_have" | "company_context") => ({
    className: "inp", value: f[k], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value }),
  });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!f.title.trim()) return;
    setBusy(true);
    try {
      onCreated(await createJob(f));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Không tạo được vị trí.");
      setBusy(false);
    }
  }

  return (
    <Modal title="Tạo vị trí tuyển dụng" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {err && <Notice error>{err}</Notice>}
        <Field label="Tên vị trí"><input required placeholder="Senior Machine Learning Engineer" {...text("title")} /></Field>
        <Field label="Mô tả công việc"><textarea rows={3} {...text("description")} /></Field>
        <Field label="Kỹ năng yêu cầu" hint="Cách nhau bằng dấu phẩy"><input placeholder="Python, PyTorch, Docker" {...text("required_skills")} /></Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Kỹ năng bắt buộc" hint="Ưu tiên khi đặt câu hỏi"><input {...text("must_have_skills")} /></Field>
          <Field label="Kỹ năng ưu tiên" hint="Ưu tiên sau kỹ năng bắt buộc"><input {...text("nice_to_have")} /></Field>
        </div>
        <Field label="Giới thiệu công ty" hint="Thông tin dùng để soạn câu hỏi phỏng vấn"><textarea rows={2} {...text("company_context")} /></Field>
        <Field label={`Tỷ trọng điểm: CV ${percent(f.alpha)}, phỏng vấn ${percent(f.beta)}`}>
          <input type="range" min="0" max="1" step="0.05" value={f.alpha} className="w-full accent-[rgb(var(--accent))]"
            onChange={(e) => setF({ ...f, alpha: +e.target.value, beta: Number((1 - +e.target.value).toFixed(2)) })} />
        </Field>
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="btn-ghost">Hủy</button>
          <button type="submit" disabled={busy || !f.title.trim()} className="btn-primary">{busy ? "Đang tạo…" : "Tạo vị trí"}</button>
        </div>
      </form>
    </Modal>
  );
}

const FORMATS = ".pdf,.docx,.txt";

function AddCv({ job, onDone }: { job: Job; onDone: (msg: string, error?: boolean) => void }) {
  const [busy, setBusy] = useState<"" | "one" | "many">("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [detail, setDetail] = useState("");

  async function one(e: React.ChangeEvent<HTMLInputElement>) {
    const input = e.target, file = input.files?.[0];
    if (!file) return;
    setBusy("one");
    try {
      const added = await uploadResume(file, { full_name: name.trim() || undefined, email: email.trim() || undefined, job_id: job.job_id });
      onDone(`Đã thêm CV ${file.name}.${added.injection_excerpt ? ` CV có đoạn giống lệnh cho AI, cần HR xem lại: “${added.injection_excerpt}”` : ""}`);
      setName("");
      setEmail("");
    } catch (err: any) {
      onDone(err.message, true);
    }
    setBusy("");
    input.value = "";
  }

  async function many(e: React.ChangeEvent<HTMLInputElement>) {
    const input = e.target, files = Array.from(input.files || []);
    if (!files.length) return;
    setBusy("many");
    setDetail(`Đang thêm 0/${files.length} CV…`);
    try {
      const r = await bulkUploadResumes(files, job.job_id, (done, total) => setDetail(`Đang thêm ${done}/${total} CV…`));
      const reasons = (r.results || []).filter((x: any) => !x.ok).slice(0, 3).map((x: any) => `${x.file}: ${x.reason}`).join("; ");
      setDetail(r.failed > 0 ? `${r.failed} CV bị lỗi (${reasons})` : "");
      const suspicious = (r.results || []).filter((x: any) => x.injection_excerpt).map((x: any) => x.file);
      onDone(`Đã thêm ${r.uploaded}/${files.length} CV.${suspicious.length ? ` ${suspicious.length} CV có đoạn giống lệnh cho AI, cần HR xem lại: ${suspicious.slice(0, 5).join(", ")}${suspicious.length > 5 ? "…" : ""}.` : ""}`, r.failed > 0 && r.uploaded === 0);
    } catch (err: any) {
      setDetail("");
      onDone(err.message, true);
    }
    setBusy("");
    input.value = "";
  }

  return (
    <div className="mt-5 grid gap-5 border-t border-edge pt-5 sm:grid-cols-2">
      <div className="flex flex-col gap-3">
        <h3 className="font-medium text-strong">Thêm một CV</h3>
        <input className="inp" aria-label="Họ tên ứng viên" placeholder="Họ tên ứng viên" value={name} onChange={(e) => setName(e.target.value)} />
        <input className="inp" aria-label="Email ứng viên" placeholder="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <FileButton busy={!!busy} label={busy === "one" ? "Đang đọc CV…" : "Chọn tệp CV"} onChange={one} />
      </div>
      <div className="flex flex-col gap-3">
        <h3 className="font-medium text-strong">Thêm nhiều CV</h3>
        <p className="text-slate-400">
          Định dạng hỗ trợ: PDF, DOCX, TXT. Tên, email và số điện thoại trong nội dung CV được che trước khi chấm.
        </p>
        {detail && <p role="status" className="break-words text-xs text-slate-300">{detail}</p>}
        <FileButton busy={!!busy} multiple label={busy === "many" ? "Đang thêm…" : "Chọn nhiều tệp"} onChange={many} />
      </div>
    </div>
  );
}

function FileButton({ busy, label, multiple, onChange }: {
  busy: boolean; label: string; multiple?: boolean; onChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
}) {
  return (
    <label className={`btn-ghost mt-auto w-full focus-within:outline focus-within:outline-2 focus-within:outline-accent-light ${busy ? "cursor-not-allowed opacity-50" : "cursor-pointer"}`}>
      {label}
      <input type="file" className="sr-only" accept={FORMATS} multiple={multiple} onChange={onChange} disabled={busy} />
    </label>
  );
}
