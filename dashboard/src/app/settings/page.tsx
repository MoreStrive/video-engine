"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Settings2 } from "lucide-react";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
type Platform = { channel: string; adapter: string; mode: string; network_enabled: boolean; [key: string]: unknown };

export default function SettingsPage() {
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [message, setMessage] = useState("");
  const load = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/api/platforms`, { cache: "no-store" });
      if (!response.ok) throw new Error();
      setPlatforms(await response.json());
    } catch { setMessage("Chưa kết nối được backend tại 127.0.0.1:8000."); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  return <main className="min-h-screen px-6 py-8 md:px-10 md:py-10"><div className="mx-auto max-w-4xl">
    <Link href="/" className="inline-flex items-center gap-2 text-sm text-[#73786f] hover:text-[#336b52]"><ArrowLeft size={16} />Tổng quan</Link>
    <div className="mt-6 flex items-end justify-between gap-4"><div><p className="text-xs font-medium uppercase tracking-[0.14em] text-[#73786f]">Workspace</p><h1 className="mt-2 text-3xl font-semibold tracking-tight">Cài đặt</h1><p className="mt-2 text-sm text-[#73786f]">Cấu hình endpoint qua biến môi trường trong file `.env` local.</p></div><div className="grid size-11 place-items-center rounded-xl bg-[#e8f0eb] text-[#336b52]"><Settings2 size={20} /></div></div>
    {message && <p className="mt-5 rounded-lg bg-white px-4 py-3 text-sm text-[#62675f]">{message}</p>}
    <section className="mt-6 space-y-4">{platforms.map((platform) => <article key={platform.channel} className="rounded-xl border border-[#e6e8e2] bg-white p-6"><div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-base font-semibold">{platform.channel}</h2><p className="mt-1 text-sm text-[#73786f]">{platform.adapter}</p></div><span className="rounded-full bg-[#f0f3ee] px-3 py-1 text-xs font-medium text-[#53624f]">{platform.network_enabled ? "Network enabled" : "Local mapping only"}</span></div><dl className="mt-5 grid gap-3 sm:grid-cols-2">{Object.entries(platform).filter(([key]) => key.endsWith("_configured")).map(([key, value]) => <div key={key} className="rounded-lg bg-[#f7f8f5] p-3"><dt className="text-xs text-[#73786f]">{key.replaceAll("_", " ")}</dt><dd className="mt-1 text-sm font-medium">{value ? "Đã cấu hình" : "Chưa cấu hình"}</dd></div>)}</dl><p className="mt-4 text-xs leading-5 text-[#73786f]">Adapter chưa gửi request ra ngoài. Etsy cần API base/endpoint, shop ID, API key và OAuth token; Gumroad hiện sẵn sàng xuất file handoff hoặc nối custom endpoint nếu có.</p></article>)}</section>
    <p className="mt-5 rounded-lg border border-dashed border-[#d9ddd5] p-4 text-xs leading-5 text-[#73786f]">Mẫu biến môi trường nằm trong `config/.env.example`. Không nhập API key hoặc token vào UI hay commit file `.env` vào Git.</p>
  </div></main>;
}
