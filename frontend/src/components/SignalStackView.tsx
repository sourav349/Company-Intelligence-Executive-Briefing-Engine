import React, { useEffect, useState } from "react";
import { Building, ExternalLink, FileUp, Layers, Loader2, Play, Shield, Sparkles, Users, Globe2 } from "lucide-react";
import { api } from "../api/client";
import type { Company, Competitor, NavTab, Source } from "../types";

interface Props {
  company: Company | null;
  onNavigate: (tab: NavTab) => void;
}

export const SignalStackView: React.FC<Props> = ({ company, onNavigate }) => {
  const [cat, setCat] = useState<"customers" | "competitors" | "market" | "internal">("customers");
  const [sources, setSources] = useState<Source[]>([]);
  const [competitors, setCompetitors] = useState<Competitor[]>([]);
  const [internalDocs, setInternalDocs] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [building, setBuilding] = useState(false);
  const [crawling, setCrawling] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [msg, setMsg] = useState("");

  const loadAll = async () => {
    if (!company) return;
    setLoading(true);
    try {
      const [srcs, comps, docs] = await Promise.all([
        api.listSources(company.id),
        api.listCompetitors(company.id),
        api.listInternalDocs(company.id),
      ]);
      setSources(srcs);
      setCompetitors(comps);
      setInternalDocs(docs);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [company?.id]);

  if (!company) {
    return <div className="bg-white rounded-xl border border-slate-200 p-8 text-sm text-slate-500">Select or create a company first.</div>;
  }

  const handleBuild = async () => {
    setBuilding(true);
    setMsg("");
    try {
      const res = await api.buildSignalStack(company.id);
      await loadAll();
      setMsg(
        `Built Signal Stack: ${res.competitors_count} competitor profiles, ${res.approved_sources_total} approved sources (${res.sources_added} added).`
      );
    } catch (e: any) {
      setMsg(`Error: ${e.message}`);
    } finally {
      setBuilding(false);
    }
  };

  const handleMonitorNow = async () => {
    setCrawling(true);
    setMsg("");
    try {
      const res = await api.monitorSources(company.id);
      await loadAll();
      setMsg(
        `Monitoring crawl complete: ${res.sources_checked} sources checked, ${res.new_signals_created} new signals extracted, ${res.duplicates_skipped} duplicates skipped.`
      );
    } catch (e: any) {
      setMsg(`Error: ${e.message}`);
    } finally {
      setCrawling(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setMsg("");
    try {
      const res = await api.uploadInternalDoc(company.id, file);
      await loadAll();
      setMsg(`Uploaded & analyzed ${res.filename} (${res.row_or_page_count} rows/pages) -> ${res.signals_created} internal intelligence signals created.`);
    } catch (err: any) {
      setMsg(`Upload error: ${err.message}`);
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const filteredSources = sources.filter((s) => s.category === cat);
  const counts = {
    customers: sources.filter((s) => s.category === "customers").length,
    competitors: sources.filter((s) => s.category === "competitors").length,
    market: sources.filter((s) => s.category === "market").length,
    internal: sources.filter((s) => s.category === "internal").length,
  };

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-slate-900">Signal Stack — 4 Intelligence Pillars</h2>
            <p className="text-sm text-slate-600 mt-0.5">
              Every selected source includes a strategic justification and Specificity / Recency / Credibility scores.
            </p>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <button
              onClick={handleBuild}
              disabled={building}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium"
            >
              {building ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
              <span>{building ? "Discovering..." : "Build / Discover Signal Stack"}</span>
            </button>
            <button
              onClick={handleMonitorNow}
              disabled={crawling || sources.length === 0}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-xs font-medium"
            >
              {crawling ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
              <span>{crawling ? "Crawling Sources..." : "Crawl & Extract Signals"}</span>
            </button>
            <button
              onClick={() => onNavigate("feed")}
              className="px-3 py-2 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              View Feed →
            </button>
          </div>
        </div>

        {msg && (
          <div className="mt-3 text-xs bg-indigo-50 text-indigo-800 border border-indigo-200 rounded-lg px-3 py-2">
            {msg}
          </div>
        )}

        <div className="mt-5 grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[
            { id: "customers", label: "Customers", icon: Users },
            { id: "competitors", label: "Competitors", icon: Building },
            { id: "market", label: "Market & Policy", icon: Globe2 },
            { id: "internal", label: "Internal Intel", icon: Shield },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = cat === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setCat(tab.id as any)}
                className={`flex items-center justify-between p-3 rounded-lg border text-left transition-all ${
                  active
                    ? "border-indigo-600 bg-indigo-50 text-indigo-950 shadow-sm"
                    : "border-slate-200 hover:bg-slate-50 text-slate-700"
                }`}
              >
                <div className="flex items-center gap-2 text-xs font-semibold">
                  <Icon className="w-4 h-4" />
                  <span>{tab.label}</span>
                </div>
                <span className="text-xs font-bold px-2 py-0.5 rounded-full bg-white border border-slate-200">
                  {counts[tab.id as keyof typeof counts]}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {cat === "competitors" && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
          <h3 className="text-base font-bold text-slate-900 mb-3">
            Tracked Competitors & Substitutes ({competitors.length})
          </h3>
          {competitors.length === 0 ? (
            <p className="text-xs text-slate-500">Click "Build / Discover Signal Stack" to identify 5–10 relevant competitors.</p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {competitors.map((comp) => (
                <div key={comp.id} className="rounded-lg border border-slate-200 p-4 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-sm text-slate-900">{comp.name}</span>
                    <span className="text-[11px] uppercase font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
                      {comp.competitor_type}
                    </span>
                  </div>
                  {comp.website_url && (
                    <a href={comp.website_url} target="_blank" rel="noreferrer" className="text-xs text-indigo-600 hover:underline inline-flex items-center gap-1">
                      <span>{comp.website_url}</span>
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                  <p className="text-xs text-slate-700">
                    <span className="font-semibold">Why it matters:</span> {comp.why_it_matters}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    <span className="font-semibold">Monitoring focus:</span> {comp.monitoring_focus}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {cat === "internal" && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h3 className="text-base font-bold text-slate-900">Upload Internal Intelligence</h3>
              <p className="text-xs text-slate-600">
                Supports CSV, Excel (.xlsx), PDF, and TXT/Markdown (CRM exports, call transcripts, support tickets, feedback).
              </p>
            </div>
            <label className="cursor-pointer inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium">
              {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileUp className="w-4 h-4" />}
              <span>{uploading ? "Analyzing File..." : "Upload CSV / XLSX / PDF / TXT"}</span>
              <input type="file" accept=".csv,.xlsx,.xlsm,.pdf,.txt,.md" onChange={handleFileUpload} className="hidden" />
            </label>
          </div>

          {internalDocs.length > 0 && (
            <div className="space-y-3 pt-2">
              {internalDocs.map((doc) => {
                const s = doc.extracted_summary || {};
                return (
                  <div key={doc.id} className="rounded-lg border border-slate-200 p-4 bg-slate-50 space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900">{doc.filename}</span>
                      <span className="text-slate-500">
                        {doc.file_type.toUpperCase()} · {doc.row_or_page_count} records/pages
                      </span>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                      <div>
                        <div className="font-semibold text-rose-800">Recurring Objections ({(s.recurring_objections || []).length})</div>
                        <ul className="list-disc list-inside text-slate-700">
                          {(s.recurring_objections || []).slice(0, 3).map((x: any, i: number) => (
                            <li key={i}>{x.theme}</li>
                          ))}
                        </ul>
                      </div>
                      <div>
                        <div className="font-semibold text-amber-800">Lost-Deal Reasons ({(s.lost_deal_reasons || []).length})</div>
                        <ul className="list-disc list-inside text-slate-700">
                          {(s.lost_deal_reasons || []).slice(0, 3).map((x: any, i: number) => (
                            <li key={i}>{x.reason}</li>
                          ))}
                        </ul>
                      </div>
                      <div>
                        <div className="font-semibold text-emerald-800">Product Requests ({(s.product_requests || []).length})</div>
                        <ul className="list-disc list-inside text-slate-700">
                          {(s.product_requests || []).slice(0, 3).map((x: any, i: number) => (
                            <li key={i}>{x.request}</li>
                          ))}
                        </ul>
                      </div>
                      <div>
                        <div className="font-semibold text-indigo-800">Emerging Risks ({(s.emerging_risks || []).length})</div>
                        <ul className="list-disc list-inside text-slate-700">
                          {(s.emerging_risks || []).slice(0, 3).map((x: any, i: number) => (
                            <li key={i}>{x.risk}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <Layers className="w-4 h-4 text-indigo-600" />
            <span>{cat.toUpperCase()} Sources ({filteredSources.length})</span>
          </h3>
        </div>
        {loading ? (
          <div className="text-xs text-slate-500">Loading sources...</div>
        ) : filteredSources.length === 0 ? (
          <div className="text-xs text-slate-500">No sources in this category yet.</div>
        ) : (
          <div className="space-y-3">
            {filteredSources.map((src) => (
              <div key={src.id} className="rounded-lg border border-slate-200 p-4 text-xs space-y-2">
                <div className="flex items-start justify-between gap-2 flex-wrap">
                  <div>
                    <div className="font-bold text-sm text-slate-900">{src.name}</div>
                    {src.url.startsWith("http") ? (
                      <a href={src.url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline break-all">
                        {src.url}
                      </a>
                    ) : (
                      <span className="text-slate-500 font-mono">{src.url}</span>
                    )}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 font-medium">{src.source_type}</span>
                    <span
                      className={`px-2 py-0.5 rounded-full font-medium ${
                        src.approval_status === "approved"
                          ? "bg-emerald-100 text-emerald-800"
                          : src.approval_status === "discovered"
                          ? "bg-amber-100 text-amber-800"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {src.approval_status}
                    </span>
                  </div>
                </div>
                <p className="text-slate-700">
                  <span className="font-semibold text-slate-900">Reason for inclusion:</span> {src.reason_for_inclusion}
                </p>
                <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-500 pt-1">
                  <span>Specificity: <strong className="text-slate-800">{src.specificity_score}</strong></span>
                  <span>Recency: <strong className="text-slate-800">{src.recency_score}</strong></span>
                  <span>Credibility: <strong className="text-slate-800">{src.credibility_score}</strong> ({src.credibility_tier})</span>
                  <span>Health: <strong className="text-slate-800">{src.health_status}</strong></span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
