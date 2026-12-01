import React, { useEffect, useState } from "react";
import { CheckCircle2, Cpu, Play, Save, ShieldAlert, XCircle } from "lucide-react";
import { api } from "../api/client";
import type { Company } from "../types";

interface Props {
  company: Company | null;
  onSettingsChanged: () => void;
}

export const SettingsView: React.FC<Props> = ({ company, onSettingsChanged }) => {
  const [settingsData, setSettingsData] = useState<any>(null);
  const [jobRuns, setJobRuns] = useState<any[]>([]);
  const [briefDay, setBriefDay] = useState("mon");
  const [briefTime, setBriefTime] = useState("07:00");
  const [timezone, setTimezone] = useState("UTC");
  const [monHours, setMonHours] = useState(24);
  const [refreshHours, setRefreshHours] = useState(168);
  const [auditDay, setAuditDay] = useState(1);

  const [llmProvider, setLlmProvider] = useState("auto");
  const [geminiKey, setGeminiKey] = useState("");
  const [groqKey, setGroqKey] = useState("");
  const [openrouterKey, setOpenrouterKey] = useState("");
  const [ollamaUrl, setOllamaUrl] = useState("http://localhost:11434");
  const [ollamaModel, setOllamaModel] = useState("llama3.1:8b");

  const [testResult, setTestResult] = useState<any>(null);
  const [msg, setMsg] = useState("");
  const [runningJob, setRunningJob] = useState(false);

  const load = async () => {
    const [s, runs] = await Promise.all([api.getSettings(), api.listJobRuns(company?.id)]);
    setSettingsData(s);
    setJobRuns(runs);
    const sch = s.scheduler || {};
    setBriefDay(sch.briefing_day || "mon");
    setBriefTime(sch.briefing_time || "07:00");
    setTimezone(sch.timezone || "UTC");
    setMonHours(sch.monitoring_frequency_hours || 24);
    setRefreshHours(sch.source_refresh_frequency_hours || 168);
    setAuditDay(sch.monthly_audit_day || 1);
    setLlmProvider(s.llm?.configured_preference || "auto");
    if (s.llm?.providers_configured?.ollama_url) {
      setOllamaUrl(s.llm.providers_configured.ollama_url);
    }
  };

  useEffect(() => {
    load();
  }, [company?.id]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    const payload: Record<string, any> = {
      briefing_day: briefDay,
      briefing_time: briefTime,
      timezone,
      monitoring_frequency_hours: Number(monHours),
      source_refresh_frequency_hours: Number(refreshHours),
      monthly_audit_day: Number(auditDay),
      llm_provider: llmProvider,
      ollama_base_url: ollamaUrl,
      ollama_model: ollamaModel,
    };
    if (geminiKey.trim()) payload.gemini_api_key = geminiKey.trim();
    if (groqKey.trim()) payload.groq_api_key = groqKey.trim();
    if (openrouterKey.trim()) payload.openrouter_api_key = openrouterKey.trim();

    await api.updateSettings(payload);
    await load();
    onSettingsChanged();
    setMsg("Settings saved and APScheduler jobs updated.");
  };

  const handleTestLlm = async () => {
    setTestResult(null);
    const res = await api.testLlm(llmProvider);
    setTestResult(res);
  };

  const handleTriggerWeekly = async () => {
    setRunningJob(true);
    setMsg("");
    try {
      const res = await api.runWeeklyJobNow(company?.id);
      await load();
      setMsg(`Weekly Intelligence Brief job completed (Brief IDs: ${res.brief_ids.join(", ") || "none"}).`);
    } finally {
      setRunningJob(false);
    }
  };

  const handleTriggerAudit = async () => {
    setRunningJob(true);
    setMsg("");
    try {
      const res = await api.runMonthlyAuditNow(company?.id);
      await load();
      setMsg(`Monthly Signal Stack Audit completed (Audit IDs: ${res.audit_ids.join(", ") || "none"}).`);
    } finally {
      setRunningJob(false);
    }
  };

  return (
    <div className="space-y-6">
      <form onSubmit={handleSave} className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-6">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Settings, Free AI Providers & Automation</h2>
          <p className="text-sm text-slate-600">
            Configure free-tier AI providers (Gemini, Groq, OpenRouter, or local Ollama) and automated Weekly Brief & Monthly Audit schedules.
          </p>
        </div>

        {/* AI Provider Config */}
        <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Cpu className="w-4 h-4 text-indigo-600" />
              <span>Free-Tier / Open-Source LLM Configuration</span>
            </h3>
            <button
              type="button"
              onClick={handleTestLlm}
              className="px-3 py-1.5 rounded-lg border border-indigo-300 bg-white text-xs font-medium text-indigo-700 hover:bg-indigo-50"
            >
              Test Active AI Connection
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Provider Priority</label>
              <select value={llmProvider} onChange={(e) => setLlmProvider(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 bg-white">
                <option value="auto">Auto (Gemini → Groq → OpenRouter → Ollama → NLP Fallback)</option>
                <option value="gemini">Google Gemini (Free Tier)</option>
                <option value="groq">Groq (Free Tier)</option>
                <option value="openrouter">OpenRouter (:free models)</option>
                <option value="ollama">Local Ollama (100% Free Local)</option>
                <option value="fallback">Deterministic NLP Only (Zero API)</option>
              </select>
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Google Gemini API Key (Free Tier)</label>
              <input
                type="password"
                placeholder={settingsData?.llm?.providers_configured?.gemini ? "Configured (leave blank to keep)" : "AIza..."}
                value={geminiKey}
                onChange={(e) => setGeminiKey(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 bg-white"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Groq API Key (Free Tier)</label>
              <input
                type="password"
                placeholder={settingsData?.llm?.providers_configured?.groq ? "Configured (leave blank to keep)" : "gsk_..."}
                value={groqKey}
                onChange={(e) => setGroqKey(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 bg-white"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">OpenRouter API Key (:free)</label>
              <input
                type="password"
                placeholder={settingsData?.llm?.providers_configured?.openrouter ? "Configured (leave blank to keep)" : "sk-or-..."}
                value={openrouterKey}
                onChange={(e) => setOpenrouterKey(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 bg-white"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Local Ollama URL</label>
              <input value={ollamaUrl} onChange={(e) => setOllamaUrl(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 bg-white" />
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Ollama Model</label>
              <input value={ollamaModel} onChange={(e) => setOllamaModel(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 bg-white" />
            </div>
          </div>

          {testResult && (
            <div className={`text-xs rounded-lg p-3 border flex items-center gap-2 ${testResult.ok ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-amber-50 border-amber-200 text-amber-800"}`}>
              {testResult.ok ? <CheckCircle2 className="w-4 h-4" /> : <XCircle className="w-4 h-4" />}
              <span><strong>{testResult.provider}:</strong> {testResult.message}</span>
            </div>
          )}
        </div>

        {/* Schedule Settings */}
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4 text-xs">
          <div>
            <label className="block font-semibold text-slate-600 mb-1">Weekly Briefing Day</label>
            <select value={briefDay} onChange={(e) => setBriefDay(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2">
              <option value="mon">Monday</option>
              <option value="tue">Tuesday</option>
              <option value="wed">Wednesday</option>
              <option value="thu">Thursday</option>
              <option value="fri">Friday</option>
              <option value="sat">Saturday</option>
              <option value="sun">Sunday</option>
            </select>
          </div>
          <div>
            <label className="block font-semibold text-slate-600 mb-1">Briefing Time (24h)</label>
            <input type="time" value={briefTime} onChange={(e) => setBriefTime(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2" />
          </div>
          <div>
            <label className="block font-semibold text-slate-600 mb-1">Time Zone</label>
            <input value={timezone} onChange={(e) => setTimezone(e.target.value)} placeholder="UTC or Asia/Kolkata" className="w-full rounded-lg border border-slate-300 px-3 py-2" />
          </div>
          <div>
            <label className="block font-semibold text-slate-600 mb-1">Monitoring Frequency (hours)</label>
            <input type="number" min={1} max={168} value={monHours} onChange={(e) => setMonHours(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-3 py-2" />
          </div>
          <div>
            <label className="block font-semibold text-slate-600 mb-1">Source Refresh Frequency (hours)</label>
            <input type="number" min={24} max={720} value={refreshHours} onChange={(e) => setRefreshHours(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-3 py-2" />
          </div>
          <div>
            <label className="block font-semibold text-slate-600 mb-1">Monthly Audit Day (1–28)</label>
            <input type="number" min={1} max={28} value={auditDay} onChange={(e) => setAuditDay(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-3 py-2" />
          </div>
        </div>

        <div className="flex items-center justify-between flex-wrap gap-3">
          <button
            type="submit"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium"
          >
            <Save className="w-4 h-4" />
            <span>Save Settings & Sync Scheduler</span>
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={runningJob}
              onClick={handleTriggerWeekly}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium"
            >
              <Play className="w-3.5 h-3.5" />
              <span>Run Weekly Brief Job Now</span>
            </button>
            <button
              type="button"
              disabled={runningJob}
              onClick={handleTriggerAudit}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium"
            >
              <ShieldAlert className="w-3.5 h-3.5" />
              <span>Run Monthly Audit Now</span>
            </button>
          </div>
        </div>

        {msg && <div className="text-xs bg-indigo-50 text-indigo-800 border border-indigo-200 rounded-lg px-3 py-2">{msg}</div>}
      </form>

      {/* Active APScheduler Jobs */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-3">
        <h3 className="text-base font-bold text-slate-900">
          Scheduled Jobs ({settingsData?.scheduler_runtime?.running ? "Scheduler Running" : "Stopped"})
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          {(settingsData?.scheduler_runtime?.jobs || []).map((job: any) => (
            <div key={job.id} className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
              <div className="font-bold text-slate-900">{job.id}</div>
              <div className="text-slate-600 font-mono text-[11px]">{job.trigger}</div>
              <div className="text-indigo-700">Next run: {job.next_run_time ? new Date(job.next_run_time).toLocaleString() : "N/A"}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Job Execution & Failure Logs */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-3">
        <h3 className="text-base font-bold text-slate-900">Automated Run & Failure Logs</h3>
        {jobRuns.length === 0 ? (
          <p className="text-xs text-slate-500">No scheduled or manual job runs recorded yet.</p>
        ) : (
          <div className="space-y-2 text-xs">
            {jobRuns.map((run) => (
              <div key={run.id} className="p-3 rounded-lg border border-slate-200 flex items-center justify-between gap-3">
                <div>
                  <div className="font-semibold text-slate-900">
                    {run.job_type} (Company #{run.company_id ?? "All"})
                  </div>
                  <div className="text-slate-600">{run.summary || run.error_message}</div>
                </div>
                <div className="text-right shrink-0">
                  <span
                    className={`px-2 py-0.5 rounded-full font-bold ${
                      run.status === "success"
                        ? "bg-emerald-100 text-emerald-800"
                        : run.status === "failed"
                        ? "bg-rose-100 text-rose-800"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {run.status}
                  </span>
                  <div className="text-[11px] text-slate-500 mt-1">{new Date(run.started_at).toLocaleString()}</div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
