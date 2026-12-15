"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { ArrowLeft, BookOpenCheck, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
type Source = { id: string; title: string; url: string; evidence_note: string; accessed_at: string };
type Opportunity = { id: string; name: string; hypothesis: string; weighted_score: number; evidence_source_ids: string[] };
const scoreFields = [
  { key: "demand_score", label: "Nhu cầu" },
  { key: "competition_score", label: "Mức hấp dẫn cạnh tranh (điểm cao = cạnh tranh thấp hơn)" },
  { key: "profitability_score", label: "Khả năng sinh lời" },
  { key: "producibility_score", label: "Khả năng sản xuất" },
  { key: "scalability_score", label: "Khả năng mở rộng" },
] as const;

export default function ResearchPage() {
  const [sources, setSources] = useState<Source[]>([]);
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [evidenceNote, setEvidenceNote] = useState("");
  const [name, setName] = useState("");
  const [hypothesis, setHypothesis] = useState("");
  const [scores, setScores] = useState<Record<string, string>>({ demand_score: "50", competition_score: "50", profitability_score: "50", producibility_score: "50", scalability_score: "50" });
  const [selectedSources, setSelectedSources] = useState<string[]>([]);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const [sourcesResponse, opportunitiesResponse] = await Promise.all([
        fetch(`${API_URL}/api/research/sources`, { cache: "no-store" }),
        fetch(`${API_URL}/api/research/opportunities`, { cache: "no-store" }),
      ]);
      if (!sourcesResponse.ok || !opportunitiesResponse.ok) throw new Error();
      setSources(await sourcesResponse.json());
      setOpportunities(await opportunitiesResponse.json());
      setMessage("");
    } catch { setMessage("Chưa kết nối được backend tại 127.0.0.1:8000."); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function addSource(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const response = await fetch(`${API_URL}/api/research/sources`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, url, evidence_note: evidenceNote, source_type: "MANUAL" }),
    });
    const result = await response.json();
    if (!response.ok) { setMessage(result.detail ?? "Không lưu được nguồn"); return; }
    setTitle(""); setUrl(""); setEvidenceNote("");
    setMessage("Đã lưu nguồn nghiên cứu."); await load(); setMessage("Đã lưu nguồn nghiên cứu.");
  }

  async function addOpportunity(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const numericScores = Object.fromEntries(Object.entries(scores).map(([key, value]) => [key, Number(value)]));
    const response = await fetch(`${API_URL}/api/research/opportunities`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, hypothesis, ...numericScores, evidence_source_ids: selectedSources }),
    });
    const result = await response.json();
    if (!response.ok) { setMessage(result.detail ?? "Không lưu được cơ hội"); return; }
    setName(""); setHypothesis(""); setSelectedSources([]);
    setMessage(`Đã lưu cơ hội với điểm ${result.weighted_score}/100.`); await load();
  }

  function toggleSource(id: string) {
    setSelectedSources((current) => current.includes(id) ? current.filter((sourceId) => sourceId !== id) : [...current, id]);
  }

  return (
    <main className="min-h-screen px-6 py-8 md:px-10 md:py-10"><div className="mx-auto max-w-5xl">
      <Link href="/" className="inline-flex items-center gap-2 text-sm text-[#73786f] hover:text-[#336b52]"><ArrowLeft size={16} />Tổng quan</Link>
      <div className="mt-6 flex items-end justify-between gap-4"><div><p className="text-xs font-medium uppercase tracking-[0.14em] text-[#73786f]">Research & intelligence</p><h1 className="mt-2 text-3xl font-semibold tracking-tight">Nghiên cứu</h1><p className="mt-2 text-sm text-[#73786f]">Ghi nguồn bằng chứng thủ công và chấm điểm cơ hội bằng công thức minh bạch.</p></div><div className="grid size-11 place-items-center rounded-xl bg-[#e8f0eb] text-[#336b52]"><BookOpenCheck size={20} /></div></div>
      {message && <p role="status" className="mt-5 rounded-lg bg-white px-4 py-3 text-sm text-[#62675f]">{message}</p>}
      <div className="mt-6 grid gap-5 lg:grid-cols-2">
        <section className="rounded-xl border border-[#e6e8e2] bg-white p-6"><h2 className="text-sm font-semibold">Thêm nguồn bằng chứng</h2><form onSubmit={addSource} className="mt-4 grid gap-3">
          <label className="grid gap-1 text-sm font-medium">Tên nguồn<input required maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label>
          <label className="grid gap-1 text-sm font-medium">URL, nếu có<input type="url" maxLength={2000} value={url} onChange={(e) => setUrl(e.target.value)} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label>
          <label className="grid gap-1 text-sm font-medium">Ghi chú / số liệu đã quan sát<textarea required rows={3} maxLength={10000} value={evidenceNote} onChange={(e) => setEvidenceNote(e.target.value)} className="rounded-lg border border-[#dfe3dc] px-3 py-2 text-sm font-normal" /></label>
          <div><Button><Plus size={15} />Lưu nguồn</Button></div>
        </form><div className="mt-5 space-y-2">{sources.slice(0, 5).map((source) => <div key={source.id} className="border-t border-[#eceee9] pt-2"><p className="text-xs font-medium">{source.title}</p><p className="mt-1 line-clamp-2 text-[11px] leading-4 text-[#73786f]">{source.evidence_note}</p>{source.url && <a className="mt-1 block truncate text-[11px] text-[#336b52]" href={source.url} target="_blank" rel="noreferrer">{source.url}</a>}</div>)}</div></section>
        <section className="rounded-xl border border-[#e6e8e2] bg-white p-6"><h2 className="text-sm font-semibold">Chấm điểm cơ hội</h2><p className="mt-1 text-xs leading-5 text-[#73786f]">Trọng số: nhu cầu 25%, cạnh tranh 20%, sinh lời 25%, sản xuất 15%, mở rộng 15%. Điểm xếp hạng không phải xác suất bán hàng.</p><form onSubmit={addOpportunity} className="mt-4 grid gap-3">
          <label className="grid gap-1 text-sm font-medium">Tên cơ hội<input required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label>
          <label className="grid gap-1 text-sm font-medium">Giả thuyết<textarea rows={2} maxLength={5000} value={hypothesis} onChange={(e) => setHypothesis(e.target.value)} className="rounded-lg border border-[#dfe3dc] px-3 py-2 text-sm font-normal" /></label>
          <div className="grid gap-3 sm:grid-cols-2">{scoreFields.map((field) => <label key={field.key} className="grid gap-1 text-xs font-medium">{field.label}<input type="number" min="0" max="100" step="1" required value={scores[field.key]} onChange={(e) => setScores({ ...scores, [field.key]: e.target.value })} className="h-9 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label>)}</div>
          <fieldset><legend className="mb-2 text-xs font-medium">Gắn nguồn bằng chứng</legend>{sources.length === 0 ? <p className="text-xs text-[#8a8f86]">Thêm nguồn trước để liên kết bằng chứng.</p> : <div className="max-h-28 space-y-1 overflow-auto">{sources.map((source) => <label key={source.id} className="flex items-center gap-2 text-xs text-[#62675f]"><input type="checkbox" checked={selectedSources.includes(source.id)} onChange={() => toggleSource(source.id)} />{source.title}</label>)}</div>}</fieldset>
          <div><Button><Plus size={15} />Lưu cơ hội</Button></div>
        </form></section>
      </div>
      <section className="mt-6 rounded-xl border border-[#e6e8e2] bg-white p-6"><h2 className="text-sm font-semibold">Cơ hội đã chấm</h2><div className="mt-3 divide-y divide-[#eceee9]">{opportunities.length === 0 ? <p className="py-6 text-center text-sm text-[#73786f]">Chưa có cơ hội nào.</p> : opportunities.map((item) => <div key={item.id} className="flex items-center justify-between gap-4 py-3"><div><p className="text-sm font-medium">{item.name}</p><p className="mt-1 text-xs text-[#73786f]">{item.evidence_source_ids.length} nguồn liên kết</p></div><span className="rounded-full bg-[#edf3ee] px-3 py-1.5 text-sm font-semibold text-[#336b52]">{item.weighted_score}/100</span></div>)}</div></section>
    </div></main>
  );
}
