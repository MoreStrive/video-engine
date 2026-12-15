"use client";

import { Activity, Boxes, CalendarDays, ChartNoAxesCombined, CircleDollarSign, ClipboardCheck, FileText, LayoutDashboard, ScrollText, Settings2, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";

const navigation = [
  { label: "Tổng quan", icon: LayoutDashboard, href: "/", active: true },
  { label: "Sản phẩm", icon: Boxes, href: "/products" },
  { label: "Nghiên cứu", icon: Activity, href: "/research" },
  { label: "Listing", icon: FileText, href: "/listings" },
  { label: "Bán hàng", icon: ChartNoAxesCombined, href: "/sales" },
  { label: "Marketing", icon: CalendarDays, href: "/marketing" },
  { label: "Tối ưu", icon: Activity, href: "/optimization" },
  { label: "Phê duyệt", icon: ClipboardCheck, href: "/approvals" },
  { label: "Chi phí", icon: CircleDollarSign, href: "/finance" },
  { label: "Nhật ký", icon: ScrollText, href: "/audit" },
];

export function WorkspaceShell() {
  const [summary, setSummary] = useState({ products: 0, active_workflows: 0, pending_approvals: 0, listing_drafts: 0, recent_products: [] as { id: string; name: string; status: string; updated_at: string }[] });
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    fetch("http://127.0.0.1:8000/api/dashboard/summary", { cache: "no-store" })
      .then((response) => { if (!response.ok) throw new Error(); return response.json(); })
      .then((data) => { setSummary(data); setConnected(true); })
      .catch(() => setConnected(false));
  }, []);

  return (
    <div className="min-h-screen md:grid md:grid-cols-[248px_1fr]">
      <aside className="flex flex-col border-r border-[#e6e8e2] bg-white px-5 py-6">
        <div className="flex items-center gap-3 px-2">
          <div className="grid size-9 place-items-center rounded-xl bg-[#e8f0eb] text-[#336b52]"><Sparkles size={18} /></div>
          <div><p className="text-sm font-semibold tracking-wide">UCOS</p><p className="mt-0.5 text-xs text-[#73786f]">Commerce workspace</p></div>
        </div>
        <p className="mb-2 mt-10 px-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-[#92968f]">Workspace</p>
        <nav className="space-y-1">
          {navigation.map(({ label, icon: Icon, href, active }) => <a key={label} href={href} className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm ${active ? "bg-[#edf3ee] font-medium text-[#28583f]" : "text-[#62675f] hover:bg-[#f6f7f4]"}`}><Icon size={17} strokeWidth={1.8} />{label}</a>)}
        </nav>
        <div className="mt-auto border-t border-[#eceee9] pt-4"><a href="/settings" className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm text-[#62675f]"><Settings2 size={17} strokeWidth={1.8} />Cài đặt</a></div>
      </aside>
      <main className="px-6 py-8 md:px-10 md:py-10">
        <div className="mx-auto max-w-5xl">
          <p className="text-xs font-medium uppercase tracking-[0.14em] text-[#73786f]">Local workspace</p>
          <div className="mt-3 flex flex-wrap items-end justify-between gap-4">
            <div><h1 className="text-3xl font-semibold tracking-tight">Chào mừng đến UCOS</h1><p className="mt-2 text-sm text-[#73786f]">Theo dõi sản phẩm số, research evidence, listing drafts và dòng tiền local.</p></div>
            <span className="rounded-full border border-[#dce9df] bg-[#f0f6f1] px-3 py-1.5 text-xs font-medium text-[#336b52]">● {connected ? "Backend connected" : "Local only"}</span>
          </div>
          <section className="mt-8 grid gap-4 sm:grid-cols-3">
            {[{ label: "Sản phẩm", value: summary.products, note: "Tổng sản phẩm đã tạo" }, { label: "Quy trình đang chạy", value: summary.active_workflows, note: `${summary.listing_drafts} listing draft` }, { label: "Cần phê duyệt", value: summary.pending_approvals, note: "Yêu cầu đang chờ quyết định" }].map((card) => <div key={card.label} className="rounded-xl border border-[#e6e8e2] bg-white p-5"><p className="text-sm text-[#73786f]">{card.label}</p><p className="mt-4 text-3xl font-semibold tracking-tight">{card.value}</p><p className="mt-2 text-xs text-[#8a8f86]">{card.note}</p></div>)}
          </section>
          <section className="mt-5 rounded-xl border border-[#e6e8e2] bg-white p-6">
            <div className="flex items-center justify-between"><h2 className="text-sm font-semibold">Sản phẩm gần đây</h2><a href="/products" className="text-xs font-medium text-[#336b52]">Mở danh sách</a></div>
            {summary.recent_products.length === 0 ? <p className="mt-4 text-sm text-[#73786f]">Chưa có sản phẩm nào.</p> : <div className="mt-3 divide-y divide-[#eceee9]">{summary.recent_products.map((product) => <a key={product.id} href={`/products/${product.id}`} className="flex items-center justify-between gap-4 py-3"><span className="truncate text-sm font-medium">{product.name}</span><span className="shrink-0 rounded-full bg-[#f0f3ee] px-3 py-1 text-xs text-[#53624f]">{product.status}</span></a>)}</div>}
          </section>
          <section className="mt-5 rounded-xl border border-[#e6e8e2] bg-white p-6">
            <div className="flex items-center gap-2"><div className="grid size-8 place-items-center rounded-lg bg-[#f2f4ef] text-[#53624f]"><Boxes size={16} /></div><h2 className="text-sm font-semibold">Bắt đầu với sản phẩm số</h2></div>
            <p className="mt-3 max-w-2xl text-sm leading-6 text-[#73786f]">Tạo product brief, xuất các template PDF, xem preview, chấm cơ hội từ nguồn thủ công, chuẩn bị listing theo adapter và ghi nhận thu chi. Các hành động bán hàng chưa gửi ra ngoài.</p>
            <div className="mt-5 flex flex-wrap gap-2"><a href="/products" className="rounded-lg bg-[#336b52] px-4 py-2.5 text-sm font-medium text-white">Mở Product Studio</a><a href="/listings" className="rounded-lg border border-[#dfe3dc] bg-white px-4 py-2.5 text-sm font-medium">Listing drafts</a></div>
          </section>
          <p className="mt-6 text-xs text-[#92968f]">UCOS 0.1 · Local-first · Không gọi AI hoặc nền tảng bán hàng</p>
        </div>
      </main>
    </div>
  );
}
