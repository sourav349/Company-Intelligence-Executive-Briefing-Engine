import React, { useEffect, useState } from "react";
import { Download, ExternalLink, FileText, Loader2, Mail, Sparkles } from "lucide-react";
import { api } from "../api/client";
import type { BriefAction, Company, MondayBrief } from "../types";

interface Props {
  company: Company | null;
}

export const MondayBriefView: React.FC<Props> = ({ company }) => {
  const [briefs, setBriefs] = useState<MondayBrief[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [generating, setGenerating] = useState(false);
  const [showEmailPreview, setShowEmailPreview] = useState(false);
  const [msg, setMsg] = useState("");

  const load = async () => {
    if (!company) return;
    const list = await api.listBriefs(company.id);
    setBriefs(list);
    if (list.length > 0 && !selectedId) {
      setSelectedId(list[0].id);
    }
  };

  useEffect(() => {
    setSelectedId(null);
    load();
  }, [company?.id]);

  if (!company) {
    return <div className="bg-white rounded-xl border border-slate-200 p-8 text-sm text-slate-500">Select or create a company first.</div>;
  }

  const activeBrief = briefs.find((b) => b.id === selectedId) || briefs[0] || null;

  const handleGenerate = async () => {
    setGenerating(true);
    setMsg("");
    try {
      const b = await api.generateBrief(company.id);
      setBriefs((prev) => [b, ...prev]);
      setSelectedId(b.id);
      setMsg(`Generated "${b.title}" from ${b.signal_count_used} verified/analyzed signals.`);
    } catch (e: any) {
      setMsg(`Error: ${e.message}`);
    } finally {
      setGenerating(false);
    }
  };

  const handleActionStatus = async (act: BriefAction, status: string) => {
    const updated = await api.updateActionStatus(company.id, act.id, status);
    setBriefs((prev) =>
      prev.map((b) =>
        b.id === activeBrief?.id
          ? { ...b, actions: b.actions.map((a) => (a.id === act.id ? updated : a)) }
          : b
      )
    );
  };

  const downloadFile = (content: string, filename: string, mime: string) => {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const r = activeBrief?.report_json || {};

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold text-slate-900">Monday Morning Intelligence Brief</h2>
            <p className="text-sm text-slate-600">
              10-section executive report with traceable evidence links, tracked action items, and email/markdown export.
            </p>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {briefs.length > 0 && (
              <select
                value={activeBrief?.id ?? ""}
                onChange={(e) => setSelectedId(Number(e.target.value))}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white"
              >
                {briefs.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.period_end} ({b.trigger_type}) — {b.signal_count_used} signals
                  </option>
                ))}
              </select>
            )}
            <button
              onClick={handleGenerate}
              disabled={generating}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium"
            >
              {generating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
              <span>{generating ? "Generating..." : "Generate Monday Brief"}</span>
            </button>
          </div>
        </div>

        {msg && <div className="mt-3 text-xs bg-indigo-50 text-indigo-800 border border-indigo-200 rounded-lg px-3 py-2">{msg}</div>}
      </div>

      {!activeBrief ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-sm text-slate-500">
          No briefs generated yet for {company.name}. Crawl your Signal Stack first, then click "Generate Monday Brief".
        </div>
      ) : (
        <div className="space-y-6">
          {/* Header & Export Bar */}
          <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-lg font-bold text-slate-900">{activeBrief.title}</h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Window: {activeBrief.period_start} to {activeBrief.period_end} · Engine:{" "}
                <span className="font-mono">{activeBrief.generation_mode}</span> · Signals: {activeBrief.signal_count_used}
              </p>
              {r.metadata?.limitations_note && (
                <p className="text-[11px] text-amber-700 mt-1">{r.metadata.limitations_note}</p>
              )}
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => setShowEmailPreview(!showEmailPreview)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Mail className="w-3.5 h-3.5" />
                <span>{showEmailPreview ? "Structured View" : "Email-Ready Preview"}</span>
              </button>
              <button
                onClick={() => downloadFile(activeBrief.markdown_content, `${company.domain}-monday-brief.md`, "text/markdown")}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Markdown</span>
              </button>
              <button
                onClick={() => downloadFile(activeBrief.email_html_content, `${company.domain}-monday-brief.html`, "text/html")}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-medium hover:bg-slate-800"
              >
                <FileText className="w-3.5 h-3.5" />
                <span>Export Email HTML</span>
              </button>
            </div>
          </div>

          {showEmailPreview ? (
            <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
              <iframe title="Email Brief Preview" srcDoc={activeBrief.email_html_content} className="w-full h-[720px] rounded-lg border border-slate-200" />
            </div>
          ) : (
            <div className="space-y-5">
              {/* 1. Executive Summary */}
              <section className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-3">
                <h4 className="text-base font-bold text-slate-900">1. Executive Summary — Top 5 Developments</h4>
                {(r.executive_summary || []).length === 0 ? (
                  <p className="text-xs text-slate-500">No meaningful developments recorded in this window.</p>
                ) : (
                  <div className="space-y-3">
                    {(r.executive_summary || []).map((item: any, idx: number) => (
                      <div key={idx} className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-sm text-slate-900">{idx + 1}. {item.headline}</span>
                          <span className="font-mono text-indigo-700 font-bold">Score {item.importance_score}</span>
                        </div>
                        <p className="text-slate-700"><span className="font-semibold">Verified Fact:</span> {item.fact}</p>
                        <p className="text-indigo-900"><span className="font-semibold">Implication:</span> {item.implication}</p>
                        {item.source_url && (
                          <a href={item.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-indigo-600 hover:underline">
                            <span>Evidence Link</span><ExternalLink className="w-3 h-3" />
                          </a>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* 2-5 Category Sections */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                {[
                  { title: "2. Customer Signals", key: "customer_signals" },
                  { title: "3. Competitor Intelligence", key: "competitor_intelligence" },
                  { title: "4. Market Intelligence", key: "market_intelligence" },
                  { title: "5. Internal Business Intelligence", key: "internal_business_intelligence" },
                ].map((sec) => {
                  const data = r[sec.key] || {};
                  const items = data.items || [];
                  return (
                    <section key={sec.key} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
                      <h4 className="text-base font-bold text-slate-900">{sec.title}</h4>
                      <p className="text-xs text-slate-600">{data.summary || "No meaningful developments in this category."}</p>
                      <div className="space-y-2">
                        {items.map((it: any, i: number) => (
                          <div key={i} className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1">
                            <div className="font-semibold text-slate-900">
                              {it.theme || it.competitor_or_title || it.development || it.insight}
                            </div>
                            <div className="text-slate-700">{it.what_changed || it.material_impact || it.evidence}</div>
                            {it.why_it_matters && <div className="text-indigo-800">{it.why_it_matters}</div>}
                            {it.source_url && it.source_url.startsWith("http") && (
                              <a href={it.source_url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline inline-flex items-center gap-1">
                                <span>Source</span><ExternalLink className="w-3 h-3" />
                              </a>
                            )}
                          </div>
                        ))}
                      </div>
                    </section>
                  );
                })}
              </div>

              {/* 6 & 7 Opportunities & Risks */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <section className="bg-white rounded-xl border border-emerald-200 p-5 shadow-sm space-y-3">
                  <h4 className="text-base font-bold text-emerald-950">6. Opportunities Identified</h4>
                  {(r.opportunities_identified || []).length === 0 ? (
                    <p className="text-xs text-slate-500">No verified opportunity signals identified in this cycle.</p>
                  ) : (
                    (r.opportunities_identified || []).map((op: any, i: number) => (
                      <div key={i} className="p-3 rounded-lg bg-emerald-50/50 border border-emerald-100 text-xs space-y-1">
                        <div className="font-bold text-slate-900">[{String(op.priority || "medium").toUpperCase()}] {op.opportunity}</div>
                        <div className="text-slate-700"><span className="font-semibold">Evidence:</span> {op.evidence}</div>
                        <div className="text-slate-700"><span className="font-semibold">Impact:</span> {op.impact}</div>
                        <div className="text-emerald-900"><span className="font-semibold">Next step:</span> {op.next_step}</div>
                      </div>
                    ))
                  )}
                </section>

                <section className="bg-white rounded-xl border border-rose-200 p-5 shadow-sm space-y-3">
                  <h4 className="text-base font-bold text-rose-950">7. Risks & Threats</h4>
                  {(r.risks_and_threats || []).length === 0 ? (
                    <p className="text-xs text-slate-500">No significant threats observed in this cycle.</p>
                  ) : (
                    (r.risks_and_threats || []).map((rk: any, i: number) => (
                      <div key={i} className="p-3 rounded-lg bg-rose-50/50 border border-rose-100 text-xs space-y-1">
                        <div className="font-bold text-slate-900">[{String(rk.urgency || "medium").toUpperCase()}] {rk.risk}</div>
                        <div className="text-slate-700"><span className="font-semibold">Evidence:</span> {rk.evidence}</div>
                        <div className="text-rose-900"><span className="font-semibold">Possible Impact:</span> {rk.possible_impact}</div>
                      </div>
                    ))
                  )}
                </section>
              </div>

              {/* 8. Recommended Actions with Live Tracking */}
              <section className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-3">
                <h4 className="text-base font-bold text-slate-900">8. Recommended Actions for This Week (Tracked)</h4>
                <div className="space-y-2.5">
                  {activeBrief.actions.map((act) => (
                    <div key={act.id} className="p-3.5 rounded-lg border border-slate-200 flex items-center justify-between gap-4 flex-wrap text-xs">
                      <div className="space-y-1 max-w-2xl">
                        <div className="font-bold text-slate-900">
                          <span className="uppercase px-1.5 py-0.5 rounded bg-indigo-100 text-indigo-800 mr-1.5">{act.priority}</span>
                          {act.action_text}
                        </div>
                        <div className="text-slate-600">
                          <span className="font-semibold">Owner:</span> {act.suggested_owner} · <span className="font-semibold">Reason:</span> {act.reason}
                        </div>
                      </div>
                      <select
                        value={act.status}
                        onChange={(e) => handleActionStatus(act, e.target.value)}
                        className={`rounded-lg border px-2.5 py-1.5 font-semibold ${
                          act.status === "done"
                            ? "bg-emerald-50 border-emerald-300 text-emerald-800"
                            : act.status === "in_progress"
                            ? "bg-amber-50 border-amber-300 text-amber-800"
                            : "bg-slate-50 border-slate-300 text-slate-700"
                        }`}
                      >
                        <option value="pending">Pending</option>
                        <option value="in_progress">In Progress</option>
                        <option value="done">Done</option>
                      </select>
                    </div>
                  ))}
                </div>
              </section>

              {/* 9. What We Should Watch */}
              <section className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-2">
                <h4 className="text-base font-bold text-slate-900">9. What We Should Watch</h4>
                {(r.what_to_watch || []).length === 0 ? (
                  <p className="text-xs text-slate-500">No additional early developments flagged.</p>
                ) : (
                  <ul className="space-y-2 text-xs">
                    {(r.what_to_watch || []).map((w: any, i: number) => (
                      <li key={i} className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                        <span className="font-bold text-slate-900">{w.topic}:</span> {w.why_watch}
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              {/* 10. Source Appendix */}
              <section className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-3">
                <h4 className="text-base font-bold text-slate-900">10. Source Appendix ({(r.source_appendix || []).length} Citations)</h4>
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500">
                        <th className="py-2 pr-3">Source & Link</th>
                        <th className="py-2 pr-3">Pub / Discovered</th>
                        <th className="py-2 pr-3">Verification & Separate Scores</th>
                        <th className="py-2 pr-3">Evidence Snippet</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {(r.source_appendix || []).map((row: any, i: number) => (
                        <tr key={i}>
                          <td className="py-2 pr-3 max-w-[220px]">
                            <div className="font-semibold text-slate-900">{row.source_name}</div>
                            {String(row.direct_link || "").startsWith("http") ? (
                              <a href={row.direct_link} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline break-all">
                                {row.direct_link}
                              </a>
                            ) : (
                              <span className="font-mono text-slate-500">{row.direct_link}</span>
                            )}
                          </td>
                          <td className="py-2 pr-3 whitespace-nowrap text-slate-600">
                            <div>Pub: {row.publication_date}</div>
                            <div>Disc: {row.discovery_date}</div>
                          </td>
                          <td className="py-2 pr-3 whitespace-nowrap">
                            <span className="px-1.5 py-0.5 rounded bg-slate-100 font-semibold">{row.verification_status}</span>
                            <div className="text-[11px] text-slate-500 mt-1">
                              Rel: {row.source_reliability} · Ev: {row.evidence_strength} · Strat: {row.strategic_relevance}
                            </div>
                          </td>
                          <td className="py-2 pr-3 text-slate-600 max-w-md">"{row.evidence_snippet}"</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
