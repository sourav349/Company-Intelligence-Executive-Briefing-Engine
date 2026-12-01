import React from "react";
import {
  Activity,
  Building2,
  Compass,
  Database,
  FileText,
  Layers,
  MessageSquare,
  Settings,
  Trash2,
} from "lucide-react";
import type { Company, NavTab } from "../types";

interface Props {
  companies: Company[];
  activeCompany: Company | null;
  onSelectCompany: (id: number) => void;
  onDeleteCompany: (id: number) => void;
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  llmLabel: string;
}

const NAV_ITEMS: Array<{ id: NavTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: "setup", label: "Company Setup", icon: Compass },
  { id: "profile", label: "Intelligence Profile", icon: Building2 },
  { id: "interview", label: "AI Interview (10Q)", icon: MessageSquare },
  { id: "signal-stack", label: "Signal Stack", icon: Layers },
  { id: "source-manager", label: "Source Manager", icon: Database },
  { id: "feed", label: "Intelligence Feed", icon: Activity },
  { id: "brief", label: "Monday Brief", icon: FileText },
  { id: "settings", label: "Settings & Jobs", icon: Settings },
];

export const Sidebar: React.FC<Props> = ({
  companies,
  activeCompany,
  onSelectCompany,
  onDeleteCompany,
  activeTab,
  onSelectTab,
  llmLabel,
}) => {
  return (
    <aside className="w-72 shrink-0 bg-slate-950 text-slate-100 flex flex-col border-r border-slate-800 min-h-screen">
      <div className="p-5 border-b border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-lg bg-indigo-600 flex items-center justify-center font-bold text-white shadow-sm">
            S
          </div>
          <div>
            <h1 className="text-base font-semibold tracking-tight text-white">Signal Stack</h1>
            <p className="text-xs text-slate-400">Company Intelligence Engine</p>
          </div>
        </div>
      </div>

      <div className="p-4 border-b border-slate-800">
        <div className="flex items-center justify-between mb-1.5">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Active Company
          </span>
          <button
            onClick={() => onSelectTab("setup")}
            className="text-xs text-indigo-400 hover:text-indigo-300 font-medium"
          >
            + New
          </button>
        </div>
        {companies.length === 0 ? (
          <div className="text-xs text-slate-400 bg-slate-900 rounded-md p-2.5 border border-slate-800">
            No companies configured yet.
          </div>
        ) : (
          <div className="flex items-center gap-1.5">
            <select
              value={activeCompany?.id ?? ""}
              onChange={(e) => onSelectCompany(Number(e.target.value))}
              className="w-full bg-slate-900 border border-slate-700 rounded-md px-2.5 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              {companies.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.status})
                </option>
              ))}
            </select>
            {activeCompany && (
              <button
                title="Delete selected company"
                onClick={() => onDeleteCompany(activeCompany.id)}
                className="p-2 rounded-md bg-slate-900 border border-slate-700 text-slate-400 hover:text-rose-400 hover:border-rose-700"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            )}
          </div>
        )}
        {activeCompany && (
          <div className="mt-2 text-xs text-slate-400 truncate">
            {activeCompany.domain} · {activeCompany.industry || "Research pending"}
          </div>
        )}
      </div>

      <nav className="flex-1 p-3 space-y-1">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onSelectTab(item.id)}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                active
                  ? "bg-indigo-600 text-white shadow-sm"
                  : "text-slate-300 hover:bg-slate-900 hover:text-white"
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="p-4 border-t border-slate-800 text-xs text-slate-400 space-y-1">
        <div className="flex items-center justify-between">
          <span>AI Engine</span>
          <span className="text-emerald-400 font-mono truncate max-w-[140px]" title={llmLabel}>
            {llmLabel}
          </span>
        </div>
        <div className="text-[11px] text-slate-500">100% Free-Tier / Open-Source Stack</div>
      </div>
    </aside>
  );
};
