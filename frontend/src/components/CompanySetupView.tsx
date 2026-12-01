import React, { useState } from "react";
import { ArrowRight, CheckCircle2, Globe, HelpCircle, Loader2, Search, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import type { Company, NavTab } from "../types";

interface Props {
  activeCompany: Company | null;
  onCompanyCreated: (c: Company) => void;
  onCompanyUpdated: (c: Company) => void;
  onNavigate: (tab: NavTab) => void;
}

export const CompanySetupView: React.FC<Props> = ({
  activeCompany,
  onCompanyCreated,
  onCompanyUpdated,
  onNavigate,
}) => {
  const [name, setName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState("");

  const handleCreateAndResearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !websiteUrl.trim()) return;
    setLoading(true);
    setError("");
    setStatusMsg("Creating company record & initiating live website + public web research...");
    try {
      const created = await api.createCompany(name.trim(), websiteUrl.trim());
      onCompanyCreated(created);
      setStatusMsg(`Crawling ${created.website_url} (respecting robots.txt) and analyzing public context...`);
      const researched = await api.runResearch(created.id);
      onCompanyUpdated(researched);
      setName("");
      setWebsiteUrl("");
      setStatusMsg("Initial research complete! Review verified facts vs assumptions below.");
    } catch (err: any) {
      setError(err.message || "Failed to create or research company");
    } finally {
      setLoading(false);
    }
  };

  const handleRerunResearch = async () => {
    if (!activeCompany) return;
    setLoading(true);
    setError("");
    setStatusMsg(`Re-crawling ${activeCompany.website_url} and refreshing initial research...`);
    try {
      const updated = await api.runResearch(activeCompany.id);
      onCompanyUpdated(updated);
      setStatusMsg("Initial research refreshed.");
    } catch (err: any) {
      setError(err.message || "Failed to refresh research");
    } finally {
      setLoading(false);
    }
  };

  const research = activeCompany?.initial_research_json || {};
  const verifiedFacts = research.verified_facts || [];
  const assumptions = research.assumptions || [];
  const pagesCrawled = research.pages_crawled || [];

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div>
            <h2 className="text-xl font-bold text-slate-900">1. Company Setup & Initial Research</h2>
            <p className="text-sm text-slate-600 mt-1">
              Enter any company name and website URL. Signal Stack live-crawls public pages, respects{" "}
              <code className="text-xs bg-slate-100 px-1 py-0.5 rounded">robots.txt</code>, and separates verified
              facts from assumptions before generating the tailored 10-question interview.
            </p>
          </div>
        </div>

        <form onSubmit={handleCreateAndResearch} className="mt-5 grid grid-cols-1 md:grid-cols-12 gap-3">
          <div className="md:col-span-4">
            <label className="block text-xs font-semibold text-slate-600 mb-1">Company Name</label>
            <input
              type="text"
              placeholder="e.g. MeetUniversity"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              required
            />
          </div>
          <div className="md:col-span-5">
            <label className="block text-xs font-semibold text-slate-600 mb-1">Website URL</label>
            <input
              type="text"
              placeholder="e.g. https://www.meetuniversity.com"
              value={websiteUrl}
              onChange={(e) => setWebsiteUrl(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              required
            />
          </div>
          <div className="md:col-span-3 flex items-end">
            <button
              type="submit"
              disabled={loading}
              className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white font-medium text-sm px-4 py-2 transition-colors"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
              <span>{loading ? "Researching..." : "Setup & Research"}</span>
            </button>
          </div>
        </form>

        {statusMsg && (
          <div className="mt-3 text-xs text-indigo-700 bg-indigo-50 border border-indigo-200 rounded-lg px-3 py-2">
            {statusMsg}
          </div>
        )}
        {error && (
          <div className="mt-3 text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
            {error}
          </div>
        )}
      </div>

      {activeCompany && (
        <div className="space-y-6">
          <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-100">
              <div>
                <div className="flex items-center gap-2">
                  <Globe className="w-5 h-5 text-indigo-600" />
                  <h3 className="text-lg font-bold text-slate-900">{activeCompany.name}</h3>
                  <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
                    {activeCompany.status}
                  </span>
                </div>
                <p className="text-xs text-slate-500 mt-0.5">
                  <a href={activeCompany.website_url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline">
                    {activeCompany.website_url}
                  </a>{" "}
                  · Industry: <span className="font-medium text-slate-700">{activeCompany.industry || "Pending"}</span>
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={handleRerunResearch}
                  disabled={loading}
                  className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Re-run Crawl & Research
                </button>
                <button
                  onClick={() => onNavigate("interview")}
                  className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium"
                >
                  <span>Start 10Q AI Interview</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <p className="text-sm text-slate-700 mt-4 leading-relaxed">
              {activeCompany.summary || "Click 'Re-run Crawl & Research' to inspect this company's public presence."}
            </p>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mt-5">
              <div className="bg-slate-50 rounded-lg p-3.5 border border-slate-200">
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                  Products / Services
                </div>
                <ul className="space-y-1 text-xs text-slate-700 list-disc list-inside">
                  {(research.products_services || []).map((p, i) => (
                    <li key={i}>{p}</li>
                  ))}
                </ul>
              </div>
              <div className="bg-slate-50 rounded-lg p-3.5 border border-slate-200">
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                  Customer Segments
                </div>
                <ul className="space-y-1 text-xs text-slate-700 list-disc list-inside">
                  {(research.customer_segments || []).map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              </div>
              <div className="bg-slate-50 rounded-lg p-3.5 border border-slate-200">
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                  Pages Crawled ({pagesCrawled.length})
                </div>
                <ul className="space-y-1.5 text-xs">
                  {pagesCrawled.map((pg, i) => (
                    <li key={i} className="flex items-center justify-between gap-2">
                      <a href={pg.url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline truncate">
                        {pg.url}
                      </a>
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-mono ${
                          pg.ok ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {pg.http_status ?? "ERR"}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-xl border border-emerald-200 p-5 shadow-sm">
              <div className="flex items-center gap-2 text-emerald-800 font-semibold text-sm mb-3">
                <ShieldCheck className="w-4 h-4" />
                <span>Verified Facts (Evidence-Backed)</span>
              </div>
              <div className="space-y-3">
                {verifiedFacts.length === 0 ? (
                  <p className="text-xs text-slate-500">No verified facts extracted yet.</p>
                ) : (
                  verifiedFacts.map((vf, idx) => (
                    <div key={idx} className="p-3 rounded-lg bg-emerald-50/60 border border-emerald-100 text-xs space-y-1">
                      <div className="font-medium text-slate-900 flex items-start gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                        <span>{vf.fact}</span>
                      </div>
                      <div className="text-slate-600 italic pl-5">"{vf.evidence_snippet}"</div>
                      <div className="pl-5">
                        <a href={vf.source_url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline break-all">
                          {vf.source_url}
                        </a>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="bg-white rounded-xl border border-amber-200 p-5 shadow-sm">
              <div className="flex items-center gap-2 text-amber-800 font-semibold text-sm mb-3">
                <HelpCircle className="w-4 h-4" />
                <span>Assumptions & Hypotheses (To Verify in Interview)</span>
              </div>
              <div className="space-y-3">
                {assumptions.length === 0 ? (
                  <p className="text-xs text-slate-500">No assumptions recorded yet.</p>
                ) : (
                  assumptions.map((asmp, idx) => (
                    <div key={idx} className="p-3 rounded-lg bg-amber-50/70 border border-amber-100 text-xs space-y-1">
                      <div className="font-medium text-slate-900">{asmp.assumption}</div>
                      <div className="text-slate-600">
                        <span className="font-semibold">Basis:</span> {asmp.basis}
                      </div>
                      <div className="text-amber-800">
                        <span className="font-semibold">Verify:</span> {asmp.needs_verification}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
