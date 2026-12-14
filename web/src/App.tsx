import { useCallback, useEffect, useState } from "react";
import { BookOpen, RotateCcw, X } from "lucide-react";
import { AquariumPrompt, type AquariumSuggestion } from "@/components/ui/aquarium-prompt";

type Entry = {
  id: number;
  question: string;
  status: "loading" | "ok" | "miss" | "error";
  answer: string;
  sources: string[];
};

const DEFAULT_SUGGESTIONS: AquariumSuggestion[] = [
  {
    id: "Q1",
    label: "ESOP vesting",
    question:
      "What is the cliff period and total vesting schedule for Employee Stock Ownership Plans (ESOPs) granted to Band-3 engineers?",
  },
  {
    id: "Q2",
    label: "Cafeteria menu",
    question: "Which items are listed on the 4th-floor cafeteria lunch menu for this Friday?",
  },
  {
    id: "Q3",
    label: "Tier-1 hotel cap",
    question:
      "What is the maximum daily hotel-lodging reimbursement limit, in USD, for employee business travel to Tier-1 international cities?",
  },
  {
    id: "Q4",
    label: "Paternity leave",
    question:
      "How many weeks of paid paternity leave are full-time employees entitled to, and within what period after the child's birth must the leave be taken?",
  },
  {
    id: "Q5",
    label: "Gold card APR",
    question: "What annual percentage rate (APR) is charged on NovaPay's consumer gold credit card?",
  },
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
  const [suggestions, setSuggestions] = useState<AquariumSuggestion[]>(DEFAULT_SUGGESTIONS);
  const [entries, setEntries] = useState<Entry[]>([]);

  useEffect(() => {
    fetch(`${API_BASE}/api/info`)
      .then((res) =>
        res.ok
          ? readJsonSafe<{ pdf: string; chunks: number; questions: string[] }>(res)
          : Promise.reject()
      )
      .then((info) => {
        setPdfName(info.pdf);
        setChunkCount(info.chunks);
        if (info.questions?.length) {
          setSuggestions(
            info.questions.map((q, i) => ({
              id: `Q${i + 1}`,
              label: DEFAULT_SUGGESTIONS[i]?.label ?? `Question ${i + 1}`,
              question: q,
            }))
          );
        }
        setBackendReady(true);
      })
      .catch(() => {
        setBackendReady(false);
      });
  }, []);

  const askQuestion = useCallback(async (rawQuestion: string) => {
    const question = rawQuestion.trim();
    if (!question) return;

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
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-[#0f0f10] text-[#ededed]">
      <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-white/[0.08] bg-[#0f0f10] px-4 sm:px-6">
        <div className="flex items-center gap-2.5">
          <div className="grid h-7 w-7 shrink-0 place-items-center rounded-md border border-white/10 bg-[#19191b] text-[#ededed]">
            <BookOpen className="h-4 w-4" strokeWidth={1.5} />
          </div>
          <span className="text-[15px] font-medium text-[#ededed]">NovaPay Policy Filter</span>
        </div>

        <div className="hidden items-center gap-3 rounded-lg border border-white/[0.08] bg-[#141415] px-3 py-1.5 text-[12px] text-[#a1a1a6] tabular-nums md:flex">
          <span className="inline-flex items-center gap-1.5">
            <span
              className={`h-2 w-2 rounded-full ${
                backendReady === false ? "bg-[#e5484d]" : "bg-[#4cc38a]"
              }`}
            />
            {backendReady === false ? "Backend offline" : "Grounded"}
          </span>
          <span className="text-white/20">|</span>
          <span className="font-mono text-[#ededed]">{pdfName}</span>
          <span className="text-white/20">|</span>
          <span>{chunkCount} chunks</span>
        </div>

        <div className="flex items-center gap-2">
          {entries.length > 0 && (
            <button
              type="button"
              onClick={() => setEntries([])}
              className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border border-white/10 bg-[#19191b] px-3 text-[12px] font-medium text-[#a1a1a6] transition-colors duration-150 hover:bg-[#232325] hover:text-[#ededed]"
            >
              <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} />
              <span>Clear ({entries.length})</span>
            </button>
          )}
        </div>
      </header>

      <main className="relative min-h-0 flex-1">
        <AquariumPrompt
          dark
          title="NovaPay Policy Filter"
          placeholder="Ask about ESOP vesting, travel caps, or paternity leave"
          fish={26}
          suggestions={suggestions}
          onSubmit={askQuestion}
          className="!h-full !w-full !max-w-none !rounded-none"
        >
          {entries.length > 0 && (
            <div className="pointer-events-auto mt-5 flex min-h-0 w-full max-w-[680px] flex-1 flex-col gap-3 overflow-y-auto pb-4 pr-1">
              {entries.map((entry) => (
                <article
                  key={entry.id}
                  className="flex flex-col gap-2.5 rounded-[14px] border border-white/12 bg-[#141415]/90 p-4 backdrop-blur-md"
                >
                  <div className="flex items-start justify-between gap-3 border-b border-white/[0.08] pb-2.5">
                    <h4 className="m-0 min-w-0 flex-1 text-[14px] font-medium leading-[1.4] text-[#ededed]">
                      {entry.question}
                    </h4>
                    <div className="flex shrink-0 items-center gap-2">
                      <span
                        className={`rounded-md px-2 py-0.5 font-mono text-[11px] font-medium ${
                          entry.status === "ok"
                            ? "bg-[#4cc38a]/15 text-[#4cc38a]"
                            : entry.status === "loading"
                              ? "bg-[#232325] text-[#a1a1a6]"
                              : "bg-[#e5484d]/15 text-[#e5484d]"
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
                      <button
                        type="button"
                        aria-label="Dismiss answer"
                        onClick={() => setEntries((prev) => prev.filter((item) => item.id !== entry.id))}
                        className="grid h-6 w-6 cursor-pointer place-items-center rounded text-[#85858b] transition-colors duration-150 hover:bg-[#232325] hover:text-[#ededed]"
                      >
                        <X className="h-3.5 w-3.5" strokeWidth={1.5} />
                      </button>
                    </div>
                  </div>

                  <p
                    className={`m-0 text-[13.5px] leading-[1.55] ${
                      entry.status === "miss" || entry.status === "error"
                        ? "font-mono text-[#e5484d]"
                        : entry.status === "loading"
                          ? "text-[#85858b]"
                          : "text-[#ededed]"
                    }`}
                  >
                    {entry.answer}
                  </p>

                  {entry.sources.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                      <span className="mr-1 text-[11px] text-[#85858b]">Sources</span>
                      {entry.sources.map((src) => (
                        <span
                          key={src}
                          className="rounded-md border border-white/10 bg-[#19191b] px-2 py-0.5 font-mono text-[11px] text-[#a1a1a6] tabular-nums"
                        >
                          {src}
                        </span>
                      ))}
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}
        </AquariumPrompt>
      </main>

      <footer className="flex h-9 shrink-0 items-center justify-between border-t border-white/[0.08] bg-[#0f0f10] px-4 text-[12px] text-[#85858b] sm:px-6">
        <span>Made by Aarav</span>
        <span>NovaPay Policy Filter</span>
      </footer>
    </div>
  );
}
