"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowLeft, Clock3, Download, FileCheck2, History, Save } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SelectBox } from "@/components/ui/select";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

type Product = {
  id: string;
  name: string;
  brief: string;
  target_customer: string;
  product_format: string;
  status: string;
  created_at: string;
  updated_at: string;
};

type Version = {
  id: string;
  version_number: number;
  brief_snapshot: string;
  change_note: string;
  created_at: string;
};

type Asset = {
  id: string;
  file_name: string;
  media_type: string;
  size_bytes: number;
  qa_status: string;
  qa_report: { page_count: number; checks: { name: string; status: string; message: string }[] };
  created_at: string;
};
type Compliance = { asset_rights_confirmed: boolean; platform_policy_reviewed: boolean; claims_checked: boolean; review_notes: string; status?: string };

const transitions: Record<string, string[]> = {
  IDEA: ["DRAFT", "ARCHIVED"],
  DRAFT: ["QA_PENDING", "REVIEW", "ARCHIVED"],
  GENERATING: ["QA_PENDING", "DRAFT"],
  QA_PENDING: ["REVIEW", "DRAFT"],
  REVIEW: ["DRAFT"],
  APPROVED: ["ACTIVE", "DRAFT"],
  ACTIVE: ["ARCHIVED"],
  ARCHIVED: ["DRAFT"],
};
const labels: Record<string, string> = {
  IDEA: "Ý tưởng", DRAFT: "Bản nháp", GENERATING: "Đang tạo", QA_PENDING: "Chờ QA",
  REVIEW: "Đang duyệt", APPROVED: "Đã duyệt", ACTIVE: "Đang hoạt động", ARCHIVED: "Đã lưu trữ",
};

export default function ProductDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [product, setProduct] = useState<Product | null>(null);
  const [versions, setVersions] = useState<Version[]>([]);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [templateKey, setTemplateKey] = useState("weekly-planner");
  const [compliance, setCompliance] = useState<Compliance>({ asset_rights_confirmed: false, platform_policy_reviewed: false, claims_checked: false, review_notes: "" });
  const [form, setForm] = useState({ name: "", brief: "", target_customer: "", product_format: "PDF" });
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [productResponse, versionsResponse, complianceResponse] = await Promise.all([
        fetch(`${API_URL}/api/products/${id}`, { cache: "no-store" }),
        fetch(`${API_URL}/api/products/${id}/versions`, { cache: "no-store" }),
        fetch(`${API_URL}/api/products/${id}/compliance`, { cache: "no-store" }),
      ]);
      if (!productResponse.ok) throw new Error("Không tìm thấy sản phẩm hoặc backend chưa chạy");
      const data: Product = await productResponse.json();
      setProduct(data);
      setForm({ name: data.name, brief: data.brief, target_customer: data.target_customer, product_format: data.product_format });
      if (versionsResponse.ok) setVersions(await versionsResponse.json());
      if (complianceResponse.ok) {
        const review = await complianceResponse.json();
        setCompliance(review ?? { asset_rights_confirmed: false, platform_policy_reviewed: false, claims_checked: false, review_notes: "" });
      }
      const assetsResponse = await fetch(`${API_URL}/api/products/${id}/assets`, { cache: "no-store" });
      if (assetsResponse.ok) setAssets(await assetsResponse.json());
      setMessage("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Không tải được sản phẩm");
    }
  }, [id]);

  useEffect(() => { void load(); }, [load]);

  async function saveProduct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch(`${API_URL}/api/products/${id}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(form),
      });
      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail ?? "Không lưu được sản phẩm");
      }
      await load();
      setMessage("Đã lưu thay đổi.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Có lỗi khi lưu sản phẩm");
    } finally {
      setBusy(false);
    }
  }

  async function changeStatus(status: string) {
    const response = await fetch(`${API_URL}/api/products/${id}/status`, {
      method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status }),
    });
    if (!response.ok) {
      const error = await response.json();
      setMessage(error.detail ?? "Không chuyển được trạng thái");
      return;
    }
    setProduct(await response.json());
    setMessage(`Đã chuyển sang trạng thái ${labels[status]}.`);
  }

  async function generatePdf() {
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch(`${API_URL}/api/products/${id}/pdf`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ template_key: templateKey }),
      });
      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail ?? "Không tạo được PDF");
      }
      const result = await response.json();
      await load();
      setMessage(`Đã tạo ${result.asset.file_name} (${result.page_count} trang). QA: ${result.asset.qa_status}.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Có lỗi khi tạo PDF");
    } finally {
      setBusy(false);
    }
  }

  async function requestApproval() {
    try {
      const response = await fetch(`${API_URL}/api/products/${id}/approvals`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ note: "Product Brief sẵn sàng để duyệt" }),
      });
      if (!response.ok) {
        const error = await response.json();
        setMessage(error.detail ?? "Không gửi được yêu cầu phê duyệt");
        return;
      }
      setMessage("Đã gửi yêu cầu đến Approval Center.");
    } catch {
      setMessage("Chưa kết nối được backend. Hãy khởi động API tại 127.0.0.1:8000.");
    }
  }

  async function saveCompliance() {
    try {
      const response = await fetch(`${API_URL}/api/products/${id}/compliance`, {
        method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(compliance),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail ?? "Không lưu được checklist");
      setCompliance(result);
      setMessage(result.status === "READY" ? "Checklist đã hoàn tất cho Product Version hiện tại." : "Đã lưu checklist; còn mục cần xác nhận.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Chưa lưu được checklist");
    }
  }

  return (
    <main className="min-h-screen px-6 py-8 md:px-10 md:py-10">
      <div className="mx-auto max-w-5xl">
        <Link href="/products" className="inline-flex items-center gap-2 text-sm text-[#73786f] hover:text-[#336b52]"><ArrowLeft size={16} />Danh sách sản phẩm</Link>
        <div className="mt-6 flex flex-wrap items-end justify-between gap-4">
          <div><p className="text-xs font-medium uppercase tracking-[0.14em] text-[#73786f]">Product brief</p><h1 className="mt-2 text-3xl font-semibold tracking-tight">{product?.name ?? "Chi tiết sản phẩm"}</h1></div>
          {product && <span className="rounded-full bg-[#edf3ee] px-3 py-1.5 text-xs font-medium text-[#336b52]">{labels[product.status]}</span>}
        </div>
        {message && <p role="status" className="mt-4 rounded-lg bg-white px-4 py-3 text-sm text-[#62675f]">{message}</p>}
        {product && <div className="mt-6 grid min-w-0 gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
          <section className="rounded-xl border border-[#e6e8e2] bg-white p-6">
            <h2 className="text-sm font-semibold">Thông tin sản phẩm</h2>
            <form onSubmit={saveProduct} className="mt-4 grid gap-4">
              <label className="grid gap-1.5 text-sm font-medium">Tên sản phẩm<input required maxLength={160} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal outline-none focus:border-[#6e987d] focus:ring-2 focus:ring-[#e1eee5]" /></label>
              <label className="grid gap-1.5 text-sm font-medium">Khách hàng mục tiêu<input maxLength={500} value={form.target_customer} onChange={(event) => setForm({ ...form, target_customer: event.target.value })} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal outline-none focus:border-[#6e987d] focus:ring-2 focus:ring-[#e1eee5]" /></label>
              <label className="grid gap-1.5 text-sm font-medium">Định dạng<input maxLength={40} value={form.product_format} onChange={(event) => setForm({ ...form, product_format: event.target.value })} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal outline-none focus:border-[#6e987d] focus:ring-2 focus:ring-[#e1eee5]" /></label>
              <label className="grid gap-1.5 text-sm font-medium">Product brief<textarea maxLength={12000} rows={7} value={form.brief} onChange={(event) => setForm({ ...form, brief: event.target.value })} className="resize-y rounded-lg border border-[#dfe3dc] px-3 py-2 text-sm font-normal leading-6 outline-none focus:border-[#6e987d] focus:ring-2 focus:ring-[#e1eee5]" /></label>
              <div><Button type="submit" disabled={busy}><Save size={15} />{busy ? "Đang lưu…" : "Lưu thay đổi"}</Button></div>
            </form>
            <div className="mt-6 border-t border-[#eceee9] pt-5">
              <div className="flex items-center justify-between gap-3"><h2 className="text-sm font-semibold">Checklist compliance</h2><span className={`rounded-full px-2.5 py-1 text-[11px] font-medium ${compliance.status === "READY" ? "bg-[#edf3ee] text-[#336b52]" : "bg-[#fff5e7] text-[#8c6227]"}`}>{compliance.status === "READY" ? "Đã xác nhận" : "Cần xác nhận"}</span></div>
              <p className="mt-1 text-xs leading-5 text-[#73786f]">Đây là xác nhận thủ công của bạn, không phải kết luận pháp lý. Checklist gắn với Product Version hiện tại.</p>
              <div className="mt-3 grid gap-2 text-sm">{[
                ["asset_rights_confirmed", "Tôi xác nhận có quyền sử dụng nội dung và tài sản trong sản phẩm."],
                ["platform_policy_reviewed", "Tôi đã xem chính sách nền tảng dự kiến đăng bán."],
                ["claims_checked", "Tôi đã kiểm tra các claim và thông tin hiển thị cho khách hàng."],
              ].map(([key, label]) => <label key={key} className="flex items-start gap-2 text-xs leading-5 text-[#62675f]"><input type="checkbox" checked={Boolean(compliance[key as keyof Compliance])} onChange={(event) => setCompliance({ ...compliance, [key]: event.target.checked })} className="mt-1" />{label}</label>)}</div>
              <textarea maxLength={2000} rows={2} value={compliance.review_notes} onChange={(event) => setCompliance({ ...compliance, review_notes: event.target.value })} placeholder="Ghi chú quyền nội dung / rủi ro đã xem" className="mt-3 w-full rounded-lg border border-[#dfe3dc] px-3 py-2 text-xs" />
              <Button variant="outline" size="sm" className="mt-2" onClick={() => void saveCompliance()}>Lưu checklist</Button>
            </div>
          </section>
          <aside className="space-y-5">
            <section className="rounded-xl border border-[#e6e8e2] bg-white p-5">
              <div className="flex items-center gap-2"><FileCheck2 size={16} className="text-[#66816e]" /><h2 className="text-sm font-semibold">PDF và QA</h2></div>
              <p className="mt-2 text-xs leading-5 text-[#73786f]">Tạo Product Brief PDF từ dữ liệu đã nhập và kiểm tra cấu trúc file.</p>
              <label className="mt-4 grid gap-1.5 text-xs font-medium text-[#62675f]">Template
                <SelectBox value={templateKey} onValueChange={setTemplateKey} options={[{value:"weekly-planner",label:"Weekly Planner"},{value:"budget-planner",label:"Monthly Budget Planner"},{value:"habit-tracker",label:"Habit Tracker"},{value:"product-brief",label:"Product Brief"}]} />
              </label>
              <Button className="mt-3 w-full" onClick={() => void generatePdf()} disabled={busy}><FileCheck2 size={15} />{busy ? "Đang tạo…" : "Tạo PDF và preview"}</Button>
              {assets.find((asset) => asset.media_type === "image/png") && <div className="mt-4 overflow-hidden rounded-lg border border-[#e6e8e2] bg-[#f7f7f5] p-2"><img src={`${API_URL}/api/assets/${assets.find((asset) => asset.media_type === "image/png")!.id}/download`} alt="Preview trang đầu PDF" className="mx-auto max-h-[420px] w-auto rounded shadow-sm" /></div>}
              {assets.filter((asset) => asset.media_type === "application/pdf").length > 0 && <div className="mt-4 space-y-3 border-t border-[#eceee9] pt-3">{assets.filter((asset) => asset.media_type === "application/pdf").map((asset) => <div key={asset.id} className="flex items-start justify-between gap-3"><div><p className="text-xs font-medium">{asset.file_name} · QA {asset.qa_status}</p><p className="mt-1 text-[11px] text-[#73786f]">{asset.qa_report.page_count} trang · {Math.ceil(asset.size_bytes / 1024)} KB</p><ul className="mt-1 text-[10px] leading-4 text-[#73786f]">{asset.qa_report.checks.map((check) => <li key={check.name}>{check.status === "PASS" ? "✓" : "!"} {check.message}</li>)}</ul></div><a href={`${API_URL}/api/assets/${asset.id}/download`} aria-label="Tải PDF" className="rounded-md p-2 text-[#336b52] hover:bg-[#f0f3ee]"><Download size={15} /></a></div>)}</div>}
            </section>
            <section className="rounded-xl border border-[#e6e8e2] bg-white p-5">
              <div className="flex items-center gap-2"><Clock3 size={16} className="text-[#66816e]" /><h2 className="text-sm font-semibold">Workflow</h2></div>
              <p className="mt-2 text-xs leading-5 text-[#73786f]">Chuyển trạng thái theo các bước được phép trong quy trình thủ công.</p>
              <div className="mt-4 grid gap-2">{(transitions[product?.status ?? "IDEA"] ?? []).map((status) => <Button key={status} variant="outline" size="sm" onClick={() => void changeStatus(status)}>Chuyển sang {labels[status]}</Button>)}</div>
              {product.status === "REVIEW" && <Button className="mt-3 w-full" onClick={() => void requestApproval()}><History size={15} />Gửi yêu cầu phê duyệt</Button>}
            </section>
            <section className="rounded-xl border border-[#e6e8e2] bg-white p-5">
              <div className="flex items-center gap-2"><History size={16} className="text-[#66816e]" /><h2 className="text-sm font-semibold">Phiên bản</h2></div>
              <div className="mt-3 space-y-3">{versions.map((version) => <div key={version.id} className="border-l-2 border-[#dce9df] pl-3"><p className="text-xs font-medium">v{version.version_number} · {version.change_note}</p><p className="mt-1 line-clamp-3 text-xs leading-5 text-[#73786f]">{version.brief_snapshot || "Brief trống"}</p></div>)}</div>
            </section>
          </aside>
        </div>}
      </div>
    </main>
  );
}
