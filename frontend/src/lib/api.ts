export interface ModelOption {
  id: string;
  label: string;
  badge: string;
  description: string;
}

export interface HealthResponse {
  status: string;
  database: string;
  redis: string;
  embeddings_ready: boolean;
  groq_model: string;
  available_models?: ModelOption[];
}

export interface DocumentItem {
  id: string;
  filename: string;
  content_type: string;
  file_size: number;
  page_count: number;
  chunk_count: number;
  created_at: string;
}

export interface SourceCitation {
  document_id: string;
  filename: string;
  page_number: number;
  chunk_index: number;
  snippet: string;
  score: number;
}

export interface ConversationItem {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface MessageItem {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  sources?: SourceCitation[] | null;
  created_at: string;
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) detail = body.detail;
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  health: () => requestJson<HealthResponse>("/api/health"),

  listDocuments: () => requestJson<DocumentItem[]>("/api/documents"),

  uploadDocuments: (files: FileList | File[]) => {
    const form = new FormData();
    for (const file of Array.from(files)) {
      form.append("files", file);
    }
    return requestJson<DocumentItem[]>("/api/documents/upload", {
      method: "POST",
      body: form,
    });
  },

  deleteDocument: (id: string) =>
    requestJson<void>(`/api/documents/${id}`, { method: "DELETE" }),

  listConversations: () => requestJson<ConversationItem[]>("/api/conversations"),

  getMessages: (conversationId: string) =>
    requestJson<MessageItem[]>(`/api/conversations/${conversationId}/messages`),

  deleteConversation: (id: string) =>
    requestJson<void>(`/api/conversations/${id}`, { method: "DELETE" }),

  async streamChat(
    params: {
      question: string;
      conversation_id?: string | null;
      document_ids?: string[] | null;
      model?: string | null;
    },
    handlers: {
      onMeta: (data: { conversation_id: string; sources: SourceCitation[] }) => void;
      onToken: (token: string) => void;
      onDone: (data: { message_id: string }) => void;
      onError: (detail: string) => void;
    },
  ) {
    const res = await fetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    });

    if (!res.ok || !res.body) {
      let detail = `Chat request failed (${res.status})`;
      try {
        const err = await res.json();
        if (err?.detail) detail = err.detail;
      } catch {
        // ignore
      }
      throw new Error(detail);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";

      for (const frame of frames) {
        if (!frame.trim()) continue;
        let eventType = "message";
        let dataLine = "";
        for (const line of frame.split("\n")) {
          if (line.startsWith("event:")) eventType = line.slice(6).trim();
          else if (line.startsWith("data:")) dataLine += line.slice(5).trim();
        }
        if (!dataLine) continue;
        const parsed = JSON.parse(dataLine);
        if (eventType === "meta") handlers.onMeta(parsed);
        else if (eventType === "token") handlers.onToken(parsed.token);
        else if (eventType === "done") handlers.onDone(parsed);
        else if (eventType === "error") handlers.onError(parsed.detail ?? "Stream error");
      }
    }
  },
};
