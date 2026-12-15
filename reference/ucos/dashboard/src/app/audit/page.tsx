"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, ScrollText } from "lucide-react";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
type Event = { id: string; event_type: string; target_type: string; target_id: string; payload: Record<string, unknown>; created_at: string };

export default function AuditPage() {
  const [events, setEvents] = useState<Event[]>([]);
  const [message, setMessage] = useState("");
  const load = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/api/audit?limit=200`, { cache: "no-store" });
      if (!response.ok) throw new Error();
      setEvents(await response.json()); setMessage("");
    } catch { setMessage("Chưa kết nối được backend tại 127.0.0.1:8000."); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  return <main className="min-h-screen px-6 py-8 md:px-10 md:py-10"><div className="mx-auto max-w-5xl">
    <Link href="/" className="inline-flex items-center gap-2 text-sm text-[#73786f] hover:text-[#336b52]"><ArrowLeft size={16} />Tổng quan</Link>
    <div className="mt-6 flex items-end justify-between gap-4"><div><p className="text-xs font-medium uppercase tracking-[0.14em] text-[#73786f]">Audit log</p><h1 className="mt-2 text-3xl font-semibold tracking-tight">Nhật ký hoạt động</h1><p className="mt-2 text-sm text-[#73786f]">Lịch sử các thao tác nghiệp vụ trên workspace local.</p></div><div className="grid size-11 place-items-center rounded-xl bg-[#e8f0eb] text-[#336b52]"><ScrollText size={20} /></div></div>
    {message && <p role="status" className="mt-5 rounded-lg bg-white px-4 py-3 text-sm text-[#62675f]">{message}</p>}
    <section className="mt-6 rounded-xl border border-[#e6e8e2] bg-white p-2"><div className="divide-y divide-[#eceee9]">{events.length === 0 ? <p className="py-10 text-center text-sm text-[#73786f]">Chưa có sự kiện.</p> : events.map((event) => <details key={event.id} className="px-4 py-3"><summary className="flex cursor-pointer flex-wrap items-center justify-between gap-3"><span className="text-sm font-medium">{event.event_type}</span><span className="text-xs text-[#73786f]">{new Date(event.created_at).toLocaleString("vi-VN")}</span></summary><p className="mt-2 text-xs text-[#73786f]">{event.target_type} · {event.target_id}</p><pre className="mt-2 overflow-auto rounded bg-[#f7f8f5] p-3 text-[11px] leading-5">{JSON.stringify(event.payload, null, 2)}</pre></details>)}</div></section>
  </div></main>;
}
