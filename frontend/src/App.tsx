import React, { useEffect, useState } from "react";
import { api } from "./api/client";
import { CompanySetupView } from "./components/CompanySetupView";
import { IntelligenceFeedView } from "./components/IntelligenceFeedView";
import { InterviewView } from "./components/InterviewView";
import { MondayBriefView } from "./components/MondayBriefView";
import { ProfileView } from "./components/ProfileView";
import { SettingsView } from "./components/SettingsView";
import { Sidebar } from "./components/Sidebar";
import { SignalStackView } from "./components/SignalStackView";
import { SourceManagerView } from "./components/SourceManagerView";
import type { Company, NavTab } from "./types";

export default function App() {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [activeCompanyId, setActiveCompanyId] = useState<number | null>(null);
  const [activeTab, setActiveTab] = useState<NavTab>("setup");
  const [llmLabel, setLlmLabel] = useState("loading...");

  const refreshCompanies = async (preferId?: number) => {
    const list = await api.listCompanies();
    setCompanies(list);
    if (preferId) {
      setActiveCompanyId(preferId);
    } else if (list.length > 0 && (!activeCompanyId || !list.some((c) => c.id === activeCompanyId))) {
      setActiveCompanyId(list[0].id);
    } else if (list.length === 0) {
      setActiveCompanyId(null);
    }
  };

  const refreshLlmLabel = async () => {
    try {
      const s = await api.getSettings();
      setLlmLabel(s?.llm?.resolved_primary || "deterministic_fallback");
    } catch {
      setLlmLabel("offline");
    }
  };

  useEffect(() => {
    refreshCompanies();
    refreshLlmLabel();
  }, []);

  const activeCompany = companies.find((c) => c.id === activeCompanyId) || null;

  const handleCompanyCreated = (c: Company) => {
    setCompanies((prev) => [c, ...prev]);
    setActiveCompanyId(c.id);
  };

  const handleCompanyUpdated = (c: Company) => {
    setCompanies((prev) => prev.map((row) => (row.id === c.id ? c : row)));
  };

  const handleDeleteCompany = async (id: number) => {
    await api.deleteCompany(id);
    await refreshCompanies();
  };

  return (
    <div className="min-h-screen flex bg-slate-50">
      <Sidebar
        companies={companies}
        activeCompany={activeCompany}
        onSelectCompany={(id) => setActiveCompanyId(id)}
        onDeleteCompany={handleDeleteCompany}
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        llmLabel={llmLabel}
      />

      <main className="flex-1 p-6 lg:p-8 max-w-6xl mx-auto w-full">
        {activeTab === "setup" && (
          <CompanySetupView
            activeCompany={activeCompany}
            onCompanyCreated={handleCompanyCreated}
            onCompanyUpdated={handleCompanyUpdated}
            onNavigate={setActiveTab}
          />
        )}
        {activeTab === "profile" && (
          <ProfileView company={activeCompany} onCompanyUpdated={handleCompanyUpdated} />
        )}
        {activeTab === "interview" && (
          <InterviewView
            company={activeCompany}
            onCompanyRefresh={() => refreshCompanies(activeCompany?.id)}
            onNavigate={setActiveTab}
          />
        )}
        {activeTab === "signal-stack" && (
          <SignalStackView company={activeCompany} onNavigate={setActiveTab} />
        )}
        {activeTab === "source-manager" && <SourceManagerView company={activeCompany} />}
        {activeTab === "feed" && <IntelligenceFeedView company={activeCompany} />}
        {activeTab === "brief" && <MondayBriefView company={activeCompany} />}
        {activeTab === "settings" && (
          <SettingsView company={activeCompany} onSettingsChanged={refreshLlmLabel} />
        )}
      </main>
    </div>
  );
}
