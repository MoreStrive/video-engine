"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { ArrowLeft, ArrowUpRight, Boxes, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

type Product = {
  id: string;
  name: string;
  brief: string;
  target_customer: string;
  product_format: string;
  status: string;
  updated_at: string;
};

const statusLabels: Record<string, string> = {
  IDEA: "Ý tưởng",
  DRAFT: "Bản nháp",
  GENERATING: "Đang tạo",
  QA_PENDING: "Chờ QA",
  REVIEW: "Đang duyệt",
  APPROVED: "Đã duyệt",
  ACTIVE: "Đang hoạt động",
  ARCHIVED: "Đã lưu trữ",
};

export default function ProductsPage() {
  const [products, setProducts] = useState<Product[]>([]);
  const [name, setName] = useState("");
  const [brief, setBrief] = useState("");
  const [targetCustomer, setTargetCustomer] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const loadProducts = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/api/products`, { cache: "no-store" });
      if (!response.ok) throw new Error("Không tải được danh sách sản phẩm");
      setProducts(await response.json());
      setMessage("");
    } catch {
      setMessage("Chưa kết nối được backend. Hãy khởi động API tại 127.0.0.1:8000.");
    }
  }, []);

  useEffect(() => { void loadProducts(); }, [loadProducts]);

  async function createProduct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch(`${API_URL}/api/products`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, brief, target_customer: targetCustomer, product_format: "PDF" }),
      });
      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail ?? "Không tạo được sản phẩm");
      }
      setName("");
      setBrief("");
      setTargetCustomer("");
      setMessage("Đã tạo sản phẩm ở trạng thái Ý tưởng.");
      await loadProducts();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Có lỗi khi tạo sản phẩm");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-screen px-6 py-8 md:px-10 md:py-10">
      <div className="mx-auto max-w-5xl">
        <Link href="/" className="inline-flex items-center gap-2 text-sm text-[#73786f] hover:text-[#336b52]"><ArrowLeft size={16} />Tổng quan</Link>
        <div className="mt-6 flex items-end justify-between gap-4">
          <div><p className="text-xs font-medium uppercase tracking-[0.14em] text-[#73786f]">Product studio</p><h1 className="mt-2 text-3xl font-semibold tracking-tight">Sản phẩm</h1><p className="mt-2 text-sm text-[#73786f]">Tạo và theo dõi ý tưởng sản phẩm số.</p></div>
          <div className="grid size-11 place-items-center rounded-xl bg-[#e8f0eb] text-[#336b52]"><Boxes size={20} /></div>
        </div>

        <section className="mt-7 rounded-xl border border-[#e6e8e2] bg-white p-6">
          <h2 className="text-sm font-semibold">Tạo sản phẩm</h2>
          <form onSubmit={createProduct} className="mt-4 grid gap-4 md:grid-cols-2">
            <label className="grid gap-1.5 text-sm font-medium">Tên sản phẩm
              <input required maxLength={160} value={name} onChange={(event) => setName(event.target.value)} placeholder="Ví dụ: Weekly Planner" className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal outline-none focus:border-[#6e987d] focus:ring-2 focus:ring-[#e1eee5]" />
            </label>
            <label className="grid gap-1.5 text-sm font-medium">Khách hàng mục tiêu
              <input maxLength={500} value={targetCustomer} onChange={(event) => setTargetCustomer(event.target.value)} placeholder="Ví dụ: người làm việc tự do" className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal outline-none focus:border-[#6e987d] focus:ring-2 focus:ring-[#e1eee5]" />
            </label>
            <label className="grid gap-1.5 text-sm font-medium md:col-span-2">Mô tả ý tưởng
              <textarea maxLength={12000} value={brief} onChange={(event) => setBrief(event.target.value)} rows={3} placeholder="Sản phẩm giải quyết vấn đề gì?" className="resize-y rounded-lg border border-[#dfe3dc] px-3 py-2 text-sm font-normal outline-none focus:border-[#6e987d] focus:ring-2 focus:ring-[#e1eee5]" />
            </label>
            <div className="md:col-span-2"><Button type="submit" disabled={busy}><Plus size={16} />{busy ? "Đang lưu…" : "Tạo ý tưởng"}</Button></div>
          </form>
          {message && <p role="status" className="mt-3 text-sm text-[#62675f]">{message}</p>}
        </section>

        <section className="mt-6">
          <div className="mb-3 flex items-center justify-between"><h2 className="text-sm font-semibold">Danh sách sản phẩm</h2><span className="text-xs text-[#8a8f86]">{products.length} sản phẩm</span></div>
          {products.length === 0 ? <div className="rounded-xl border border-dashed border-[#d9ddd5] bg-white px-5 py-10 text-center text-sm text-[#73786f]">Chưa có sản phẩm. Tạo ý tưởng đầu tiên ở biểu mẫu phía trên.</div> :
            <div className="space-y-3">{products.map((product) => <Link key={product.id} href={`/products/${product.id}`} className="flex items-center justify-between gap-4 rounded-xl border border-[#e6e8e2] bg-white px-5 py-4 transition-colors hover:border-[#c4d4c8]">
              <div className="min-w-0"><p className="truncate text-sm font-semibold">{product.name}</p><p className="mt-1 truncate text-xs text-[#73786f]">{product.brief || "Chưa có mô tả"}</p></div>
              <div className="flex shrink-0 items-center gap-3"><span className="rounded-full bg-[#f0f3ee] px-3 py-1 text-xs font-medium text-[#53624f]">{statusLabels[product.status] ?? product.status}</span><ArrowUpRight size={16} className="text-[#8a8f86]" /></div>
            </Link>)}</div>}
        </section>
      </div>
    </main>
  );
}
