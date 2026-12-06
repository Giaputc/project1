"use client";

// components/TagManager.tsx — Admin: quản lý ĐỊNH NGHĨA tag (routing input)
// Sửa description / synonyms / thêm ví dụ câu hỏi (exemplars) / thêm / xoá tag.

import { useCallback, useEffect, useState } from "react";
import {
  adminAddTag,
  adminDeleteTag,
  adminListTags,
  adminUpdateTag,
  listKnowledge,
  listTagProposals,
  reviewTagProposal,
  updateDoc,
  deleteDoc,
  type AdminTag,
  type KnowledgeEntry,
  type TagProposal,
} from "@/lib/api";

interface Props {
  onClose: () => void;
  canManageDef?: boolean;
}

/** Editor chip-list: nhập rồi Enter → thêm chip */
function ChipInput({
  values,
  onChange,
  placeholder,
}: {
  values: string[];
  onChange: (v: string[]) => void;
  placeholder: string;
}) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const v = draft.trim();
    if (v && !values.includes(v)) onChange([...values, v]);
    setDraft("");
  };
  return (
    <div className="rounded-control border border-input bg-background p-2">
      <div className="flex flex-wrap gap-1.5">
        {values.map((v) => (
          <span
            key={v}
            className="rounded-full border border-input bg-muted px-2 py-0.5 text-[11px] text-foreground"
          >
            {v}
            <button
              onClick={() => onChange(values.filter((x) => x !== v))}
              className="ml-1.5 text-muted-foreground hover:text-destructive"
              title="Xoá"
            >
              ×
            </button>
          </span>
        ))}
      </div>
      <div className="mt-1.5 flex gap-1.5">
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), add())}
          placeholder={placeholder}
          className="flex-1 bg-transparent text-xs text-foreground outline-none placeholder:text-muted-foreground/70"
        />
        <button
          onClick={add}
          className="rounded border border-input px-2 text-xs text-muted-foreground hover:border-input"
        >
          + thêm
        </button>
      </div>
    </div>
  );
}

export default function TagManager({ onClose, canManageDef = true }: Props) {
  const [tags, setTags] = useState<AdminTag[] | null>(null);
  const [proposals, setProposals] = useState<TagProposal[]>([]);
  const [q, setQ] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);
  const [draft, setDraft] = useState<{
    description: string;
    synonyms: string[];
    examples: string[];
  }>({ description: "", synonyms: [], examples: [] });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [newTag, setNewTag] = useState({ id: "", description: "" });

  // nội dung tri thức theo hashtag
  const [contentByTag, setContentByTag] = useState<Record<string, KnowledgeEntry[]>>({});
  const [contentLoading, setContentLoading] = useState<string | null>(null);
  const [editContentId, setEditContentId] = useState<string | null>(null);
  const [cTitle, setCTitle] = useState("");
  const [cText, setCText] = useState("");
  const [cTag, setCTag] = useState("");
  const [cSource, setCSource] = useState("");

  const reload = useCallback(() => {
    if (canManageDef) {
      adminListTags()
        .then(setTags)
        .catch((e) => setMsg(`✗ ${String(e)}`));
      listTagProposals("cho_duyet").then(setProposals).catch(() => {});
    } else {
      // cán bộ: chỉ xem danh sách tag + nội dung theo hashtag
      void (async () => {
        try {
          const { listTags } = await import("@/lib/api");
          const r = await listTags();
          const mapped = (r.tags || []).map((t: any) => ({
            id: t.id,
            hashtag: t.hashtag || `#${t.id}`,
            description: t.description || "",
            synonyms: t.synonyms || [],
            examples: t.examples || [],
            n_chunks_rule: 0,
            n_chunks_now: 0,
          }));
          setTags(mapped as any);
        } catch (e) {
          setMsg(`✗ ${String(e)}`);
        }
      })();
      setProposals([]);
    }
  }, [canManageDef]);
  useEffect(reload, [reload]);

  const doReviewProposal = async (id: string, action: "duyet" | "tu_choi") => {
    setBusy(true); setMsg(null);
    const r = await reviewTagProposal(id, action);
    setBusy(false);
    if (!r.ok) { setMsg(`✗ ${r.error || "Không xử lý được hashtag"}`); return; }
    setMsg(action === "duyet" ? "✓ Đã duyệt hashtag" : "✓ Đã từ chối hashtag");
    reload();
  };

  const loadContent = async (tagId: string) => {
    setContentLoading(tagId);
    const r = await listKnowledge(undefined, undefined, tagId);
    setContentByTag((prev) => ({ ...prev, [tagId]: r.items }));
    setContentLoading((cur) => (cur === tagId ? null : cur));
  };

  const openTag = (t: AdminTag) => {
    if (openId === t.id) {
      setOpenId(null);
      return;
    }
    setOpenId(t.id);
    setDraft({
      description: t.description,
      synonyms: [...t.synonyms],
      examples: [...(t.examples ?? [])],
    });
    setMsg(null);
    void loadContent(t.id);
  };

  const startEditContent = (c: KnowledgeEntry) => {
    setEditContentId(c.id);
    setCTitle(c.title || "");
    setCText(c.text || "");
    setCTag(c.tag || "");
    setCSource(c.source || "");
  };

  const saveContent = async (tagId: string) => {
    if (!editContentId) return;
    if (!cTitle.trim() || !cText.trim() || !cTag.trim()) {
      setMsg("✗ Tiêu đề, nội dung và hashtag là bắt buộc");
      return;
    }
    setBusy(true); setMsg(null);
    const r = await updateDoc(editContentId, { title: cTitle.trim(), text: cText.trim(), tag: cTag.trim(), source: cSource.trim() || null });
    setBusy(false);
    if (!r.ok) { setMsg(`✗ ${r.error || "Không lưu được nội dung"}`); return; }
    setMsg("✓ Đã lưu nội dung. Nếu tri thức đã duyệt, admin cần nạp lại corpus để AI dùng nội dung mới.");
    setEditContentId(null);
    await loadContent(tagId);
  };

  const deleteContent = async (tagId: string, id: string) => {
    if (!confirm(`Xoá nội dung tri thức ${id}?`)) return;
    setBusy(true); setMsg(null);
    const r = await deleteDoc(id);
    setBusy(false);
    if (!r.ok) { setMsg(`✗ ${r.error || "Không xoá được nội dung"}`); return; }
    if (r.reloaded === false) setMsg(`✓ Đã xoá ${id}, nhưng nạp lại corpus lỗi: ${r.reload_error || "unknown"}`);
    else setMsg(`✓ Đã xoá nội dung ${id}.`);
    await loadContent(tagId);
  };

  const saveTag = async (id: string) => {
    setBusy(true);
    setMsg(null);
    try {
      const r = await adminUpdateTag(id, draft);
      if (r.ok) {
        setMsg(`✓ Đã cập nhật #${id} — routing áp dụng ngay`);
        reload();
      } else setMsg(`✗ ${r.error}`);
    } catch (e) {
      setMsg(`✗ ${String(e)}`);
    } finally {
      setBusy(false);
    }
  };

  const delTag = async (id: string) => {
    if (!confirm(`Xoá hashtag #${id}? Sẽ xoá luôn nội dung tri thức, câu hỏi chờ rà soát và đề xuất hashtag liên quan.`)) return;
    setBusy(true);
    try {
      const r = await adminDeleteTag(id);
      setMsg(r.ok ? `✓ Đã xoá #${id}` : `✗ ${r.error}`);
      setOpenId(null);
      reload();
    } catch (e) {
      setMsg(`✗ ${String(e)}`);
    } finally {
      setBusy(false);
    }
  };

  const addTag = async () => {
    if (!newTag.id.trim() || !newTag.description.trim()) return;
    setBusy(true);
    try {
      const r = await adminAddTag({
        id: newTag.id.trim(),
        description: newTag.description.trim(),
      });
      if (r.ok) {
        setMsg(`✓ Đã thêm #${newTag.id} — thêm chunk + ví dụ để routing hoạt động`);
        setAdding(false);
        setNewTag({ id: "", description: "" });
        reload();
      } else setMsg(`✗ ${r.error}`);
    } catch (e) {
      setMsg(`✗ ${String(e)}`);
    } finally {
      setBusy(false);
    }
  };

  const shown = (tags ?? []).filter(
    (t) =>
      !q ||
      t.id.includes(q.toLowerCase()) ||
      t.description.toLowerCase().includes(q.toLowerCase()),
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <div className="flex max-h-[85vh] w-full max-w-2xl flex-col rounded border border-input bg-card">
        {/* Header */}
        <div className="flex items-center gap-3 border-b border-border px-4 py-3">
          <h2 className="text-sm font-semibold text-brand">
            🏷 Quản lý định nghĩa hashtag (routing input)
          </h2>
          <button
            onClick={onClose}
            className="ml-auto rounded-control border border-input px-2.5 py-1 text-xs text-muted-foreground hover:bg-muted"
          >
            ✕ Đóng
          </button>
        </div>

        {/* Tìm kiếm + thêm */}
        <div className="flex gap-2 border-b border-border px-4 py-2.5">
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Tìm theo id / mô tả..."
            className="flex-1 rounded-control border border-input bg-background px-3 py-1.5 text-xs outline-none focus:border-ring"
          />
          {canManageDef && (
          <button
            onClick={() => setAdding(!adding)}
            className="rounded-control bg-brand px-3 py-1.5 text-xs font-medium text-brand-foreground hover:opacity-90"
          >
            + Tag mới
          </button>
          )}
        </div>

        {/* Thêm tag mới */}
        {adding && canManageDef && (
          <div className="space-y-2 border-b border-border bg-background px-4 py-3">
            <input
              value={newTag.id}
              onChange={(e) =>
                setNewTag({ ...newTag, id: e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, "-") })
              }
              placeholder="id (a-z, 0-9, dấu -) vd: nop-phi-khac"
              className="w-full rounded-control border border-input bg-background px-3 py-1.5 font-mono text-xs outline-none focus:border-ring"
            />
            <textarea
              value={newTag.description}
              onChange={(e) => setNewTag({ ...newTag, description: e.target.value })}
              placeholder="Mô tả chủ đề (dùng để embedding so khớp câu hỏi)..."
              rows={2}
              className="w-full resize-none rounded-control border border-input bg-background px-3 py-1.5 text-xs outline-none focus:border-ring"
            />
            <button
              onClick={addTag}
              disabled={busy || !newTag.id.trim() || !newTag.description.trim()}
              className="rounded-control bg-brand px-3 py-1.5 text-xs font-medium text-brand-foreground hover:opacity-90 disabled:opacity-40"
            >
              Thêm tag
            </button>
          </div>
        )}

        {msg && (
          <p className="border-b border-border px-4 py-2 text-xs text-foreground">{msg}</p>
        )}

        {/* Hashtag đề xuất chờ duyệt */}
        {proposals.length > 0 && (
          <div className="border-b border-border px-4 py-3">
            <p className="mb-2 text-xs font-medium text-foreground">Hashtag do cán bộ đề xuất (chờ duyệt)</p>
            <div className="space-y-2">
              {proposals.map((p) => (
                <div key={p.id} className="flex flex-wrap items-center gap-2 rounded-control border border-amber-500/30 bg-amber-500/5 px-3 py-2 text-xs">
                  <span className="font-mono font-medium text-foreground">{p.hashtag || `#${p.tag_id}`}</span>
                  {p.phong_ban && <span className="rounded-full border border-border bg-muted px-2 py-0.5 text-[10px]">{p.phong_ban}</span>}
                  {p.proposed_display && <span className="text-muted-foreground">· {p.proposed_display}</span>}
                  <div className="ml-auto flex gap-1.5">
                    <button disabled={busy} onClick={() => void doReviewProposal(p.id, "duyet")}
                      className="rounded-control border border-brand-border px-2 py-1 text-[11px] text-brand hover:bg-brand-soft disabled:opacity-40">Duyệt</button>
                    <button disabled={busy} onClick={() => void doReviewProposal(p.id, "tu_choi")}
                      className="rounded-control border border-destructive/30 px-2 py-1 text-[11px] text-destructive hover:bg-destructive/10 disabled:opacity-40">Từ chối</button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Danh sách tag */}
        <div className="min-h-0 flex-1 space-y-1.5 overflow-y-auto p-3">
          {tags === null && <p className="text-xs text-muted-foreground">Đang tải...</p>}
          {shown.map((t) => (
            <div key={t.id} className="rounded-control border border-border bg-background">
              <button
                onClick={() => openTag(t)}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-xs"
              >
                <span className="font-mono text-brand">#{t.id}</span>
                <span className="truncate text-muted-foreground">{t.description}</span>
                <span className="ml-auto shrink-0 text-[10px] text-muted-foreground/70">
                  {t.n_chunks_now} chunk ·{" "}
                  {(t.examples?.length ?? 0) > 0 && `${t.examples!.length} ví dụ`}
                </span>
              </button>

              {openId === t.id && (
                <div className="space-y-3 border-t border-border p-3">
                  {canManageDef && (
                    <>
                      <div>
                        <p className="mb-1 text-[11px] text-muted-foreground">
                          Mô tả (embed so khớp câu hỏi):
                        </p>
                        <textarea
                          value={draft.description}
                          onChange={(e) =>
                            setDraft({ ...draft, description: e.target.value })
                          }
                          rows={3}
                          className="w-full resize-none rounded-control border border-input bg-background px-3 py-2 text-xs leading-relaxed outline-none focus:border-ring"
                        />
                      </div>
                      <div>
                        <p className="mb-1 text-[11px] text-muted-foreground">
                          Từ đồng nghĩa (bổ sung khớp):
                        </p>
                        <ChipInput
                          values={draft.synonyms}
                          onChange={(v) => setDraft({ ...draft, synonyms: v })}
                          placeholder="vd: học phí, tiền học..."
                        />
                      </div>
                      <div>
                        <p className="mb-1 text-[11px] text-foreground">
                          ✨ Câu ví dụ (exemplar — routing mạnh nhất):
                        </p>
                        <ChipInput
                          values={draft.examples}
                          onChange={(v) => setDraft({ ...draft, examples: v })}
                          placeholder="vd: Học phí kỳ này bao nhiêu?"
                        />
                      </div>
                      <div className="flex gap-2">
                        <button
                          onClick={() => saveTag(t.id)}
                          disabled={busy}
                          className="rounded-control bg-brand px-3 py-1.5 text-xs font-medium text-brand-foreground hover:opacity-90 disabled:opacity-50"
                        >
                          💾 Lưu (re-embed + áp dụng)
                        </button>
                        <button
                          onClick={() => delTag(t.id)}
                          disabled={busy}
                          className="rounded-control border border-red-800 px-3 py-1.5 text-xs text-destructive hover:bg-destructive/10 disabled:opacity-50"
                        >
                          🗑 Xoá tag
                        </button>
                      </div>
                    </>
                  )}

                  <div className="rounded-control border border-border bg-card p-3">
                    <div className="mb-2 flex items-center gap-2">
                      <p className="text-xs font-medium text-foreground">Nội dung tri thức có hashtag #{t.id}</p>
                      <button onClick={() => void loadContent(t.id)} className="ml-auto rounded-control border border-input px-2 py-1 text-[11px] text-muted-foreground hover:bg-muted">Tải lại</button>
                    </div>
                    {contentLoading === t.id && <p className="text-xs text-muted-foreground">Đang tải...</p>}
                    {(contentByTag[t.id] || []).length === 0 && contentLoading !== t.id && (
                      <p className="text-xs text-muted-foreground">Chưa có nội dung tri thức nào gắn hashtag này.</p>
                    )}
                    <div className="space-y-2">
                      {(contentByTag[t.id] || []).map((c) => (
                        <div key={c.id} className="rounded-control border border-border bg-background p-2.5">
                          <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                            <span className="font-mono">{c.id}</span>
                            <span className={`rounded-full border px-2 py-0.5 text-[10px] ${c.status === "da_duyet" ? "border-brand-border bg-brand-soft text-brand" : c.status === "tu_choi" ? "border-destructive/40 text-destructive" : "border-warning-border text-warning"}`}>{c.status}</span>
                            {c.phong_ban && <span className="rounded-full border border-border bg-muted px-2 py-0.5 text-[10px]">{c.phong_ban}</span>}
                          </div>
                          {editContentId === c.id ? (
                            <div className="mt-2 space-y-2">
                              <input value={cTitle} onChange={(e) => setCTitle(e.target.value)} placeholder="Tiêu đề" className="h-9 w-full rounded-control border border-input bg-background px-3 text-xs outline-none focus-visible:ring-3" maxLength={200} />
                              <textarea value={cText} onChange={(e) => setCText(e.target.value)} rows={5} placeholder="Nội dung" className="w-full resize-none rounded-control border border-input bg-background px-3 py-2 text-xs outline-none focus-visible:ring-3" maxLength={8000} />
                              <div className="flex gap-2">
                                <input value={cTag} onChange={(e) => setCTag(e.target.value)} placeholder="Hashtag" className="h-9 w-full rounded-control border border-input bg-background px-3 text-xs outline-none focus-visible:ring-3" maxLength={64} />
                                <input value={cSource} onChange={(e) => setCSource(e.target.value)} placeholder="Nguồn" className="h-9 w-full rounded-control border border-input bg-background px-3 text-xs outline-none focus-visible:ring-3" maxLength={300} />
                              </div>
                              <div className="flex gap-2">
                                <button disabled={busy} onClick={() => void saveContent(t.id)} className="rounded-control bg-brand px-3 py-1.5 text-xs font-medium text-brand-foreground hover:opacity-90 disabled:opacity-40">Lưu nội dung</button>
                                <button disabled={busy} onClick={() => setEditContentId(null)} className="rounded-control border border-input px-3 py-1.5 text-xs text-muted-foreground hover:bg-muted">Huỷ</button>
                              </div>
                            </div>
                          ) : (
                            <>
                              <p className="mt-1 text-xs font-medium text-foreground">{c.title}</p>
                              <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-muted-foreground">{c.text}</p>
                              {c.source && (
                                <p className="mt-1 text-[11px] text-muted-foreground">
                                  Tài liệu: {/^https?:\/\//i.test(c.source) ? (
                                    <a href={c.source} target="_blank" rel="noreferrer noopener" className="text-brand underline underline-offset-2 break-all">{c.source}</a>
                                  ) : <span className="break-all">{c.source}</span>}
                                </p>
                              )}
                              <div className="mt-2 flex gap-2">
                                <button onClick={() => startEditContent(c)} className="rounded-control border border-input px-2 py-1 text-[11px] text-muted-foreground hover:bg-muted">Sửa nội dung</button>
                                <button disabled={busy} onClick={() => void deleteContent(t.id, c.id)} className="rounded-control border border-destructive/40 px-2 py-1 text-[11px] text-destructive hover:bg-destructive/10 disabled:opacity-40">Xoá</button>
                              </div>
                            </>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          ))}
          {tags !== null && shown.length === 0 && (
            <p className="text-xs text-muted-foreground">Không khớp tìm kiếm.</p>
          )}
        </div>

        <p className="border-t border-border px-4 py-2 text-[11px] text-muted-foreground/70">
          Sửa/exemplar → server re-embed mô tả + ví dụ rồi nạp lại corpus — câu hỏi
          sau đã dùng routing mới. Tag mới chưa có chunk nào mang → thêm chunk tay ở
          khung Nguồn.
        </p>
      </div>
    </div>
  );
}
