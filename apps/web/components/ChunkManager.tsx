"use client";

import { useCallback, useEffect, useState } from "react";
import { adminDeleteChunk, adminListChunks, adminUpdateChunkText, type AdminChunk } from "@/lib/api";

interface Props {
  onClose: () => void;
}

export default function ChunkManager({ onClose }: Props) {
  const [chunks, setChunks] = useState<AdminChunk[]>([]);
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [editId, setEditId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const items = await adminListChunks(q.trim() || undefined, 500);
      setChunks(items);
    } catch (e) {
      setMsg({ text: String(e), ok: false });
    } finally {
      setLoading(false);
    }
  }, [q]);

  useEffect(() => { void load(); }, [load]);

  const doDelete = async (id: string) => {
    if (!confirm(`Xoá chunk "${id}" khỏi corpus? (chunk sẽ bị ẩn và corpus sẽ nạp lại)`)) return;
    setBusy(id); setMsg(null);
    const r = await adminDeleteChunk(id);
    setBusy(null);
    if (!r.ok) { setMsg({ text: r.error || "Không xoá được chunk", ok: false }); return; }
    setMsg({ text: `Đã xoá chunk ${id}. Corpus đã nạp lại.`, ok: true });
    void load();
  };

  const startEdit = (c: AdminChunk) => {
    setEditId(c.id);
    setEditText(c.text || c.text_preview || "");
    setOpenId(c.id);
  };

  const doSave = async (id: string) => {
    if (!editText.trim()) return;
    setBusy(id); setMsg(null);
    const r = await adminUpdateChunkText(id, editText.trim());
    setBusy(null);
    if (!r.ok) { setMsg({ text: r.error || "Không sửa được chunk", ok: false }); return; }
    setMsg({ text: `Đã lưu chunk ${id} và nạp lại corpus.`, ok: true });
    setEditId(null);
    void load();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <div className="flex max-h-[88vh] w-full max-w-5xl flex-col rounded border border-input bg-card">
        <div className="flex items-center gap-3 border-b border-border px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-brand">📄 Chunks sổ tay sinh viên / corpus</h2>
            <p className="text-[11px] text-muted-foreground">Xem/sửa/xoá chunk đang được AI dùng. Chunk TL-* là tri thức đã duyệt; sửa sẽ cập nhật tri thức và nạp lại corpus.</p>
          </div>
          <button onClick={onClose} className="ml-auto rounded-control border border-input px-2.5 py-1 text-xs text-muted-foreground hover:bg-muted">✕ Đóng</button>
        </div>

        <div className="flex gap-2 border-b border-border px-4 py-2.5">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tìm theo id / heading / nội dung..." className="flex-1 rounded-control border border-input bg-background px-3 py-1.5 text-xs outline-none focus:border-ring" />
          <button onClick={() => void load()} className="rounded-control border border-input px-3 py-1.5 text-xs text-muted-foreground hover:bg-muted">Tìm / Tải lại</button>
        </div>

        {msg && <p className={`border-b border-border px-4 py-2 text-xs ${msg.ok ? "text-brand" : "text-destructive"}`}>{msg.text}</p>}

        <div className="min-h-0 flex-1 overflow-y-auto p-3">
          {loading && <p className="text-xs text-muted-foreground">Đang tải...</p>}
          {!loading && <p className="mb-2 text-[11px] text-muted-foreground">Tổng: {chunks.length} chunk</p>}
          <div className="space-y-2">
            {chunks.map((c) => {
              const isTL = c.id.startsWith("TL-");
              return (
              <div key={c.id} className="rounded-control border border-border bg-background p-3">
                <div className="flex flex-wrap items-start gap-2">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                      <span className="font-mono text-foreground">{c.id}</span>
                      <span>tr.{c.page_start}{c.page_end !== c.page_start ? `-${c.page_end}` : ""}</span>
                      {isTL && <span className="rounded-full border border-brand-border bg-brand-soft px-2 py-0.5 text-[10px] text-brand">tri thức</span>}
                      {c.tags_manual && <span className="rounded-full border border-warning-border bg-warning-soft px-2 py-0.5 text-[10px] text-warning">tag tay</span>}
                    </div>
                    <p className="mt-1 text-xs font-medium text-foreground">{c.heading || "(không heading)"}</p>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {(c.tags || []).map((t) => <span key={t} className="rounded-full border border-border bg-muted px-2 py-0.5 text-[10px] font-mono">#{t}</span>)}
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <button onClick={() => setOpenId(openId === c.id ? null : c.id)} className="rounded-control border border-input px-2 py-1 text-[11px] text-muted-foreground hover:bg-muted">{openId === c.id ? "Ẩn" : "Xem"}</button>
                    <button onClick={() => startEdit(c)} className="rounded-control border border-input px-2 py-1 text-[11px] text-muted-foreground hover:bg-muted">Sửa</button>
                    <button disabled={busy === c.id} onClick={() => void doDelete(c.id)} className="rounded-control border border-destructive/40 px-2 py-1 text-[11px] text-destructive hover:bg-destructive/10 disabled:opacity-40">{busy === c.id ? "..." : "Xoá"}</button>
                  </div>
                </div>
                {openId === c.id && editId !== c.id && (
                  <pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap rounded-control border border-border bg-card p-2 text-[11px] leading-relaxed text-muted-foreground">{c.text_preview}</pre>
                )}
                {editId === c.id && (
                  <div className="mt-2 space-y-2">
                    <textarea value={editText} onChange={(e) => setEditText(e.target.value)} rows={10} className="w-full resize-y rounded-control border border-input bg-card px-3 py-2 text-[11px] leading-relaxed outline-none focus-visible:ring-3" />
                    <p className="text-[11px] text-muted-foreground">{isTL ? "Chunk tri thức: lưu sẽ cập nhật bản ghi tri thức và nạp lại corpus." : "Chunk sổ tay: lưu sẽ ghi override và nạp lại corpus (re-embed)."}</p>
                    <div className="flex gap-2">
                      <button disabled={busy === c.id || !editText.trim()} onClick={() => void doSave(c.id)} className="rounded-control bg-brand px-3 py-1.5 text-xs font-medium text-brand-foreground hover:opacity-90 disabled:opacity-40">Lưu chunk</button>
                      <button disabled={busy === c.id} onClick={() => setEditId(null)} className="rounded-control border border-input px-3 py-1.5 text-xs text-muted-foreground hover:bg-muted">Huỷ</button>
                    </div>
                  </div>
                )}
              </div>
            );})}
          </div>
        </div>
      </div>
    </div>
  );
}
