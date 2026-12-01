export interface Company {
  id: number;
  name: string;
  website_url: string;
  domain: string;
  industry: string;
  summary: string;
  status: string;
  initial_research_json: {
    industry?: string;
    summary?: string;
    products_services?: string[];
    customer_segments?: string[];
    positioning?: string;
    value_proposition?: string;
    geography?: string;
    problem_space_keywords?: string[];
    verified_facts?: Array<{ fact: string; source_url: string; evidence_snippet: string }>;
    assumptions?: Array<{ assumption: string; basis: string; needs_verification: string }>;
    pages_crawled?: Array<{ url: string; http_status: number | null; title: string; ok: boolean; error?: string }>;
    generation_mode?: string;
  };
  profile_json: Record<string, any>;
  context_version: number;
  last_context_change_summary: string;
  created_at: string;
  updated_at: string;
}

export interface InterviewQuestion {
  id: number;
  company_id: number;
  question_number: number;
  dimension: string;
  question_text: string;
  rationale: string;
  answer_text: string;
  is_skipped: boolean;
  is_edited: boolean;
  follow_up_question: string;
  follow_up_answer: string;
  follow_up_skipped: boolean;
  asked_at?: string;
  answered_at?: string;
}

export interface Competitor {
  id: number;
  company_id: number;
  name: string;
  website_url: string;
  competitor_type: string;
  why_it_matters: string;
  monitoring_focus: string;
  status: string;
  discovered_from: string;
  created_at: string;
}

export interface Source {
  id: number;
  company_id: number;
  competitor_id: number | null;
  category: "customers" | "competitors" | "market" | "internal";
  name: string;
  url: string;
  canonical_url: string;
  source_type: string;
  reason_for_inclusion: string;
  specificity_score: number;
  recency_score: number;
  credibility_score: number;
  credibility_tier: string;
  approval_status: "approved" | "discovered" | "rejected" | "archived";
  health_status: "healthy" | "degraded" | "dead" | "robots_blocked" | "unchecked";
  robots_allowed: boolean;
  last_http_status: number | null;
  last_checked_at: string | null;
  last_changed_at: string | null;
  consecutive_failures: number;
  duplicate_of_id: number | null;
  relevance_status: string;
  created_at: string;
}

export interface CrawlSnapshot {
  id: number;
  source_id: number;
  url: string;
  http_status: number | null;
  raw_title: string;
  extracted_text_preview: string;
  items_found: number;
  new_items_count: number;
  duplicates_skipped: number;
  changed: boolean;
  error_message: string;
  crawled_at: string;
}

export interface IntelligenceSignal {
  id: number;
  company_id: number;
  source_id: number | null;
  competitor_id: number | null;
  category: "customers" | "competitors" | "market" | "internal";
  title: string;
  source_name: string;
  source_url: string;
  published_at: string;
  discovered_at: string;
  verified_event_summary: string;
  evidence_snippet: string;
  verification_status: "verified" | "partially_verified" | "unverified";
  verification_notes: string;
  strategic_interpretation: string;
  why_it_matters: string;
  affected_business_area: string;
  sentiment_or_type: "opportunity" | "threat" | "neutral";
  urgency: "critical" | "high" | "medium" | "low";
  recommended_action: string;
  relevance_score: number;
  business_impact_score: number;
  urgency_score: number;
  source_credibility_score: number;
  recency_score: number;
  novelty_score: number;
  importance_score: number;
  source_reliability: string;
  source_reliability_score: number;
  evidence_strength: string;
  evidence_strength_score: number;
  strategic_relevance: string;
  strategic_relevance_score: number;
  ranking_explanation: string;
  is_duplicate: boolean;
}

export interface BriefAction {
  id: number;
  brief_id: number;
  action_text: string;
  reason: string;
  suggested_owner: string;
  priority: string;
  status: "pending" | "in_progress" | "done";
  updated_at: string;
}

export interface MondayBrief {
  id: number;
  company_id: number;
  title: string;
  period_start: string;
  period_end: string;
  generated_at: string;
  trigger_type: string;
  generation_mode: string;
  delivery_status: string;
  report_json: Record<string, any>;
  markdown_content: string;
  email_html_content: string;
  signal_count_used: number;
  actions: BriefAction[];
}

export type NavTab =
  | "setup"
  | "profile"
  | "interview"
  | "signal-stack"
  | "source-manager"
  | "feed"
  | "brief"
  | "settings";
