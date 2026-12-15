"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { ArrowLeft, ExternalLink, FileOutput, ShoppingBag } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SelectBox } from "@/components/ui/select";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
type Product = { id: string; name: string };
type Asset = { id: string; file_name: string; media_type: string; size_bytes: number };
type Listing = { id: string; product_id: string; channel: string; title: string; price: string; currency: string; adapter_payload: Record<string, unknown> };
type Platform = { channel: string; adapter: string; mode: string; network_enabled: boolean; notes: string[] };

export default function ListingsPage() {
  const [products, setProducts] = useState<Product[]>([]);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [listings, setListings] = useState<Listing[]>([]);
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [productId, setProductId] = useState("");
  const [channel, setChannel] = useState("ETSY");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [price, setPrice] = useState("4.00");
  const [currency, setCurrency] = useState("USD");
  const [taxonomyId, setTaxonomyId] = useState("");
  const [assetId, setAssetId] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [productsResponse, listingsResponse, platformsResponse] = await Promise.all([
        fetch(`${API_URL}/api/products`, { cache: "no-store" }),
        fetch(`${API_URL}/api/listings`, { cache: "no-store" }),
        fetch(`${API_URL}/api/platforms`, { cache: "no-store" }),
      ]);
      if (!productsResponse.ok || !listingsResponse.ok || !platformsResponse.ok) throw new Error();
      const productRows: Product[] = await productsResponse.json();
      setProducts(productRows);
      setListings(await listingsResponse.json());
      setPlatforms(await platformsResponse.json());
      if (!productId && productRows[0]) setProductId(productRows[0].id);
      setMessage("");
    } catch {
      setMessage("Chưa kết nối được backend. Hãy khởi động API tại 127.0.0.1:8000.");
    }
  }, [productId]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (!productId) { setAssets([]); setAssetId(""); return; }
    fetch(`${API_URL}/api/products/${productId}/assets`, { cache: "no-store" })
      .then((response) => response.ok ? response.json() : [])
      .then((rows: Asset[]) => {
        const pdfs = rows.filter((asset) => asset.media_type === "application/pdf");
        setAssets(pdfs);
        if (assetId && !pdfs.some((asset) => asset.id === assetId)) setAssetId("");
      })
      .catch(() => setAssets([]));
  }, [productId, assetId]);

  async function createListing(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch(`${API_URL}/api/listings`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          product_id: productId, channel, title, description,
          tags: tagsText.split(",").map((tag) => tag.trim()).filter(Boolean),
          price, currency, taxonomy_id: taxonomyId ? Number(taxonomyId) : null,
          asset_id: assetId || null, who_made: "i_did", when_made: "made_to_order", is_supply: false,
        }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail ?? "Không tạo được listing draft");
      setMessage(`Đã tạo draft ${result.channel}. Không có request nào được gửi ra ngoài.`);
      setTitle(""); setDescription(""); setTagsText("");
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Có lỗi khi tạo listing draft");
    } finally {
      setBusy(false);
    }
  }

  const platform = platforms.find((item) => item.channel === channel);

  return (
    <main className="min-h-screen px-6 py-8 md:px-10 md:py-10">
      <div className="mx-auto max-w-5xl">
        <Link href="/" className="inline-flex items-center gap-2 text-sm text-[#73786f] hover:text-[#336b52]"><ArrowLeft size={16} />Tổng quan</Link>
        <div className="mt-6 flex items-end justify-between gap-4"><div><p className="text-xs font-medium uppercase tracking-[0.14em] text-[#73786f]">Platform adapters</p><h1 className="mt-2 text-3xl font-semibold tracking-tight">Listing drafts</h1><p className="mt-2 text-sm text-[#73786f]">Tạo dữ liệu nháp chuẩn theo từng nền tảng; chưa gọi API bán hàng.</p></div><div className="grid size-11 place-items-center rounded-xl bg-[#e8f0eb] text-[#336b52]"><ShoppingBag size={20} /></div></div>
        {message && <p role="status" className="mt-5 rounded-lg bg-white px-4 py-3 text-sm text-[#62675f]">{message}</p>}
        <div className="mt-6 grid min-w-0 gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
          <section className="rounded-xl border border-[#e6e8e2] bg-white p-6">
            <h2 className="text-sm font-semibold">Thông tin listing</h2>
            <form onSubmit={createListing} className="mt-4 grid gap-4">
              <label className="grid gap-1.5 text-sm font-medium">Sản phẩm<SelectBox value={productId} onValueChange={setProductId} placeholder="Chọn sản phẩm" options={products.map((product) => ({ value: product.id, label: product.name }))} disabled={!products.length} /></label>
              <label className="grid gap-1.5 text-sm font-medium">Kênh<SelectBox value={channel} onValueChange={setChannel} options={[{ value: "ETSY", label: "Etsy" }, { value: "GUMROAD", label: "Gumroad" }]} /></label>
              <label className="grid gap-1.5 text-sm font-medium">Tiêu đề<input required maxLength={140} value={title} onChange={(event) => setTitle(event.target.value)} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label>
              <label className="grid gap-1.5 text-sm font-medium">Mô tả<textarea required rows={5} maxLength={10000} value={description} onChange={(event) => setDescription(event.target.value)} className="resize-y rounded-lg border border-[#dfe3dc] px-3 py-2 text-sm font-normal" /></label>
              <label className="grid gap-1.5 text-sm font-medium">Tags, phân cách bằng dấu phẩy<input value={tagsText} onChange={(event) => setTagsText(event.target.value)} placeholder="planner, printable, weekly" className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /><span className="text-xs font-normal text-[#8a8f86]">Tối đa 13 tags; Etsy giới hạn 20 ký tự mỗi tag.</span></label>
              <div className="grid gap-4 sm:grid-cols-2"><label className="grid gap-1.5 text-sm font-medium">Giá<input type="number" min="0.01" step="0.01" required value={price} onChange={(event) => setPrice(event.target.value)} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label><label className="grid gap-1.5 text-sm font-medium">Tiền tệ<input required maxLength={3} value={currency} onChange={(event) => setCurrency(event.target.value.toUpperCase())} className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal uppercase" /></label></div>
              {channel === "ETSY" && <label className="grid gap-1.5 text-sm font-medium">Etsy taxonomy ID<input type="number" min="1" required value={taxonomyId} onChange={(event) => setTaxonomyId(event.target.value)} placeholder="Lấy từ taxonomy danh mục Etsy" className="h-10 rounded-lg border border-[#dfe3dc] px-3 text-sm font-normal" /></label>}
              <label className="grid gap-1.5 text-sm font-medium">File PDF<SelectBox value={assetId} onValueChange={setAssetId} placeholder="Chưa chọn file" options={[{ value: "", label: "Chưa chọn file" }, ...assets.map((asset) => ({ value: asset.id, label: `${asset.file_name} (${Math.ceil(asset.size_bytes / 1024)} KB)` }))]} /></label>
              <div><Button disabled={busy || !products.length}><FileOutput size={15} />{busy ? "Đang lưu…" : "Tạo listing draft"}</Button></div>
            </form>
          </section>
          <aside className="space-y-4">
            <section className="rounded-xl border border-[#e6e8e2] bg-white p-5"><h2 className="text-sm font-semibold">Adapter {channel === "ETSY" ? "Etsy" : "Gumroad"}</h2><p className="mt-2 text-xs leading-5 text-[#73786f]">{platform?.adapter}</p><p className="mt-3 rounded-lg bg-[#f5f6f2] px-3 py-2 text-xs leading-5 text-[#62675f]">{channel === "ETSY" ? "Tạo payload createDraftListing và bước upload file riêng. Cần endpoint, shop ID, API key và OAuth scope listings_w." : "Tạo bản handoff local. Tài liệu Gumroad hiện nói API công khai chưa hỗ trợ tạo sản phẩm/upload file; endpoint tùy chỉnh có thể nối sau."}</p><p className="mt-3 text-xs font-medium text-[#336b52]">Không gửi network request</p></section>
            <section className="rounded-xl border border-[#e6e8e2] bg-white p-5"><h2 className="text-sm font-semibold">Listing draft đã lưu</h2><div className="mt-3 space-y-3">{listings.length === 0 ? <p className="text-xs text-[#73786f]">Chưa có listing draft.</p> : listings.map((listing) => <div key={listing.id} className="border-t border-[#eceee9] pt-3"><p className="text-xs font-semibold">{listing.title}</p><p className="mt-1 text-[11px] text-[#73786f]">{listing.channel} · {listing.price} {listing.currency}</p><a href={`${API_URL}/api/listings/${listing.id}/export`} className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-[#336b52]"><ExternalLink size={12} />Xuất adapter payload JSON</a><details className="mt-2"><summary className="cursor-pointer text-[11px] text-[#73786f]">Xem mapping</summary><pre className="mt-2 max-h-64 overflow-auto rounded bg-[#f7f8f5] p-2 text-[10px] leading-4">{JSON.stringify(listing.adapter_payload, null, 2)}</pre></details></div>)}</div></section>
          </aside>
        </div>
      </div>
    </main>
  );
}
