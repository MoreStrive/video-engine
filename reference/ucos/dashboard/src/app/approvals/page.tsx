"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Check, ClipboardCheck, X } from "lucide-react";
import { Button } from "@/components/ui/button";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

type Approval = {
  id: string;
  product_id: string;
  product_name: string;
  payload: { brief: string; target_customer: string; product_format: string; request_note: string };
  payload_hash: string;
  status: string;
  created_at: string;
};

export default function ApprovalsPage() {
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [message, setMessage] = useState("");
  const [busyId, setBusyId] = useState("");

  const load = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/api/approvals?status=PENDING`, { cache: "no-store" });
      if (!response.ok) throw new Error("Không tải được danh sách phê duyệt");
      setApprovals(await response.json());
      setMessage("");
    } catch {
      setMessage("Chưa kết nối được backend. Hãy khởi động API tại 127.0.0.1:8000.");
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function decide(id: string, status: "APPROVED" | "REJECTED") {
    setBusyId(id);
    try {
      const response = await fetch(`${API_URL}/api/approvals/${id}/decision`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status, decision_note: status === "APPROVED" ? "Đã duyệt Product Brief" : "Cần chỉnh sửa trước khi duyệt" }),
      });
      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail ?? "Không cập nhật được quyết định");
      }
      setMessage(status === "APPROVED" ? "Đã duyệt Product Brief." : "Đã từ chối yêu cầu; có thể chỉnh sửa rồi gửi lại.");
      await load();
      setMessage(status === "APPROVED" ? "Đã duyệt Product Brief." : "Đã từ chối yêu cầu; có thể chỉnh sửa rồi gửi lại.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Có lỗi khi xử lý yêu cầu");
    } finally {
      setBusyId("");
    }
  }

  return (
    <main className="min-h-screen px-6 py-8 md:px-10 md:py-10">
      <div className="mx-auto max-w-5xl">
        <Link href="/" className="inline-flex items-center gap-2 text-sm text-[#73786f] hover:text-[#336b52]"><ArrowLeft size={16} />Tổng quan</Link>
        <div className="mt-6 flex items-end justify-between gap-4"><div><p className="text-xs font-medium uppercase tracking-[0.14em] text-[#73786f]">Human review</p><h1 className="mt-2 text-3xl font-semibold tracking-tight">Phê duyệt</h1><p className="mt-2 text-sm text-[#73786f]">Duyệt Product Brief trước khi sản phẩm chuyển sang Đã duyệt.</p></div><div className="grid size-11 place-items-center rounded-xl bg-[#e8f0eb] text-[#336b52]"><ClipboardCheck size={20} /></div></div>
        {message && <p role="status" className="mt-5 rounded-lg bg-white px-4 py-3 text-sm text-[#62675f]">{message}</p>}
        <section className="mt-6 space-y-4">
          {approvals.length === 0 ? <div className="rounded-xl border border-dashed border-[#d9ddd5] bg-white px-5 py-12 text-center text-sm text-[#73786f]">Không có yêu cầu nào đang chờ.</div> : approvals.map((approval) => <article key={approval.id} className="rounded-xl border border-[#e6e8e2] bg-white p-6">
            <div className="flex flex-wrap items-start justify-between gap-3"><div><Link href={`/products/${approval.product_id}`} className="text-base font-semibold hover:text-[#336b52]">{approval.product_name}</Link><p className="mt-1 text-xs text-[#73786f]">Tạo lúc {new Date(approval.created_at).toLocaleString("vi-VN")}</p></div><span className="rounded-full bg-[#fff5e7] px-3 py-1 text-xs font-medium text-[#8c6227]">Đang chờ</span></div>
            <dl className="mt-5 grid gap-4 sm:grid-cols-2"><div><dt className="text-xs font-medium text-[#73786f]">Khách hàng mục tiêu</dt><dd className="mt-1 text-sm">{approval.payload.target_customer || "Chưa xác định"}</dd></div><div><dt className="text-xs font-medium text-[#73786f]">Định dạng</dt><dd className="mt-1 text-sm">{approval.payload.product_format}</dd></div><div className="sm:col-span-2"><dt className="text-xs font-medium text-[#73786f]">Product Brief</dt><dd className="mt-1 whitespace-pre-wrap text-sm leading-6">{approval.payload.brief || "Chưa có mô tả"}</dd></div>{approval.payload.request_note && <div className="sm:col-span-2"><dt className="text-xs font-medium text-[#73786f]">Ghi chú khi gửi duyệt</dt><dd className="mt-1 text-sm">{approval.payload.request_note}</dd></div>}</dl>
            <p className="mt-4 break-all border-t border-[#eceee9] pt-3 font-mono text-[10px] text-[#92968f]">Payload SHA-256: {approval.payload_hash}</p>
            <div className="mt-4 flex gap-2"><Button disabled={busyId === approval.id} onClick={() => void decide(approval.id, "APPROVED")}><Check size={15} />Duyệt</Button><Button variant="outline" disabled={busyId === approval.id} onClick={() => void decide(approval.id, "REJECTED")}><X size={15} />Từ chối</Button></div>
          </article>)}
        </section>
      </div>
    </main>
  );
}
