import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, ExternalLink, Filter, TrendingUp } from "lucide-react";
import { api } from "../api/client";
import type { Company, Competitor, IntelligenceSignal } from "../types";

interface Props {
  company: Company | null;
}

export const IntelligenceFeedView: React.FC<Props> = ({ company }) => {
  const [signals, setSignals] = useState<IntelligenceSignal[]>([]);
  const [competitors, setCompetitors] = useState<Competitor[]>([]);
  const [category, setCategory] = useState("");
  const [competitorId, setCompetitorId] = useState("");
  const [sentimentType, setSentimentType] = useState("");
  const [verStatus, setVerStatus] = useState("");
  const [minRel, setMinRel] = useState("0");
  const [sortBy, setSortBy] = useState<"importance" | "recent">("importance");

  useEffect(() => {
    if (!company) return;
    api.listCompetitors(company.id).then(setCompetitors).catch(() => {});
  }, [company?.id]);

  useEffect(() => {
    if (!company) return;
    const params: Record<string, string> = { sort_by: sortBy };
    if (category) params.category = category;
    if (competitorId) params.competitor_id = competitorId;
    if (sentimentType) params.sentiment_or_type = sentimentType;
    if (verStatus) params.verification_status = verStatus;
    if (Number(minRel) > 0) params.min_relevance = minRel;
    api.listSignals(company.id, params).then(setSignals).catch(() => {});
  }, [company?.id, category, competitorId, sentimentType, verStatus, minRel, sortBy]);

  if (!company) {
    return <div className="bg-white rounded-xl border border-slate-200 p-8 text-sm text-slate-500">Select or create a company first.</div>;
  }

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div>
            <h2 className="text-xl font-bold text-slate-900">Intelligence Feed ({signals.length} Signals)</h2>
            <p className="text-sm text-slate-600">
              Ranked by 6 weighted factors with explicit separation between verified evidence and strategic interpretation.
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <Filter className="w-4 h-4 text-slate-500" />
            <select value={sortBy} onChange={(e) => setSortBy(e.target.value as any)} className="rounded-lg border border-slate-300 px-2.5 py-1.5">
              <option value="importance">Sort: Importance Rank</option>
              <option value="recent">Sort: Most Recent</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-5 gap-2.5 text-xs">
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="rounded-lg border border-slate-300 px-2.5 py-2">
            <option value="">All Categories</option>
            <option value="customers">Customers</option>
            <option value="competitors">Competitors</option>
            <option value="market">Market</option>
            <option value="internal">Internal</option>
          </select>
          <select value={competitorId} onChange={(e) => setCompetitorId(e.target.value)} className="rounded-lg border border-slate-300 px-2.5 py-2">
            <option value="">All Competitors</option>
            {competitors.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
          <select value={sentimentType} onChange={(e) => setSentimentType(e.target.value)} className="rounded-lg border border-slate-300 px-2.5 py-2">
            <option value="">All Impact Types</option>
            <option value="opportunity">Opportunity</option>
            <option value="threat">Threat</option>
            <option value="neutral">Neutral</option>
          </select>
          <select value={verStatus} onChange={(e) => setVerStatus(e.target.value)} className="rounded-lg border border-slate-300 px-2.5 py-2">
            <option value="">All Verification</option>
            <option value="verified">Verified</option>
            <option value="partially_verified">Partially Verified</option>
            <option value="unverified">Unverified</option>
          </select>
          <select value={minRel} onChange={(e) => setMinRel(e.target.value)} className="rounded-lg border border-slate-300 px-2.5 py-2">
            <option value="0">Relevance: Any</option>
            <option value="60">Relevance &ge; 60</option>
            <option value="75">Relevance &ge; 75</option>
            <option value="85">Relevance &ge; 85</option>
          </select>
        </div>
      </div>

      {signals.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-sm text-slate-500">
          No intelligence signals collected yet. Go to Signal Stack and click "Crawl & Extract Signals".
        </div>
      ) : (
        <div className="space-y-4">
          {signals.map((sig) => (
            <article key={sig.id} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
              <div className="flex items-start justify-between gap-3 flex-wrap">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap text-[11px]">
                    <span className="uppercase font-bold px-2 py-0.5 rounded bg-slate-900 text-white">{sig.category}</span>
                    <span
                      className={`uppercase font-bold px-2 py-0.5 rounded ${
                        sig.sentiment_or_type === "threat"
                          ? "bg-rose-100 text-rose-800"
                          : sig.sentiment_or_type === "opportunity"
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {sig.sentiment_or_type}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-900 font-semibold">
                      Urgency: {sig.urgency}
                    </span>
                    <span className="text-slate-500">
                      {sig.source_name} · Published: {sig.published_at || "N/A"}
                    </span>
                  </div>
                  <h3 className="text-base font-bold text-slate-900">{sig.title}</h3>
                </div>

                <div className="text-right shrink-0 bg-indigo-50 border border-indigo-200 rounded-lg px-3 py-1.5">
                  <div className="text-[10px] font-semibold uppercase text-indigo-700">Importance Rank</div>
                  <div className="text-lg font-extrabold text-indigo-900">{sig.importance_score}</div>
                </div>
              </div>

              {/* Separate Verified Fact vs Strategic Interpretation */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-3 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-emerald-900 inline-flex items-center gap-1">
                      <CheckCircle2 className="w-3.5 h-3.5" /> Verified Development & Evidence
                    </span>
                    <span className="px-1.5 py-0.5 rounded bg-white border border-emerald-200 text-[10px] font-semibold text-emerald-800">
                      {sig.verification_status}
                    </span>
                  </div>
                  <p className="text-slate-800">{sig.verified_event_summary}</p>
                  <blockquote className="italic text-slate-600 border-l-2 border-emerald-300 pl-2">
                    "{sig.evidence_snippet}"
                  </blockquote>
                  {sig.source_url.startsWith("http") ? (
                    <a href={sig.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-indigo-600 hover:underline break-all">
                      <span>Direct Source Link</span>
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  ) : (
                    <span className="font-mono text-slate-500">{sig.source_url}</span>
                  )}
                </div>

                <div className="rounded-lg border border-indigo-200 bg-indigo-50/40 p-3 space-y-1.5">
                  <div className="font-bold text-indigo-900 inline-flex items-center gap-1">
                    <TrendingUp className="w-3.5 h-3.5" /> Strategic Interpretation ({sig.affected_business_area})
                  </div>
                  <p className="text-slate-800">{sig.strategic_interpretation}</p>
                  <p className="text-slate-700">
                    <span className="font-semibold">Why it matters:</span> {sig.why_it_matters}
                  </p>
                  <p className="text-indigo-900">
                    <span className="font-semibold">Recommended action:</span> {sig.recommended_action}
                  </p>
                </div>
              </div>

              {/* Separate Measures: Reliability vs Evidence Strength vs Strategic Relevance */}
              <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3 text-[11px]">
                <div className="flex flex-wrap items-center gap-4">
                  <span>
                    Source Reliability: <strong className="uppercase text-slate-900">{sig.source_reliability}</strong> ({sig.source_reliability_score})
                  </span>
                  <span>
                    Evidence Strength: <strong className="uppercase text-slate-900">{sig.evidence_strength}</strong> ({sig.evidence_strength_score})
                  </span>
                  <span>
                    Strategic Relevance: <strong className="uppercase text-slate-900">{sig.strategic_relevance}</strong> ({sig.strategic_relevance_score})
                  </span>
                </div>
                <div className="text-slate-500 flex items-center gap-1">
                  <AlertTriangle className="w-3 h-3 text-slate-400" />
                  <span>{sig.ranking_explanation}</span>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
};
