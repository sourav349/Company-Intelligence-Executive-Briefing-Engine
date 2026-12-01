import React, { useEffect, useState } from "react";
import { Check, Loader2, Plus, RefreshCw, ShieldAlert, Trash2, X } from "lucide-react";
import { api } from "../api/client";
import type { Company, CrawlSnapshot, Source } from "../types";

interface Props {
  company: Company | null;
}

export const SourceManagerView: React.FC<Props> = ({ company }) => {
  const [sources, setSources] = useState<Source[]>([]);
  const [snapshots, setSnapshots] = useState<CrawlSnapshot[]>([]);
  const [audits, setAudits] = useState<any[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [newName, setNewName] = useState("");
  const [newUrl, setNewUrl] = useState("");
  const [newCat, setNewCat] = useState<"customers" | "competitors" | "market">("market");
  const [newType, setNewType] = useState("rss");
  const [newReason, setNewReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  const load = async () => {
    if (!company) return;
    const [s, sn, au] = await Promise.all([
      api.listSources(company.id),
      api.listSnapshots(company.id),
      api.listAudits(company.id),
    ]);
    setSources(s);
    setSnapshots(sn);
    setAudits(au);
  };

  useEffect(() => {
    load();
  }, [company?.id]);

  if (!company) {
    return <div className="bg-white rounded-xl border border-slate-200 p-8 text-sm text-slate-500">Select or create a company first.</div>;
  }

  const handleAddSource = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    try {
      await api.addSource(company.id, {
        name: newName,
        url: newUrl,
        category: newCat,
        source_type: newType,
        reason_for_inclusion: newReason,
        approval_status: "approved",
      });
      setNewName("");
      setNewUrl("");
      setNewReason("");
      await load();
      setMsg("Source added and approved.");
    } catch (err: any) {
      setMsg(`Error: ${err.message}`);
    }
  };

  const handleApproval = async (sourceId: number, status: string) => {
    await api.updateSourceApproval(company.id, sourceId, status);
    await load();
  };

  const handleDelete = async (sourceId: number) => {
    await api.deleteSource(company.id, sourceId);
    await load();
  };

  const handleCrawlOne = async (sourceId: number) => {
    setBusy(true);
    try {
      const res = await api.monitorSources(company.id, sourceId);
      await load();
      setMsg(`Crawled source #${sourceId}: ${res.new_signals_created} new signals, ${res.duplicates_skipped} duplicates skipped.`);
    } finally {
      setBusy(false);
    }
  };

  const handleRunAudit = async () => {
    setBusy(true);
    setMsg("");
    try {
      await api.runMonthlyAuditNow(company.id);
      await load();
      setMsg("Monthly Signal Stack Health Audit completed.");
    } finally {
      setBusy(false);
    }
  };

  const shown = sources.filter((s) => (statusFilter === "all" ? true : s.approval_status === statusFilter));
  const discoveredCount = sources.filter((s) => s.approval_status === "discovered").length;

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-xl font-bold text-slate-900">Source Manager & Health Audit</h2>
            <p className="text-sm text-slate-600">
              Add/remove sources, approve discovered feeds ({discoveredCount} pending), inspect crawl history, and run health audits.
            </p>
          </div>
          <button
            onClick={handleRunAudit}
            disabled={busy}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium"
          >
            {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ShieldAlert className="w-3.5 h-3.5" />}
            <span>Run Monthly Source-Health Audit</span>
          </button>
        </div>

        <form onSubmit={handleAddSource} className="grid grid-cols-1 md:grid-cols-12 gap-3 bg-slate-50 p-4 rounded-lg border border-slate-200">
          <input
            placeholder="Source Name"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            required
            className="md:col-span-3 rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white"
          />
          <input
            placeholder="https://... (RSS, news, forum, or page)"
            value={newUrl}
            onChange={(e) => setNewUrl(e.target.value)}
            required
            className="md:col-span-4 rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white"
          />
          <select
            value={newCat}
            onChange={(e) => setNewCat(e.target.value as any)}
            className="md:col-span-2 rounded-lg border border-slate-300 px-2.5 py-2 text-xs bg-white"
          >
            <option value="customers">Customers</option>
            <option value="competitors">Competitors</option>
            <option value="market">Market</option>
          </select>
          <select
            value={newType}
            onChange={(e) => setNewType(e.target.value)}
            className="md:col-span-1 rounded-lg border border-slate-300 px-2 py-2 text-xs bg-white"
          >
            <option value="rss">RSS</option>
            <option value="webpage">Web</option>
            <option value="regulatory">Policy</option>
          </select>
          <button
            type="submit"
            className="md:col-span-2 inline-flex items-center justify-center gap-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium px-3 py-2"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add Source</span>
          </button>
          <input
            placeholder="Reason for inclusion (required: why monitor this source?)"
            value={newReason}
            onChange={(e) => setNewReason(e.target.value)}
            required
            className="md:col-span-12 rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white"
          />
        </form>

        {msg && <div className="mt-3 text-xs bg-indigo-50 text-indigo-800 border border-indigo-200 rounded-lg px-3 py-2">{msg}</div>}

        <div className="mt-5 flex items-center gap-2 flex-wrap">
          {["all", "approved", "discovered", "rejected"].map((st) => (
            <button
              key={st}
              onClick={() => setStatusFilter(st)}
              className={`px-3 py-1 rounded-full text-xs font-medium ${
                statusFilter === st ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              {st.toUpperCase()} ({st === "all" ? sources.length : sources.filter((s) => s.approval_status === st).length})
            </button>
          ))}
        </div>

        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2 pr-3">Source</th>
                <th className="py-2 pr-3">Category</th>
                <th className="py-2 pr-3">Approval</th>
                <th className="py-2 pr-3">Health / HTTP</th>
                <th className="py-2 pr-3">Robots</th>
                <th className="py-2 pr-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {shown.map((s) => (
                <tr key={s.id} className="hover:bg-slate-50">
                  <td className="py-2.5 pr-3 max-w-xs">
                    <div className="font-semibold text-slate-900 truncate">{s.name}</div>
                    <div className="text-[11px] text-slate-500 truncate">{s.url}</div>
                    {s.duplicate_of_id && <span className="text-[10px] text-amber-700">Duplicate of #{s.duplicate_of_id}</span>}
                  </td>
                  <td className="py-2.5 pr-3 uppercase font-medium text-slate-600">{s.category}</td>
                  <td className="py-2.5 pr-3">
                    <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 font-medium">{s.approval_status}</span>
                  </td>
                  <td className="py-2.5 pr-3">
                    <span
                      className={`px-2 py-0.5 rounded-full font-medium ${
                        s.health_status === "healthy"
                          ? "bg-emerald-100 text-emerald-800"
                          : s.health_status === "dead" || s.health_status === "robots_blocked"
                          ? "bg-rose-100 text-rose-800"
                          : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {s.health_status} {s.last_http_status ? `(${s.last_http_status})` : ""}
                    </span>
                  </td>
                  <td className="py-2.5 pr-3">{s.robots_allowed ? "Allowed" : "Blocked"}</td>
                  <td className="py-2.5 pr-3">
                    <div className="flex items-center gap-1.5">
                      {s.approval_status !== "approved" && (
                        <button
                          onClick={() => handleApproval(s.id, "approved")}
                          title="Approve"
                          className="p-1 rounded bg-emerald-100 text-emerald-800 hover:bg-emerald-200"
                        >
                          <Check className="w-3.5 h-3.5" />
                        </button>
                      )}
                      {s.approval_status === "discovered" && (
                        <button
                          onClick={() => handleApproval(s.id, "rejected")}
                          title="Reject"
                          className="p-1 rounded bg-amber-100 text-amber-800 hover:bg-amber-200"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      )}
                      {s.url.startsWith("http") && (
                        <button
                          onClick={() => handleCrawlOne(s.id)}
                          title="Crawl source now"
                          className="p-1 rounded bg-indigo-100 text-indigo-800 hover:bg-indigo-200"
                        >
                          <RefreshCw className="w-3.5 h-3.5" />
                        </button>
                      )}
                      <button
                        onClick={() => handleDelete(s.id)}
                        title="Delete"
                        className="p-1 rounded bg-rose-100 text-rose-800 hover:bg-rose-200"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {audits.length > 0 && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-3">
          <h3 className="text-base font-bold text-slate-900">Latest Monthly Source-Health Audit</h3>
          <pre className="whitespace-pre-wrap font-sans text-xs text-slate-700 bg-slate-50 p-4 rounded-lg border border-slate-200">
            {audits[0].summary_markdown}
          </pre>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <h3 className="text-base font-bold text-slate-900 mb-3">Historical Crawl Snapshots ({snapshots.length})</h3>
        <div className="space-y-2 max-h-80 overflow-y-auto text-xs">
          {snapshots.map((sn) => (
            <div key={sn.id} className="p-3 rounded-lg border border-slate-200 flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="font-semibold text-slate-800 truncate">{sn.raw_title || sn.url}</div>
                <div className="text-slate-500 truncate">
                  {sn.url} · Items: {sn.items_found} · New: {sn.new_items_count} · Dups skipped: {sn.duplicates_skipped}
                </div>
                {sn.error_message && <div className="text-rose-600">{sn.error_message}</div>}
              </div>
              <div className="text-right shrink-0 text-slate-500">
                <div className="font-mono">HTTP {sn.http_status ?? "ERR"}</div>
                <div>{new Date(sn.crawled_at).toLocaleString()}</div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
