"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { ArrowLeft, ChartNoAxesCombined, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SelectBox } from "@/components/ui/select";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
type Product = { id: string; name: string };
type Listing = { id: string; product_id: string; channel: string; title: string };
type Sale = { id: string; channel: string; units: number; gross_revenue: string; platform_fees: string; refunds: string; net_revenue: string; currency: string; occurred_at: string; note: string };
type Summary = { currency: string; units: number; gross_revenue: string; platform_fees: string; refunds: string; net_revenue: string };

export default function SalesPage() {
  const [products, setProducts] = useState<Product[]>([]);
  const [listings, setListings] = useState<Listing[]>([]);
  const [sales, setSales] = useState<Sale[]>([]);
  const [summary, setSummary] = useState<Summary[]>([]);
  const [productId, setProductId] = useState("");
  const [listingId, setListingId] = useState("");
  const [channel, setChannel] = useState("MANUAL");
  const [units, setUnits] = useState("1");
  const [gross, setGross] = useState("");
  const [fees, setFees] = useState("0");
  const [refunds, setRefunds] = useState("0");
  const [currency, setCurrency] = useState("USD");
  const [note, setNote] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const [p, l, s, a] = await Promise.all([
        fetch(`${API_URL}/api/products`, { cache: "no-store" }), fetch(`${API_URL}/api/listings`, { cache: "no-store" }),
        fetch(`${API_URL}/api/sales/records`, { cache: "no-store" }), fetch(`${API_URL}/api/analytics/sales`, { cache: "no-store" }),
      ]);
      if (![p, l, s, a].every((response) => response.ok)) throw new Error();
      setProducts(await p.json()); setListings(await l.json()); setSales(await s.json()); setSummary(await a.json()); setMessage("");
    } catch { setMessage("Chưa kết nối được backend tại 127.0.0.1:8000."); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function addSale(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const response = await fetch(`${API_URL}/api/sales/records`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ product_id: productId || null, listing_id: listingId || null, channel, units: Number(units), gross_revenue: gross, platform_fees: fees, refunds, currency, note }),
    });
    const result = await response.json();
    if (!response.ok) { setMessage(result.detail ?? "Không lưu được số liệu bán hàng"); return; }
    setGross(""); setFees("0"); setRefunds("0"); setNote(""); setMessage("Đã lưu số liệu bán hàng thủ công."); await load(); setMessage("Đã lưu số liệu bán hàng thủ công.");
  }

  const availableListings = listings.filter((listing) => !productId || listing.product_id === productId);
  return <main className="min-h-screen px-6 py-8 md:px-10 md:py-10"><div className="mx-auto max-w-5xl">
    <Link href="/" className="inline-flex items-center gap-2 text-sm text-[#73786f] hover:text-[#336b52]"><ArrowLeft size={16} />Tổng quan</Link>
    <div className="mt-6 flex items-end justify-between gap-4"><div><p className="text-xs font-medium uppercase tracking-[0.14em] text-[#73786f]">Analytics</p><h1 className="mt-2 text-3xl font-semibold tracking-tight">Bán hàng</h1><p className="mt-2 text-sm text-[#73786f]">Nhập số liệu thủ công; chưa đồng bộ từ marketplace.</p></div><div className="grid size-11 place-items-center rounded-xl bg-[#e8f0eb] text-[#336b52]"><ChartNoAxesCombined size={20} /></div></div>
    {message && <p role="status" className="mt-5 rounded-lg bg-white px-4 py-3 text-sm text-[#62675f]">{message}</p>}
    <section className="mt-6 grid min-w-0 gap-4 md:grid-cols-3">{summary.length === 0 ? <p className="text-sm text-[#73786f]">Chưa có số liệu.</p> : summary.map((item) => <div key={item.currency} className="min-w-0 rounded-xl border border-[#e6e8e2] bg-white p-5"><p className="text-xs font-medium uppercase text-[#73786f]">{item.currency} · {item.units} units</p><p className="mt-3 text-xs text-[#73786f]">Gross</p><p className="text-lg font-semibold">{item.gross_revenue}</p><p className="mt-2 text-xs text-[#73786f]">Fees · refunds · net</p><p className="break-words text-sm">{item.platform_fees} · {item.refunds} · <strong>{item.net_revenue}</strong></p></div>)}</section>
    <div className="mt-5 grid min-w-0 gap-5 xl:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
      <section className="rounded-xl border border-[#e6e8e2] bg-white p-6"><h2 className="text-sm font-semibold">Nhập sales record</h2><form onSubmit={addSale} className="mt-4 grid gap-3">
        <label className="grid gap-1 text-sm font-medium">Kênh<SelectBox value={channel} onValueChange={setChannel} options={[{ value: "MANUAL", label: "Manual" }, { value: "ETSY", label: "Etsy" }, { value: "GUMROAD", label: "Gumroad" }]} /></label>
        <label className="grid gap-1 text-sm font-medium">Sản phẩm (tùy chọn)<SelectBox value={productId} onValueChange={(value) => { setProductId(value); setListingId(""); }} placeholder="Không liên kết" options={[{ value: "", label: "Không liên kết" }, ...products.map((item) => ({ value: item.id, label: item.name }))]} /></label>
        <label className="grid gap-1 text-sm font-medium">Listing (tùy chọn)<SelectBox value={listingId} onValueChange={setListingId} placeholder="Không liên kết" options={[{ value: "", label: "Không liên kết" }, ...availableListings.map((item) => ({ value: item.id, label: `${item.channel}: ${item.title}` }))]} /></label>
        <div className="grid grid-cols-2 gap-3"><label className="grid gap-1 text-sm font-medium">Units<input type="number" min="1" step="1" required value={units} onChange={(e) => setUnits(e.target.value)} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label><label className="grid gap-1 text-sm font-medium">Currency<input maxLength={3} required value={currency} onChange={(e) => setCurrency(e.target.value.toUpperCase())} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal uppercase" /></label></div>
        <label className="grid gap-1 text-sm font-medium">Gross revenue<input type="number" min="0" step="0.01" required value={gross} onChange={(e) => setGross(e.target.value)} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label>
        <div className="grid grid-cols-2 gap-3"><label className="grid gap-1 text-sm font-medium">Platform fees<input type="number" min="0" step="0.01" value={fees} onChange={(e) => setFees(e.target.value)} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label><label className="grid gap-1 text-sm font-medium">Refunds<input type="number" min="0" step="0.01" value={refunds} onChange={(e) => setRefunds(e.target.value)} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label></div>
        <label className="grid gap-1 text-sm font-medium">Ghi chú<input maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label>
        <div><Button><Plus size={15} />Lưu số liệu</Button></div>
      </form></section>
      <section className="rounded-xl border border-[#e6e8e2] bg-white p-6"><h2 className="text-sm font-semibold">Records</h2><div className="mt-3 divide-y divide-[#eceee9]">{sales.length === 0 ? <p className="py-8 text-center text-sm text-[#73786f]">Chưa có sales record.</p> : sales.map((sale) => <div key={sale.id} className="flex items-center justify-between gap-4 py-3"><div><p className="text-sm font-medium">{sale.channel} · {sale.units} units · {sale.gross_revenue} {sale.currency}</p><p className="mt-1 text-xs text-[#73786f]">Fees {sale.platform_fees} · Refunds {sale.refunds} · {sale.note || "No note"}</p></div><span className="shrink-0 text-sm font-semibold">Net {sale.net_revenue}</span></div>)}</div></section>
    </div>
  </div></main>;
}
