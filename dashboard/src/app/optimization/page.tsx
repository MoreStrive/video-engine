"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Lightbulb } from "lucide-react";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
type Recommendation = { id: string; priority: string; rule: string; title: string; reason: string; href: string };

export default function OptimizationPage() {
  const [items, setItems] = useState<Recommendation[]>([]); const [message, setMessage] = useState("");
  const load = useCallback(async () => { try { const r = await fetch(`${API_URL}/api/optimization/recommendations`, { cache: "no-store" }); if (!r.ok) throw new Error(); setItems(await r.json()); } catch { setMessage("Chưa kết nối được backend tại 127.0.0.1:8000."); } }, []);
  useEffect(() => { void load(); }, [load]);
  return <main className="min-h-screen px-6 py-8 md:px-10 md:py-10"><div className="mx-auto max-w-5xl"><Link href="/" className="inline-flex items-center gap-2 text-sm text-[#73786f]"><ArrowLeft size={16}/>Tổng quan</Link><div className="mt-6 flex items-end justify-between"><div><p className="text-xs font-medium uppercase tracking-[0.14em] text-[#73786f]">Rule-based</p><h1 className="mt-2 text-3xl font-semibold">Gợi ý tối ưu</h1><p className="mt-2 text-sm text-[#73786f]">Gợi ý minh bạch theo trạng thái workflow, không dùng AI.</p></div><div className="grid size-11 place-items-center rounded-xl bg-[#e8f0eb] text-[#336b52]"><Lightbulb size={20}/></div></div>{message && <p role="status" className="mt-5 rounded-lg bg-white px-4 py-3 text-sm">{message}</p>}<section className="mt-6 space-y-3">{items.length===0 ? <div className="rounded-xl border border-[#e6e8e2] bg-white p-8 text-center text-sm text-[#73786f]">Chưa có gợi ý. Tạo sản phẩm để bắt đầu theo dõi.</div> : items.map(item=><article key={item.id} className="rounded-xl border border-[#e6e8e2] bg-white p-5"><div className="flex flex-wrap items-center justify-between gap-3"><Link href={item.href} className="font-semibold text-[#28583f] hover:underline">{item.title}</Link><span className="rounded-full bg-[#f0f3ee] px-3 py-1 text-xs">Ưu tiên {item.priority}</span></div><p className="mt-3 text-sm text-[#62675f]">{item.reason}</p><p className="mt-3 text-xs text-[#92968f]">Quy tắc: {item.rule}</p></article>)}</section></div></main>;
}
