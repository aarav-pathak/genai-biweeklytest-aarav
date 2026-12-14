import { useCallback, useEffect, useState } from "react";
import { BookOpen, RotateCcw } from "lucide-react";
import { AquariumPrompt } from "@/components/ui/aquarium-prompt";

type Entry = {
  id: number;
  question: string;
  status: "loading" | "ok" | "miss" | "error";
  answer: string;
  sources: string[];
};

const FALLBACK_QUESTIONS = [
  "What is the cliff period and total vesting schedule for Employee Stock Ownership Plans (ESOPs) granted to Band-3 engineers?",
  "Which items are listed on the 4th-floor cafeteria lunch menu for this Friday?",
  "What is the maximum daily hotel-lodging reimbursement limit, in USD, for employee business travel to Tier-1 international cities?",
  "How many weeks of paid paternity leave are full-time employees entitled to, and within what period after the child's birth must the leave be taken?",
  "What annual percentage rate (APR) is charged on NovaPay's consumer gold credit card?",
];

const API_BASE =
  window.location.port === "8000" || window.location.port === "5173"
    ? ""
    : "http://127.0.0.1:8000";

async function readJsonSafe<T>(res: Response): Promise<T> {
  const raw = await res.text();
  if (!raw) {
    throw new Error(
      `Empty response (HTTP ${res.status}). Start the Python backend with: .venv/bin/python app.py`
    );
  }
  try {
    return JSON.parse(raw) as T;
  } catch {
    throw new Error(
      `Invalid response from server (HTTP ${res.status}). Ensure .venv/bin/python app.py is running on port 8000.`
    );
  }
}

export default function App() {
  const [pdfName, setPdfName] = useState("novapay_global_hr_manual_50p.pdf");
  const [chunkCount, setChunkCount] = useState<number>(100);
  const [backendReady, setBackendReady] = useState<boolean | null>(null);
  const [questions, setQuestions] = useState<string[]>(FALLBACK_QUESTIONS);
  const [activeIdx, setActiveIdx] = useState<number | null>(null);
  const [entries, setEntries] = useState<Entry[]>([]);

  useEffect(() => {
    fetch(`${API_BASE}/api/info`)
      .then((res) => (res.ok ? readJsonSafe<{ pdf: string; chunks: number; questions: string[] }>(res) : Promise.reject()))
      .then((info) => {
        setPdfName(info.pdf);
        setChunkCount(info.chunks);
        if (info.questions?.length) setQuestions(info.questions);
        setBackendReady(true);
      })
      .catch(() => {
        setBackendReady(false);
      });
  }, []);

  const askQuestion = useCallback(async (rawQuestion: string, presetIdx: number | null = null) => {
    const question = rawQuestion.trim();
    if (!question) return;

    setActiveIdx(presetIdx);
    const id = Date.now() + Math.random();
    setEntries((prev) => [
      { id, question, status: "loading", answer: "Retrieving handbook excerpts...", sources: [] },
      ...prev,
    ]);

    try {
      const res = await fetch(`${API_BASE}/api/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      const data = await readJsonSafe<{ answer?: string; sources?: string[]; error?: string }>(res);
      if (!res.ok) {
        throw new Error(data.error || `Request failed (${res.status})`);
      }
      setBackendReady(true);
      const ans = data.answer ?? "[not found]";
      const isMissing = ans === "[not found]";
      setEntries((prev) =>
        prev.map((item) =>
          item.id === id
            ? {
                ...item,
                status: isMissing ? "miss" : "ok",
                answer: ans,
                sources: Array.isArray(data.sources) ? data.sources : [],
              }
            : item
        )
      );
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Network error. Start backend with .venv/bin/python app.py";
      setBackendReady(false);
      setEntries((prev) =>
        prev.map((item) =>
          item.id === id
            ? { ...item, status: "error", answer: message, sources: [] }
            : item
        )
      );
    }
  }, []);

  return (
    <div className="mx-auto grid min-h-screen max-w-[1440px] grid-cols-1 bg-[#f5f7fa] text-[#111827] md:grid-cols-[280px_minmax(0,1fr)]">
      <aside className="flex min-w-0 flex-col gap-6 border-b border-[#111827]/10 bg-white px-5 py-6 md:border-b-0 md:border-r">
        <div className="flex items-center gap-2.5 border-b border-[#111827]/10 pb-4">
          <div className="grid h-7 w-7 shrink-0 place-items-center rounded-md bg-[#0b4757] text-white">
            <BookOpen className="h-4 w-4" strokeWidth={1.5} />
          </div>
          <div className="min-w-0">
            <div className="text-[15px] font-semibold leading-tight text-[#111827]">
              NovaPay HR Manual
            </div>
            <div className="mt-0.5 text-[12px] text-[#6b7487]">
              Policy reference assistant
            </div>
          </div>
        </div>

        <div>
          <p className="mb-2 text-[12px] font-medium text-[#6b7487]">
            Indexed handbook
          </p>
          <div className="flex flex-col gap-2 rounded-[10px] border border-[#111827]/10 bg-[#f5f7fa] p-3">
            <div className="break-all font-mono text-[12px] text-[#111827]">
              {pdfName}
            </div>
            <div className="flex items-center justify-between text-[12px] text-[#4b5565] tabular-nums">
              <span className="inline-flex items-center gap-1.5">
                <span
                  className={`h-2 w-2 rounded-full ${
                    backendReady === false ? "bg-[#dc2626]" : "bg-[#16a34a]"
                  }`}
                />
                {backendReady === false ? "Backend offline" : "Persisted store"}
              </span>
              <span>{chunkCount} chunks</span>
            </div>
          </div>
        </div>

        <div className="min-w-0">
          <p className="mb-2 text-[12px] font-medium text-[#6b7487]">
            Assessment questions
          </p>
          <div className="flex flex-col gap-2">
            {questions.map((q, idx) => {
              const isActive = activeIdx === idx;
              return (
                <button
                  key={idx}
                  type="button"
                  onClick={() => askQuestion(q, idx)}
                  className={`grid w-full cursor-pointer grid-cols-[24px_minmax(0,1fr)] items-start gap-2 rounded-lg border px-2.5 py-2 text-left text-[13px] leading-[1.4] transition-colors duration-150 ${
                    isActive
                      ? "border-[#111827]/10 bg-[#eceff4] font-medium text-[#111827]"
                      : "border-transparent bg-transparent text-[#4b5565] hover:bg-[#eceff4] hover:text-[#111827]"
                  }`}
                >
                  <span className="pt-0.5 font-mono text-[12px] text-[#6b7487] tabular-nums">
                    Q{idx + 1}
                  </span>
                  <span>{q}</span>
                </button>
              );
            })}
          </div>
        </div>
      </aside>

      <main className="flex min-w-0 max-w-[980px] flex-col gap-6 px-4 py-6 sm:px-8 sm:py-7">
        <header className="flex flex-wrap items-baseline justify-between gap-4">
          <div>
            <h1 className="m-0 text-[24px] font-medium leading-[1.15] tracking-[-0.015em] text-[#111827] sm:text-[28px]">
              HR policy lookup
            </h1>
            <p className="mt-1.5 text-[14px] text-[#4b5565]">
              Answers are retrieved strictly from the persisted NovaPay handbook with page citations
            </p>
          </div>
          {entries.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setEntries([]);
                setActiveIdx(null);
              }}
              className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border border-[#111827]/10 bg-white px-3 text-[13px] font-medium text-[#4b5565] transition-colors duration-150 hover:bg-[#eceff4] hover:text-[#111827]"
            >
              <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} />
              <span>Clear</span>
            </button>
          )}
        </header>

        <AquariumPrompt
          title="Ask the HR handbook"
          placeholder="Ask about ESOP vesting, travel caps, or paternity leave"
          fish={22}
          onSubmit={(q) => askQuestion(q, null)}
          className="!h-[320px] !max-w-none !rounded-[20px] sm:!h-[340px]"
        />

        <section aria-live="polite" className="flex flex-col gap-4">
          {entries.length === 0 ? (
            <div className="rounded-[14px] border border-[#111827]/10 bg-white p-5 text-[14px] text-[#4b5565] shadow-[0_1px_2px_rgba(0,0,0,0.04)]">
              Select Q1–Q5 from the left rail or send a question in the tank above to view grounded citations.
            </div>
          ) : (
            entries.map((entry) => (
              <article
                key={entry.id}
                className="flex flex-col gap-3.5 rounded-[14px] border border-[#111827]/10 bg-white p-5 shadow-[0_1px_2px_rgba(0,0,0,0.04)]"
              >
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#111827]/10 pb-3 sm:flex-nowrap">
                  <h2 className="m-0 min-w-0 flex-1 text-[15px] font-medium leading-[1.4] text-[#111827]">
                    {entry.question}
                  </h2>
                  <span
                    className={`shrink-0 rounded-md px-2 py-1 font-mono text-[12px] font-medium ${
                      entry.status === "ok"
                        ? "bg-[#16a34a]/10 text-[#166534]"
                        : entry.status === "loading"
                          ? "bg-[#eceff4] text-[#4b5565]"
                          : "bg-[#dc2626]/10 text-[#991b1b]"
                    }`}
                  >
                    {entry.status === "ok"
                      ? "Grounded"
                      : entry.status === "loading"
                        ? "Searching"
                        : entry.status === "miss"
                          ? "[not found]"
                          : "Error"}
                  </span>
                </div>

                <p
                  className={`m-0 text-[14px] leading-[1.6] ${
                    entry.status === "miss" || entry.status === "error"
                      ? "font-mono text-[#991b1b]"
                      : entry.status === "loading"
                        ? "text-[#6b7487]"
                        : "text-[#111827]"
                  }`}
                >
                  {entry.answer}
                </p>

                {entry.sources.length > 0 && (
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <span className="mr-1 text-[12px] text-[#6b7487]">Sources</span>
                    {entry.sources.map((src) => (
                      <span
                        key={src}
                        className="rounded-md border border-[#111827]/10 bg-[#f5f7fa] px-2 py-1 font-mono text-[12px] text-[#4b5565] tabular-nums"
                      >
                        {src}
                      </span>
                    ))}
                  </div>
                )}
              </article>
            ))
          )}
        </section>
      </main>
    </div>
  );
}
