import { useEffect, useRef, useState } from "preact/hooks";
import { marked } from "marked";
import { BookOpen, ChevronDown, ChevronUp, Loader2, Send, Sparkles } from "lucide-preact";
import type { MessageItem, SourceCitation } from "../lib/api";

interface ChatAreaProps {
  messages: MessageItem[];
  streaming: boolean;
  onSend: (question: string) => Promise<void>;
  hasDocuments: boolean;
}

function CitationList({ sources }: { sources: SourceCitation[] }) {
  const [expanded, setExpanded] = useState(false);
  if (!sources || sources.length === 0) return null;

  return (
    <div class="mt-3 border-t border-zinc-800/80 pt-2.5">
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        class="inline-flex items-center gap-1.5 text-[11px] font-medium text-zinc-400 transition hover:text-indigo-300"
      >
        <BookOpen class="h-3.5 w-3.5" />
        <span>
          {sources.length} source {sources.length === 1 ? "citation" : "citations"}
        </span>
        {expanded ? <ChevronUp class="h-3.5 w-3.5" /> : <ChevronDown class="h-3.5 w-3.5" />}
      </button>

      {expanded && (
        <div class="mt-2 space-y-2">
          {sources.map((src, idx) => (
            <div
              key={`${src.document_id}-${src.chunk_index}-${idx}`}
              class="rounded-lg border border-zinc-800 bg-zinc-950/70 p-2.5 text-xs"
            >
              <div class="flex items-center justify-between gap-2 text-[11px] font-medium text-indigo-300">
                <span class="truncate">
                  {src.filename} · Page {src.page_number}
                </span>
                <span class="shrink-0 rounded bg-indigo-500/15 px-1.5 py-0.5 text-[10px]">
                  {(src.score * 100).toFixed(0)}% match
                </span>
              </div>
              <p class="mt-1 line-clamp-3 text-[11px] leading-relaxed text-zinc-400">
                {src.snippet}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function ChatArea({ messages, streaming, onSend, hasDocuments }: ChatAreaProps) {
  const [input, setInput] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const handleSubmit = async (e: Event) => {
    e.preventDefault();
    const q = input.trim();
    if (!q || streaming) return;
    setInput("");
    await onSend(q);
  };

  return (
    <div class="flex min-h-0 flex-1 flex-col">
      <div class="flex-1 overflow-y-auto px-4 py-6 sm:px-8">
        {messages.length === 0 ? (
          <div class="mx-auto flex h-full max-w-2xl flex-col items-center justify-center text-center">
            <div class="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-500/15 text-indigo-400">
              <Sparkles class="h-6 w-6" />
            </div>
            <h2 class="text-xl font-semibold text-zinc-100">
              {hasDocuments ? "Ask anything about your documents" : "Upload a PDF or image to begin"}
            </h2>
            <p class="mt-2 max-w-md text-sm text-zinc-400">
              {hasDocuments
                ? "Your documents are indexed in pgvector. Answers stream live from Groq with page-level citations."
                : "Drop PDFs or scanned images in the sidebar. FastEmbed indexes them locally and Groq streams grounded answers."}
            </p>
          </div>
        ) : (
          <div class="mx-auto max-w-3xl space-y-5">
            {messages.map((msg) => {
              const isUser = msg.role === "user";
              return (
                <div
                  key={msg.id}
                  class={`flex ${isUser ? "justify-end" : "justify-start"}`}
                >
                  <div
                    class={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                      isUser
                        ? "bg-indigo-600 text-white"
                        : "border border-zinc-800/90 bg-zinc-900/90 text-zinc-200"
                    }`}
                  >
                    {isUser ? (
                      <p class="whitespace-pre-wrap">{msg.content}</p>
                    ) : msg.content ? (
                      <div
                        class="markdown-body"
                        dangerouslySetInnerHTML={{
                          __html: marked.parse(msg.content) as string,
                        }}
                      />
                    ) : (
                      <div class="flex items-center gap-2 text-zinc-400">
                        <Loader2 class="h-4 w-4 animate-spin" />
                        <span>Thinking...</span>
                      </div>
                    )}
                    {!isUser && msg.sources && <CitationList sources={msg.sources} />}
                  </div>
                </div>
              );
            })}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {/* Input bar */}
      <div class="border-t border-zinc-800/80 bg-zinc-950/80 px-4 py-3.5 sm:px-8">
        <form
          onSubmit={(e) => void handleSubmit(e)}
          class="mx-auto flex max-w-3xl items-center gap-2 rounded-2xl border border-zinc-800 bg-zinc-900 px-3 py-2 focus-within:border-indigo-500/60"
        >
          <input
            type="text"
            value={input}
            onInput={(e) => setInput((e.target as HTMLInputElement).value)}
            placeholder={
              hasDocuments
                ? "Ask a question about your uploaded PDFs..."
                : "Upload a document first, or ask a question..."
            }
            disabled={streaming}
            class="flex-1 bg-transparent px-1 text-sm text-zinc-100 placeholder-zinc-500 focus:outline-none disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={streaming || !input.trim()}
            class="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
            title="Send"
          >
            {streaming ? (
              <Loader2 class="h-4 w-4 animate-spin" />
            ) : (
              <Send class="h-4 w-4" />
            )}
          </button>
        </form>
      </div>
    </div>
  );
}
