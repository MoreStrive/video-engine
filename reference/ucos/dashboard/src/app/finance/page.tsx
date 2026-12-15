"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { ArrowLeft, CircleDollarSign, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SelectBox } from "@/components/ui/select";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
type Entry = { id: string; entry_type: "REVENUE" | "EXPENSE"; amount: string; currency: string; category: string; description: string; occurred_at: string };
type Summary = { currency: string; revenue: string; expenses: string; net: string };

export default function FinancePage() {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [summary, setSummary] = useState<Summary[]>([]);
  const [entryType, setEntryType] = useState<"REVENUE" | "EXPENSE">("EXPENSE");
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState("USD");
  const [category, setCategory] = useState("");
  const [description, setDescription] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const [entriesResponse, summaryResponse] = await Promise.all([
        fetch(`${API_URL}/api/finance/entries`, { cache: "no-store" }),
        fetch(`${API_URL}/api/finance/summary`, { cache: "no-store" }),
      ]);
      if (!entriesResponse.ok || !summaryResponse.ok) throw new Error();
      setEntries(await entriesResponse.json()); setSummary(await summaryResponse.json()); setMessage("");
    } catch { setMessage("Chưa kết nối được backend tại 127.0.0.1:8000."); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function addEntry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const response = await fetch(`${API_URL}/api/finance/entries`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entry_type: entryType, amount, currency, category, description }),
    });
    const result = await response.json();
    if (!response.ok) { setMessage(result.detail ?? "Không lưu được giao dịch"); return; }
    setAmount(""); setCategory(""); setDescription(""); setMessage("Đã lưu giao dịch."); await load(); setMessage("Đã lưu giao dịch.");
  }

  return (
    <main className="min-h-screen px-6 py-8 md:px-10 md:py-10"><div className="mx-auto max-w-5xl">
      <Link href="/" className="inline-flex items-center gap-2 text-sm text-[#73786f] hover:text-[#336b52]"><ArrowLeft size={16} />Tổng quan</Link>
      <div className="mt-6 flex items-end justify-between gap-4"><div><p className="text-xs font-medium uppercase tracking-[0.14em] text-[#73786f]">Finance</p><h1 className="mt-2 text-3xl font-semibold tracking-tight">Dòng tiền</h1><p className="mt-2 text-sm text-[#73786f]">Ghi nhận thu/chi thủ công; mỗi loại tiền được tổng hợp riêng.</p></div><div className="grid size-11 place-items-center rounded-xl bg-[#e8f0eb] text-[#336b52]"><CircleDollarSign size={20} /></div></div>
      {message && <p role="status" className="mt-5 rounded-lg bg-white px-4 py-3 text-sm text-[#62675f]">{message}</p>}
      <section className="mt-6 grid min-w-0 gap-4 md:grid-cols-3">{summary.length === 0 ? <p className="text-sm text-[#73786f]">Chưa có giao dịch.</p> : summary.map((item) => <div key={item.currency} className="min-w-0 rounded-xl border border-[#e6e8e2] bg-white p-5"><p className="text-xs font-medium uppercase tracking-wide text-[#73786f]">{item.currency}</p><p className="mt-3 text-xs text-[#73786f]">Doanh thu</p><p className="text-lg font-semibold">{item.revenue}</p><p className="mt-2 text-xs text-[#73786f]">Chi phí · số dư thuần</p><p className="break-words text-sm font-medium">{item.expenses} · {item.net}</p></div>)}</section>
      <div className="mt-5 grid min-w-0 gap-5 xl:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
        <section className="rounded-xl border border-[#e6e8e2] bg-white p-6"><h2 className="text-sm font-semibold">Thêm giao dịch</h2><form onSubmit={addEntry} className="mt-4 grid gap-3">
          <label className="grid gap-1 text-sm font-medium">Loại<SelectBox value={entryType} onValueChange={(value) => setEntryType(value as "REVENUE" | "EXPENSE")} options={[{ value: "EXPENSE", label: "Chi phí" }, { value: "REVENUE", label: "Doanh thu" }]} /></label>
          <label className="grid gap-1 text-sm font-medium">Số tiền<input type="number" min="0.01" step="0.01" required value={amount} onChange={(e) => setAmount(e.target.value)} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label>
          <label className="grid gap-1 text-sm font-medium">Tiền tệ<input maxLength={3} required value={currency} onChange={(e) => setCurrency(e.target.value.toUpperCase())} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal uppercase" /></label>
          <label className="grid gap-1 text-sm font-medium">Danh mục<input required maxLength={80} value={category} onChange={(e) => setCategory(e.target.value)} placeholder="API, phí sàn, đơn hàng…" className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label>
          <label className="grid gap-1 text-sm font-medium">Ghi chú<textarea rows={2} maxLength={1000} value={description} onChange={(e) => setDescription(e.target.value)} className="rounded-lg border border-[#dfe3dc] px-3 py-2 text-sm font-normal" /></label>
          <div><Button><Plus size={15} />Lưu giao dịch</Button></div>
        </form></section>
        <section className="rounded-xl border border-[#e6e8e2] bg-white p-6"><h2 className="text-sm font-semibold">Lịch sử</h2><div className="mt-3 divide-y divide-[#eceee9]">{entries.length === 0 ? <p className="py-8 text-center text-sm text-[#73786f]">Chưa ghi nhận thu/chi.</p> : entries.map((entry) => <div key={entry.id} className="flex items-center justify-between gap-4 py-3"><div><p className="text-sm font-medium">{entry.category}</p><p className="mt-1 text-xs text-[#73786f]">{entry.description || entry.entry_type} · {new Date(entry.occurred_at).toLocaleDateString("vi-VN")}</p></div><span className={`shrink-0 text-sm font-semibold ${entry.entry_type === "REVENUE" ? "text-[#336b52]" : "text-[#8a5547]"}`}>{entry.entry_type === "REVENUE" ? "+" : "−"}{entry.amount} {entry.currency}</span></div>)}</div></section>
      </div>
    </div></main>
  );
}
