import { useRef, useState } from "preact/hooks";
import {
  FileText,
  MessageSquare,
  Plus,
  Trash2,
  Upload,
  CheckSquare,
  Square,
  Loader2,
} from "lucide-preact";
import type { ConversationItem, DocumentItem } from "../lib/api";

interface SidebarProps {
  documents: DocumentItem[];
  selectedDocIds: string[];
  onToggleDoc: (id: string) => void;
  onUpload: (files: FileList | File[]) => Promise<void>;
  onDeleteDoc: (id: string) => Promise<void>;
  conversations: ConversationItem[];
  activeConversationId: string | null;
  onSelectConversation: (id: string) => void;
  onNewChat: () => void;
  onDeleteConversation: (id: string) => Promise<void>;
  uploading: boolean;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function Sidebar({
  documents,
  selectedDocIds,
  onToggleDoc,
  onUpload,
  onDeleteDoc,
  conversations,
  activeConversationId,
  onSelectConversation,
  onNewChat,
  onDeleteConversation,
  uploading,
}: SidebarProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const handleFiles = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    await onUpload(files);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  return (
    <aside class="flex h-full w-80 shrink-0 flex-col border-r border-zinc-800/80 bg-zinc-900/70">
      <div class="flex items-center justify-between border-b border-zinc-800/80 px-4 py-3.5">
        <div class="flex items-center gap-2.5">
          <div class="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500/20 text-indigo-400">
            <FileText class="h-4 w-4" />
          </div>
          <div>
            <h1 class="text-sm font-semibold tracking-tight text-zinc-100">ChatWithPDF</h1>
            <p class="text-[11px] text-zinc-400">Preact + FastAPI + pgvector</p>
          </div>
        </div>
        <button
          type="button"
          onClick={onNewChat}
          class="inline-flex items-center gap-1 rounded-lg border border-zinc-700/80 bg-zinc-800/80 px-2.5 py-1.5 text-xs font-medium text-zinc-200 transition hover:border-indigo-500/50 hover:bg-zinc-800"
          title="New Chat"
        >
          <Plus class="h-3.5 w-3.5" />
          New
        </button>
      </div>

      {/* Upload dropzone */}
      <div class="p-3">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            void handleFiles(e.dataTransfer?.files ?? null);
          }}
          onClick={() => !uploading && fileInputRef.current?.click()}
          class={`flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed px-3 py-4 text-center transition ${
            dragging
              ? "border-indigo-400 bg-indigo-500/10"
              : "border-zinc-700/80 bg-zinc-950/40 hover:border-zinc-600 hover:bg-zinc-950/70"
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.png,.jpg,.jpeg,.webp,.bmp,.tiff"
            class="hidden"
            onChange={(e) => void handleFiles((e.target as HTMLInputElement).files)}
          />
          {uploading ? (
            <Loader2 class="mb-1.5 h-5 w-5 animate-spin text-indigo-400" />
          ) : (
            <Upload class="mb-1.5 h-5 w-5 text-zinc-400" />
          )}
          <p class="text-xs font-medium text-zinc-200">
            {uploading ? "Indexing documents..." : "Drop PDFs or images"}
          </p>
          <p class="mt-0.5 text-[11px] text-zinc-500">PDF, PNG, JPG up to 25 MB</p>
        </div>
      </div>

      {/* Documents */}
      <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div class="flex items-center justify-between px-4 py-1.5">
          <span class="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
            Documents ({documents.length})
          </span>
          {selectedDocIds.length > 0 && (
            <span class="text-[11px] text-indigo-400">
              {selectedDocIds.length} filtered
            </span>
          )}
        </div>

        <div class="max-h-56 space-y-1 overflow-y-auto px-2.5 pb-2">
          {documents.length === 0 ? (
            <p class="px-2 py-3 text-xs text-zinc-500">No documents uploaded yet.</p>
          ) : (
            documents.map((doc) => {
              const checked = selectedDocIds.includes(doc.id);
              return (
                <div
                  key={doc.id}
                  class="group flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-xs transition hover:bg-zinc-800/60"
                >
                  <button
                    type="button"
                    onClick={() => onToggleDoc(doc.id)}
                    class="flex min-w-0 flex-1 items-center gap-2 text-left"
                    title="Filter chat to this document"
                  >
                    {checked ? (
                      <CheckSquare class="h-3.5 w-3.5 shrink-0 text-indigo-400" />
                    ) : (
                      <Square class="h-3.5 w-3.5 shrink-0 text-zinc-600 group-hover:text-zinc-400" />
                    )}
                    <div class="min-w-0 flex-1">
                      <p class="truncate font-medium text-zinc-200">{doc.filename}</p>
                      <p class="text-[10px] text-zinc-500">
                        {doc.page_count}p · {doc.chunk_count} chunks · {formatBytes(doc.file_size)}
                      </p>
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => void onDeleteDoc(doc.id)}
                    class="rounded p-1 text-zinc-600 opacity-0 transition hover:bg-red-500/10 hover:text-red-400 group-hover:opacity-100"
                    title="Delete document"
                  >
                    <Trash2 class="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>

        {/* Conversations */}
        <div class="mt-2 border-t border-zinc-800/80 px-4 pt-3 pb-1.5">
          <span class="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
            History ({conversations.length})
          </span>
        </div>

        <div class="flex-1 space-y-1 overflow-y-auto px-2.5 pb-3">
          {conversations.length === 0 ? (
            <p class="px-2 py-2 text-xs text-zinc-500">Start a conversation below.</p>
          ) : (
            conversations.map((convo) => {
              const active = convo.id === activeConversationId;
              return (
                <div
                  key={convo.id}
                  class={`group flex items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-xs transition ${
                    active
                      ? "bg-indigo-500/15 text-indigo-200"
                      : "text-zinc-400 hover:bg-zinc-800/60 hover:text-zinc-200"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => onSelectConversation(convo.id)}
                    class="flex min-w-0 flex-1 items-center gap-2 text-left"
                  >
                    <MessageSquare class="h-3.5 w-3.5 shrink-0 opacity-70" />
                    <span class="truncate">{convo.title}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => void onDeleteConversation(convo.id)}
                    class="rounded p-1 text-zinc-600 opacity-0 transition hover:bg-red-500/10 hover:text-red-400 group-hover:opacity-100"
                    title="Delete chat"
                  >
                    <Trash2 class="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>
      </div>
    </aside>
  );
}
