import { useSyncExternalStore } from "react";

export type User = { username: string; password: string; name: string };
export type Message = { id: string; role: "user" | "assistant"; content: string; createdAt: number };
export type ChatSession = { id: string; title: string; createdAt: number; messages: Message[] };
export type DocItem = { id: string; name: string; size: number; addedAt: number };

const KEYS = {
  users: "rag.users",
  current: "rag.currentUser",
  chats: (username: string) => `rag.chats.${username}`,
  docs: (username: string) => `rag.docs.${username}`,
};

const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

function read<T>(key: string, fallback: T): T {
  if (typeof window === "undefined") return fallback;
  try {
    const v = localStorage.getItem(key);
    return v ? (JSON.parse(v) as T) : fallback;
  } catch {
    return fallback;
  }
}
function write<T>(key: string, value: T) {
  if (typeof window === "undefined") return;
  localStorage.setItem(key, JSON.stringify(value));
  emit();
}

export const auth = {
  current(): string | null {
    return read<string | null>(KEYS.current, null);
  },
  register(name: string, username: string, password: string): string | null {
    const users = read<User[]>(KEYS.users, []);
    if (users.find((u) => u.username === username)) return "Tên đăng nhập đã được đăng ký";
    users.push({ name, username, password });
    write(KEYS.users, users);
    write(KEYS.current, username);
    return null;
  },
  login(username: string, password: string): string | null {
    const users = read<User[]>(KEYS.users, []);
    const u = users.find((x) => x.username === username && x.password === password);
    if (!u) return "Tên đăng nhập hoặc mật khẩu không đúng";
    write(KEYS.current, username);
    return null;
  },
  logout() {
    write(KEYS.current, null);
  },
  user(): User | null {
    const username = auth.current();
    if (!username) return null;
    return read<User[]>(KEYS.users, []).find((u) => u.username === username) ?? null;
  },
};

export const chats = {
  list(username: string): ChatSession[] {
    return read<ChatSession[]>(KEYS.chats(username), []);
  },
  save(username: string, list: ChatSession[]) {
    write(KEYS.chats(username), list);
  },
  create(username: string): ChatSession {
    const list = chats.list(username);
    const session: ChatSession = {
      id: crypto.randomUUID(),
      title: "Cuộc trò chuyện mới",
      createdAt: Date.now(),
      messages: [],
    };
    chats.save(username, [session, ...list]);
    return session;
  },
  remove(username: string, id: string) {
    chats.save(username, chats.list(username).filter((c) => c.id !== id));
  },
  addMessage(username: string, id: string, m: Message) {
    const list = chats.list(username);
    const idx = list.findIndex((c) => c.id === id);
    if (idx === -1) return;
    list[idx].messages.push(m);
    if (list[idx].messages.length === 1 && m.role === "user") {
      list[idx].title = m.content.slice(0, 40);
    }
    chats.save(username, list);
  },
};

export const docs = {
  list(username: string): DocItem[] {
    return read<DocItem[]>(KEYS.docs(username), []);
  },
  add(username: string, item: DocItem) {
    write(KEYS.docs(username), [item, ...docs.list(username)]);
  },
  remove(username: string, id: string) {
    write(KEYS.docs(username), docs.list(username).filter((d) => d.id !== id));
  },
};

export function useStore<T>(selector: () => T): T {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      const onStorage = () => cb();
      window.addEventListener("storage", onStorage);
      return () => {
        listeners.delete(cb);
        window.removeEventListener("storage", onStorage);
      };
    },
    selector,
    selector,
  );
}

// Mock RAG answer
export function mockAnswer(question: string, sources: DocItem[]): string {
  const ref = sources.length
    ? `\n\n**Nguồn tham khảo:** ${sources.slice(0, 3).map((d) => d.name).join(", ")}`
    : "\n\n*Chưa có tài liệu nào trong kho. Hãy thêm tài liệu để câu trả lời chính xác hơn.*";
  return `Dựa trên kho tri thức của bạn, đây là câu trả lời cho: "${question}".\n\nĐây là phản hồi mô phỏng từ hệ thống RAG. Trong phiên bản thực tế, câu trả lời sẽ được sinh từ mô hình ngôn ngữ kết hợp với các đoạn văn bản truy xuất được từ tài liệu.${ref}`;
}