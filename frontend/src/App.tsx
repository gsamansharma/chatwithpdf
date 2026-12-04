import { useCallback, useEffect, useState } from "preact/hooks";
import { Menu, X, Cpu } from "lucide-preact";
import {
  api,
  type ConversationItem,
  type DocumentItem,
  type HealthResponse,
  type MessageItem,
} from "./lib/api";
import { Sidebar } from "./components/Sidebar";
import { ChatArea } from "./components/ChatArea";

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [selectedModel, setSelectedModel] = useState<string>("openai/gpt-oss-120b");
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [activeConvoId, setActiveConvoId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [uploading, setUploading] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const refreshSidebar = useCallback(async () => {
    const [docs, convos] = await Promise.all([
      api.listDocuments(),
      api.listConversations(),
    ]);
    setDocuments(docs);
    setConversations(convos);
  }, []);

  useEffect(() => {
    void api
      .health()
      .then((h) => {
        setHealth(h);
        if (h.groq_model) setSelectedModel(h.groq_model);
      })
      .catch(() => setHealth(null));
    void refreshSidebar().catch((err) => setError(err.message));
  }, [refreshSidebar]);

  const handleSelectConversation = async (id: string) => {
    setError(null);
    setActiveConvoId(id);
    setSidebarOpen(false);
    try {
      const msgs = await api.getMessages(id);
      setMessages(msgs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load messages");
    }
  };

  const handleNewChat = () => {
    setActiveConvoId(null);
    setMessages([]);
    setError(null);
    setSidebarOpen(false);
  };

  const handleUpload = async (files: FileList | File[]) => {
    setUploading(true);
    setError(null);
    try {
      const uploaded = await api.uploadDocuments(files);
      setDocuments((prev) => [...uploaded, ...prev]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteDoc = async (id: string) => {
    setError(null);
    try {
      await api.deleteDocument(id);
      setDocuments((prev) => prev.filter((d) => d.id !== id));
      setSelectedDocIds((prev) => prev.filter((d) => d !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  };

  const handleDeleteConversation = async (id: string) => {
    setError(null);
    try {
      await api.deleteConversation(id);
      setConversations((prev) => prev.filter((c) => c.id !== id));
      if (activeConvoId === id) {
        setActiveConvoId(null);
        setMessages([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  };

  const handleToggleDoc = (id: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const handleSend = async (question: string) => {
    setError(null);
    setStreaming(true);

    const tempUserId = `user-${Date.now()}`;
    const tempAsstId = `asst-${Date.now()}`;
    const now = new Date().toISOString();

    setMessages((prev) => [
      ...prev,
      {
        id: tempUserId,
        conversation_id: activeConvoId ?? "pending",
        role: "user",
        content: question,
        created_at: now,
      },
      {
        id: tempAsstId,
        conversation_id: activeConvoId ?? "pending",
        role: "assistant",
        content: "",
        sources: [],
        created_at: now,
      },
    ]);

    try {
      await api.streamChat(
        {
          question,
          conversation_id: activeConvoId,
          document_ids: selectedDocIds.length > 0 ? selectedDocIds : null,
          model: selectedModel,
        },
        {
          onMeta: ({ conversation_id, sources }) => {
            setActiveConvoId(conversation_id);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAsstId ? { ...m, conversation_id, sources } : m,
              ),
            );
          },
          onToken: (token) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAsstId ? { ...m, content: m.content + token } : m,
              ),
            );
          },
          onDone: ({ message_id }) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === tempAsstId ? { ...m, id: message_id } : m)),
            );
          },
          onError: (detail) => {
            setError(detail);
          },
        },
      );
      await refreshSidebar();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Streaming failed");
      setMessages((prev) => prev.filter((m) => m.id !== tempAsstId || m.content.length > 0));
    } finally {
      setStreaming(false);
    }
  };

  return (
    <div class="flex h-screen w-screen overflow-hidden bg-zinc-950 text-zinc-100">
      {/* Mobile drawer backdrop */}
      {sidebarOpen && (
        <div
          class="fixed inset-0 z-30 bg-black/60 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <div
        class={`fixed inset-y-0 left-0 z-40 transform transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <Sidebar
          documents={documents}
          selectedDocIds={selectedDocIds}
          onToggleDoc={handleToggleDoc}
          onUpload={handleUpload}
          onDeleteDoc={handleDeleteDoc}
          conversations={conversations}
          activeConversationId={activeConvoId}
          onSelectConversation={(id) => void handleSelectConversation(id)}
          onNewChat={handleNewChat}
          onDeleteConversation={handleDeleteConversation}
          uploading={uploading}
        />
      </div>

      {/* Main area */}
      <main class="flex min-w-0 flex-1 flex-col">
        <header class="flex items-center justify-between border-b border-zinc-800/80 px-4 py-3">
          <div class="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setSidebarOpen(!sidebarOpen)}
              class="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100 lg:hidden"
              title="Toggle sidebar"
            >
              {sidebarOpen ? <X class="h-5 w-5" /> : <Menu class="h-5 w-5" />}
            </button>
            <span class="text-sm font-medium text-zinc-200">
              {activeConvoId
                ? conversations.find((c) => c.id === activeConvoId)?.title ?? "Chat"
                : "New Conversation"}
            </span>
          </div>

          <div class="flex items-center gap-2 text-xs">
            <label
              class={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 ${
                health?.status === "ok"
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-zinc-700 bg-zinc-900 text-zinc-400"
              }`}
              title={
                health?.available_models?.find((m) => m.id === selectedModel)?.description ??
                "Select Groq model"
              }
            >
              <Cpu class="h-3.5 w-3.5 shrink-0" />
              <select
                value={selectedModel}
                onChange={(e) => setSelectedModel((e.target as HTMLSelectElement).value)}
                disabled={streaming}
                aria-label="Select Groq model"
                class="cursor-pointer bg-transparent text-xs font-medium text-inherit focus:outline-none disabled:cursor-not-allowed"
              >
                {(health?.available_models && health.available_models.length > 0
                  ? health.available_models
                  : [
                      {
                        id: "openai/gpt-oss-120b",
                        label: "GPT-OSS 120B",
                        badge: "More Accurate",
                        description: "",
                      },
                      {
                        id: "qwen/qwen3.8-27b",
                        label: "Qwen 3.8 27B",
                        badge: "Balanced",
                        description: "",
                      },
                      {
                        id: "openai/gpt-oss-20b",
                        label: "GPT-OSS 20B",
                        badge: "Faster",
                        description: "",
                      },
                    ]
                ).map((m) => (
                  <option key={m.id} value={m.id} class="bg-zinc-900 text-zinc-100">
                    {m.label} · {m.badge}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </header>

        {error && (
          <div class="mx-4 mt-3 flex items-center justify-between rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-2.5 text-xs text-red-200 sm:mx-8">
            <span>{error}</span>
            <button
              type="button"
              onClick={() => setError(null)}
              class="ml-4 text-red-300 hover:text-white"
            >
              <X class="h-4 w-4" />
            </button>
          </div>
        )}

        <ChatArea
          messages={messages}
          streaming={streaming}
          onSend={handleSend}
          hasDocuments={documents.length > 0}
        />
      </main>
    </div>
  );
}
