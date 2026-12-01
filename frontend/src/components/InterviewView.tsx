import React, { useEffect, useState } from "react";
import { ArrowRight, CheckCircle, Edit3, Loader2, SkipForward, Sparkles } from "lucide-react";
import { api } from "../api/client";
import type { Company, InterviewQuestion, NavTab } from "../types";

interface Props {
  company: Company | null;
  onCompanyRefresh: () => void;
  onNavigate: (tab: NavTab) => void;
}

export const InterviewView: React.FC<Props> = ({ company, onCompanyRefresh, onNavigate }) => {
  const [questions, setQuestions] = useState<InterviewQuestion[]>([]);
  const [loading, setLoading] = useState(false);
  const [answerText, setAnswerText] = useState("");
  const [followupText, setFollowupText] = useState("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState("");
  const [buildingStack, setBuildingStack] = useState(false);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    if (!company) return;
    setLoading(true);
    api.startInterview(company.id)
      .then((qs) => setQuestions(qs))
      .catch((e) => setMsg(e.message))
      .finally(() => setLoading(false));
  }, [company?.id]);

  if (!company) {
    return <div className="bg-white rounded-xl border border-slate-200 p-8 text-sm text-slate-500">Select or create a company first.</div>;
  }

  // Find the active single question (one at a time!):
  // 1) A question that has a follow_up_question not yet answered or skipped
  // 2) Otherwise the first question not yet answered and not skipped
  const pendingFollowupQ = questions.find(
    (q) => q.follow_up_question && !q.follow_up_answer && !q.follow_up_skipped
  );
  const nextCoreQ = questions.find((q) => !q.answer_text && !q.is_skipped);
  const currentQ = pendingFollowupQ || nextCoreQ || null;

  const answeredCount = questions.filter((q) => q.answer_text || q.is_skipped).length;

  const handleSubmitAnswer = async (skip: boolean) => {
    if (!nextCoreQ) return;
    setLoading(true);
    setMsg("");
    try {
      const res = await api.answerQuestion(company.id, nextCoreQ.id, {
        answer_text: skip ? "" : answerText,
        is_skipped: skip,
        generate_followup: !skip,
      });
      setQuestions((prev) => prev.map((q) => (q.id === res.question.id ? res.question : q)));
      setAnswerText("");
      onCompanyRefresh();
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmitFollowup = async (skip: boolean) => {
    if (!pendingFollowupQ) return;
    setLoading(true);
    try {
      const res = await api.answerFollowup(company.id, pendingFollowupQ.id, {
        follow_up_answer: skip ? "" : followupText,
        follow_up_skipped: skip,
      });
      setQuestions((prev) => prev.map((q) => (q.id === res.question.id ? res.question : q)));
      setFollowupText("");
      onCompanyRefresh();
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleSaveEdit = async (q: InterviewQuestion) => {
    setLoading(true);
    try {
      const res = await api.editQuestion(company.id, q.id, {
        answer_text: editDraft,
        is_skipped: false,
        auto_reassess: true,
      });
      setQuestions((prev) => prev.map((row) => (row.id === res.question.id ? res.question : row)));
      setEditingId(null);
      onCompanyRefresh();
      setMsg(`Updated Q${q.question_number} and reassessed Signal Stack.`);
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleBuildSignalStack = async () => {
    setBuildingStack(true);
    setMsg("");
    try {
      await api.buildSignalStack(company.id);
      onCompanyRefresh();
      onNavigate("signal-stack");
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setBuildingStack(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex items-center justify-between flex-wrap gap-3">
          <div>
            <h2 className="text-xl font-bold text-slate-900">Adaptive 10-Question Founder Interview</h2>
            <p className="text-sm text-slate-600 mt-0.5">
              Tailored specifically to <span className="font-semibold">{company.name}</span> from initial research.
              Asks one question at a time, adapts with follow-ups, and lets you skip confidential topics or edit later.
            </p>
          </div>
          <div className="text-right">
            <div className="text-sm font-bold text-indigo-700">{answeredCount} / {questions.length || 10} Completed</div>
            <div className="w-40 h-2 bg-slate-100 rounded-full overflow-hidden mt-1">
              <div
                className="h-full bg-indigo-600 transition-all"
                style={{ width: `${questions.length ? (answeredCount / questions.length) * 100 : 0}%` }}
              />
            </div>
          </div>
        </div>

        {msg && (
          <div className="mt-3 text-xs bg-indigo-50 text-indigo-800 border border-indigo-200 rounded-lg px-3 py-2">
            {msg}
          </div>
        )}

        {loading && questions.length === 0 ? (
          <div className="py-12 flex items-center justify-center gap-2 text-sm text-slate-500">
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>Generating tailored 10-question interview from {company.name}'s research...</span>
          </div>
        ) : currentQ ? (
          <div className="mt-6 rounded-xl border border-indigo-200 bg-indigo-50/40 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-indigo-700">
                Question {currentQ.question_number} of {questions.length} · {currentQ.dimension.replace(/_/g, " ")}
              </span>
              {pendingFollowupQ && (
                <span className="inline-flex items-center gap-1 text-xs font-medium bg-amber-100 text-amber-800 px-2 py-0.5 rounded-full">
                  <Sparkles className="w-3 h-3" /> Adaptive Follow-up
                </span>
              )}
            </div>

            {!pendingFollowupQ ? (
              <>
                <p className="text-base font-semibold text-slate-900">{currentQ.question_text}</p>
                <p className="text-xs text-slate-600">
                  <span className="font-semibold">Why we ask:</span> {currentQ.rationale}
                </p>
                <textarea
                  rows={4}
                  value={answerText}
                  onChange={(e) => setAnswerText(e.target.value)}
                  placeholder="Enter your detailed business context here..."
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
                <div className="flex items-center justify-between gap-3 flex-wrap">
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() => handleSubmitAnswer(true)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <SkipForward className="w-3.5 h-3.5" />
                    <span>Skip Confidential Question</span>
                  </button>
                  <button
                    type="button"
                    disabled={loading || !answerText.trim()}
                    onClick={() => handleSubmitAnswer(false)}
                    className="inline-flex items-center gap-1.5 px-5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-medium"
                  >
                    {loading && <Loader2 className="w-4 h-4 animate-spin" />}
                    <span>Submit Answer</span>
                  </button>
                </div>
              </>
            ) : (
              <>
                <div className="text-xs text-slate-500 bg-white/80 rounded-lg p-3 border border-slate-200">
                  <span className="font-semibold text-slate-700">Your answer:</span> {pendingFollowupQ.answer_text}
                </div>
                <p className="text-base font-semibold text-slate-900">{pendingFollowupQ.follow_up_question}</p>
                <textarea
                  rows={3}
                  value={followupText}
                  onChange={(e) => setFollowupText(e.target.value)}
                  placeholder="Provide follow-up detail to sharpen Signal Stack discovery..."
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
                <div className="flex items-center justify-between gap-3">
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() => handleSubmitFollowup(true)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <SkipForward className="w-3.5 h-3.5" />
                    <span>Skip Follow-up</span>
                  </button>
                  <button
                    type="button"
                    disabled={loading || !followupText.trim()}
                    onClick={() => handleSubmitFollowup(false)}
                    className="inline-flex items-center gap-1.5 px-5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-medium"
                  >
                    <span>Save Follow-up & Continue</span>
                  </button>
                </div>
              </>
            )}
          </div>
        ) : (
          <div className="mt-6 rounded-xl border border-emerald-200 bg-emerald-50 p-6 flex items-center justify-between flex-wrap gap-4">
            <div className="flex items-center gap-3">
              <CheckCircle className="w-6 h-6 text-emerald-600" />
              <div>
                <h3 className="font-bold text-emerald-950">Interview Complete!</h3>
                <p className="text-xs text-emerald-800">
                  Your structured company intelligence profile is ready. Build your customized Signal Stack next.
                </p>
              </div>
            </div>
            <button
              onClick={handleBuildSignalStack}
              disabled={buildingStack}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium"
            >
              {buildingStack ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
              <span>{buildingStack ? "Discovering Competitors & Sources..." : "Build Customized Signal Stack"}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        )}
      </div>

      {/* Transcript & Editable Past Answers */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-base font-bold text-slate-900">Interview Transcript & Answer Editor</h3>
          {answeredCount > 0 && currentQ && (
            <button
              onClick={handleBuildSignalStack}
              disabled={buildingStack}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium"
            >
              {buildingStack && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              <span>Build Signal Stack Now</span>
            </button>
          )}
        </div>
        <div className="space-y-3">
          {questions.map((q) => {
            const done = Boolean(q.answer_text || q.is_skipped);
            const isEditing = editingId === q.id;
            return (
              <div key={q.id} className="rounded-lg border border-slate-200 p-4 text-sm">
                <div className="flex items-start justify-between gap-2">
                  <div className="font-semibold text-slate-900">
                    Q{q.question_number}. {q.question_text}
                  </div>
                  {done && (
                    <button
                      onClick={() => {
                        setEditingId(isEditing ? null : q.id);
                        setEditDraft(q.answer_text || "");
                      }}
                      className="inline-flex items-center gap-1 text-xs text-indigo-600 hover:text-indigo-800 shrink-0"
                    >
                      <Edit3 className="w-3.5 h-3.5" />
                      <span>{isEditing ? "Cancel" : "Edit"}</span>
                    </button>
                  )}
                </div>

                {isEditing ? (
                  <div className="mt-2 space-y-2">
                    <textarea
                      rows={3}
                      value={editDraft}
                      onChange={(e) => setEditDraft(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                    />
                    <button
                      onClick={() => handleSaveEdit(q)}
                      className="px-3 py-1.5 rounded-md bg-indigo-600 text-white text-xs font-medium"
                    >
                      Save & Reassess Signal Stack
                    </button>
                  </div>
                ) : (
                  <div className="mt-2 text-xs text-slate-700">
                    {q.is_skipped ? (
                      <span className="italic text-amber-700">Skipped as confidential</span>
                    ) : q.answer_text ? (
                      <>
                        <p>{q.answer_text}</p>
                        {q.follow_up_question && (
                          <div className="mt-2 pl-3 border-l-2 border-indigo-200 text-slate-600">
                            <span className="font-semibold">Follow-up:</span> {q.follow_up_question}
                            <br />
                            <span className="font-semibold">Response:</span>{" "}
                            {q.follow_up_skipped ? "Skipped" : q.follow_up_answer || "Awaiting response"}
                          </div>
                        )}
                      </>
                    ) : (
                      <span className="text-slate-400">Pending</span>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
