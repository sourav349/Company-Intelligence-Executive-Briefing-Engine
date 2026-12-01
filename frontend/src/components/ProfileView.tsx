import React, { useEffect, useState } from "react";
import { RefreshCw, Save } from "lucide-react";
import { api } from "../api/client";
import type { Company } from "../types";

interface Props {
  company: Company | null;
  onCompanyUpdated: (c: Company) => void;
}

export const ProfileView: React.FC<Props> = ({ company, onCompanyUpdated }) => {
  const [industry, setIndustry] = useState("");
  const [summary, setSummary] = useState("");
  const [prioritiesText, setPrioritiesText] = useState("");
  const [segmentsText, setSegmentsText] = useState("");
  const [keywordsText, setKeywordsText] = useState("");
  const [changeNote, setChangeNote] = useState("Updated strategic priorities & business context");
  const [saving, setSaving] = useState(false);
  const [reassessments, setReassessments] = useState<any[]>([]);
  const [feedback, setFeedback] = useState("");

  useEffect(() => {
    if (!company) return;
    const p = company.profile_json || {};
    setIndustry(company.industry || "");
    setSummary(company.summary || "");
    setPrioritiesText((p.growth_priorities || []).join("\n"));
    setSegmentsText((p.highest_value_segments || []).join("\n"));
    setKeywordsText((p.priority_keywords || []).join(", "));
    api.listReassessments(company.id).then(setReassessments).catch(() => {});
  }, [company]);

  if (!company) {
    return <div className="bg-white rounded-xl border border-slate-200 p-8 text-sm text-slate-500">Select or create a company first.</div>;
  }

  const handleSaveAndReassess = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFeedback("");
    try {
      const res = await api.updateProfile(company.id, {
        industry,
        summary,
        change_note: changeNote,
        auto_reassess: true,
        profile_json: {
          growth_priorities: prioritiesText.split("\n").map((s) => s.trim()).filter(Boolean),
          highest_value_segments: segmentsText.split("\n").map((s) => s.trim()).filter(Boolean),
          priority_keywords: keywordsText.split(",").map((s) => s.trim()).filter(Boolean),
        },
      });
      onCompanyUpdated(res.company);
      const list = await api.listReassessments(company.id);
      setReassessments(list);
      setFeedback("Profile updated and Signal Stack automatically reassessed for context changes!");
    } catch (err: any) {
      setFeedback(`Error: ${err.message}`);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex items-center justify-between flex-wrap gap-2 pb-4 border-b border-slate-100">
          <div>
            <h2 className="text-xl font-bold text-slate-900">Company Intelligence Profile (v{company.context_version})</h2>
            <p className="text-sm text-slate-600 mt-0.5">
              Edit business context, growth priorities, or target segments anytime. Saving triggers automatic Signal Stack
              reassessment to retire stale sources and recommend newly relevant ones.
            </p>
          </div>
        </div>

        <form onSubmit={handleSaveAndReassess} className="mt-5 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Industry</label>
              <input
                value={industry}
                onChange={(e) => setIndustry(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Context Change Reason</label>
              <input
                value={changeNote}
                onChange={(e) => setChangeNote(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Executive Summary</label>
            <textarea
              rows={3}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                6–12 Month Growth Priorities (one per line)
              </label>
              <textarea
                rows={4}
                value={prioritiesText}
                onChange={(e) => setPrioritiesText(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                Highest-Value Customer Segments (one per line)
              </label>
              <textarea
                rows={4}
                value={segmentsText}
                onChange={(e) => setSegmentsText(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Priority Monitoring Keywords (comma-separated)</label>
            <input
              value={keywordsText}
              onChange={(e) => setKeywordsText(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="flex items-center justify-between pt-2">
            <span className="text-xs text-slate-500">
              Interview completion: {company.profile_json?.interview_completion || "0/10"}
            </span>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium"
            >
              {saving ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
              <span>Save Profile & Reassess Signal Stack</span>
            </button>
          </div>

          {feedback && (
            <div className="text-xs bg-indigo-50 text-indigo-800 border border-indigo-200 rounded-lg px-3 py-2">
              {feedback}
            </div>
          )}
        </form>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <h3 className="text-base font-bold text-slate-900 mb-3">Context-Change Reassessment Log</h3>
        {reassessments.length === 0 ? (
          <p className="text-xs text-slate-500">No context changes recorded yet. Updating the profile or editing interview answers logs a reassessment diff here.</p>
        ) : (
          <div className="space-y-4">
            {reassessments.map((r) => (
              <div key={r.id} className="rounded-lg border border-slate-200 p-4 bg-slate-50 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900">{r.triggered_by}</span>
                  <span className="text-slate-500">{new Date(r.created_at).toLocaleString()}</span>
                </div>
                <pre className="whitespace-pre-wrap font-sans text-slate-700">{r.explanation_markdown}</pre>
                {r.deprecated_sources?.length > 0 && (
                  <div>
                    <span className="font-semibold text-amber-800">Flagged as declining/stale:</span>{" "}
                    {r.deprecated_sources.map((s: any) => s.name).join(", ")}
                  </div>
                )}
                {r.new_recommendations?.length > 0 && (
                  <div>
                    <span className="font-semibold text-emerald-800">New recommended sources:</span>{" "}
                    {r.new_recommendations.map((s: any) => s.name).join(", ")}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
