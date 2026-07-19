import { useState, useEffect, useRef, useMemo, memo } from 'react';
import { Send, Plus, LogOut, MessageSquare, User, Bot, Trash2, Shield, MessageCircle, FileStack, Copy, Check, RefreshCw, ThumbsUp, ThumbsDown, Pencil, X } from 'lucide-react';
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import type { Options as RehypeKatexOptions } from 'rehype-katex';
import 'katex/dist/katex.min.css';
import AdminPanel from "@/components/AdminPanel";

// ============================================
// MARKDOWN RENDERER — Xử lý LaTeX + Streaming
// ============================================

/**
 * Tiền xử lý chuỗi Markdown từ Backend:
 * - Chuẩn hóa escape sequences (\\frac → \frac) bên ngoài code blocks
 * - Bảo vệ code blocks (``` ... ```) khỏi bị thay đổi
 * - Xử lý ký tự newline literal (\n trong JSON) thành newline thật
 */
function preprocessLatex(content: string): string {
  if (!content) return '';
  // Bước 1: Tách code blocks ra khỏi nội dung để bảo vệ chúng
  const codeBlockRegex = /(```[\s\S]*?```|`[^`\n]+`)/g;
  const codeBlocks: string[] = [];
  let processed = content.replace(codeBlockRegex, (match) => {
    codeBlocks.push(match);
    return `__CODE_BLOCK_${codeBlocks.length - 1}__`;
  });

  // Bước 2: Xử lý escape sequences trong phần text (ngoài code blocks)
  // Thay thế \[ ... \] và \\[ ... \\] thành $$ ... $$
  processed = processed
    .replace(/\\\\\[/g, '$$$$')
    .replace(/\\\\\]/g, '$$$$')
    .replace(/\\\[/g, '$$$$')
    .replace(/\\\]/g, '$$$$');

  // Thay thế \( ... \) và \\( ... \\) thành $ ... $
  processed = processed
    .replace(/\\\\\(/g, '$')
    .replace(/\\\\\)/g, '$')
    .replace(/\\\(/g, '$')
    .replace(/\\\)/g, '$');

  // Xử lý các khối block chứa \begin{...} \end{...} mà không được bọc bởi $$
  processed = processed.replace(/(?<!\$)(?<!\$\$)\\begin\{([a-z*]+)\}([\s\S]*?)\\end\{\1\}(?!\$)(?!\$\$)/g, (match) => {
    return `\n$$$$${match}$$$$\n`;
  });

  // Bước 3: Khôi phục lại code blocks
  processed = processed.replace(/__CODE_BLOCK_(\d+)__/g, (_match, index: string) => {
    return codeBlocks[parseInt(index)];
  });

  return processed;
}

/** Cấu hình rehype-katex: chịu lỗi khi streaming (công thức dở dang) */
const katexOptions: RehypeKatexOptions = {
  strict: false,            // Không throw khi gặp lệnh LaTeX không nhận diện   
  errorColor: '#ef4444',    // Màu đỏ cho phần lỗi (dễ nhận biết)
  trust: false,             // Không cho phép HTML trong LaTeX (bảo mật)
  globalGroup: true,        // Cho phép \def giữa các block
};

/** Custom components cho ReactMarkdown — bảo vệ code blocks khỏi KaTeX */
const markdownComponents: Components = {
  // Override thẻ <code>: nếu nằm trong <pre> (code block) thì render nguyên văn
  code({ className, children, ...props }) {
    // code block (có language class) — giữ nguyên, không cho KaTeX xử lý
    return (
      <code className={className} {...props}>
        {children}
      </code>
    );
  },
  // Override thẻ <pre>: thêm wrapper cho code block
  pre({ children, ...props }) {
    return (
      <pre {...props}>
        {children}
      </pre>
    );
  },
};

/** Memoized remark/rehype plugin arrays — tránh tạo mới mỗi render */
const remarkPlugins = [remarkGfm, remarkMath];
const rehypePlugins = [[rehypeKatex, katexOptions]] as never;

interface MarkdownRendererProps {
  content: string;
}

/**
 * Component render Markdown + LaTeX, được React.memo bọc để tránh
 * re-render không cần thiết khi các state khác thay đổi.
 * Chỉ re-render khi `content` thực sự thay đổi.
 */
const MarkdownRenderer = memo(function MarkdownRenderer({ content }: MarkdownRendererProps) {
  // useMemo: chỉ chạy preprocessLatex khi content thay đổi
  const processedContent = useMemo(() => preprocessLatex(content), [content]);

  return (
    <ReactMarkdown
      remarkPlugins={remarkPlugins}
      rehypePlugins={rehypePlugins}
      components={markdownComponents}
    >
      {processedContent}
    </ReactMarkdown>
  );
});

// --- TYPES ---
interface Chat {
    id: number;
    question: string;
    answer: string;
}

interface AuthSession {
    username: string;
    displayName: string;
    role: string;
    token: string;
}

interface ChatSession {
    id: number;
    title: string;
    created_at: string;
}

const API_BASE = '';

function parseSseEvents(text: string) {
    return text
        .split(/\n\n/)
        .map((event) => event.trim())
        .filter(Boolean)
        .map((event) => event.replace(/^data:\s*/m, ''))
        .filter(Boolean)
        .map((payload) => JSON.parse(payload));
}

export default function App() {
    // --- STATES ---
    const [authTab, setAuthTab] = useState<'login' | 'register'>('login');
    const [session, setSession] = useState<AuthSession | null>(() => {
        const stored = localStorage.getItem('cap_session');
        if (!stored) return null;

        try {
            return JSON.parse(stored);
        } catch (error) {
            localStorage.removeItem('cap_session');
            return null;
        }
    });

    // Admin tab state: 'documents' or 'chat'
    const [adminView, setAdminView] = useState<'documents' | 'chat'>('documents');

    // Quản lý Phiên (Sidebar) và Tin nhắn (Main Chat)
    const [sessions, setSessions] = useState<ChatSession[]>([]);
    const [currentSessionId, setCurrentSessionId] = useState<number | null>(null);
    const [chats, setChats] = useState<Chat[]>([]);

    const [input, setInput] = useState('');
    const [isLoading, setIsLoading] = useState(false);

    // Action button states
    const [copiedId, setCopiedId] = useState<number | null>(null);
    const [feedbackMap, setFeedbackMap] = useState<Record<number, 'like' | 'dislike'>>({});
    const [editingChatId, setEditingChatId] = useState<number | null>(null);
    const [editText, setEditText] = useState('');

    const scrollRef = useRef<HTMLDivElement>(null);

    const isAdmin = session?.role === 'admin';

    // Tự động cuộn xuống cuối
    useEffect(() => {
        if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }, [chats, isLoading]);

    // Tải danh sách phòng chat ngay khi đăng nhập
    useEffect(() => {
        if (session) {
            loadChatSessions();
        }
    }, [session]);

    // --- LOGIC AUTH ---
    const saveSession = (value: AuthSession) => {
        localStorage.setItem('cap_session', JSON.stringify(value));
        setSession(value);
    };

    const clearSession = () => {
        localStorage.removeItem('cap_session');
        setSession(null);
        setSessions([]);
        setChats([]);
        setCurrentSessionId(null);
    };

    const loginUser = async (username: string, password: string, displayName?: string) => {
        const form = new URLSearchParams();
        form.append('username', username);
        form.append('password', password);

        const response = await fetch(`${API_BASE}/login`, {
            method: 'POST',
            body: form,
        });

        if (!response.ok) {
            const body = await response.json().catch(() => null);
            throw new Error(body?.detail || response.statusText || 'Đăng nhập thất bại');
        }

        const data = await response.json();
        const storedName = localStorage.getItem(`cap_profile_${username}`) || username;
        const sessionData: AuthSession = {
            token: data.access_token,
            username,
            displayName: displayName || storedName,
            role: data.role,
        };

        if (displayName) {
            localStorage.setItem(`cap_profile_${username}`, displayName);
        }

        saveSession(sessionData);
    };

    const handleAuth = async (e: React.FormEvent) => {
        e.preventDefault();
        const formData = new FormData(e.target as HTMLFormElement);
        const username = (formData.get('username') as string).trim();
        const pass = (formData.get('pass') as string).trim();

        if (!username || !pass) {
            return alert('Vui lòng nhập tên đăng nhập và mật khẩu.');
        }

        try {
            if (authTab === 'register') {
                const name = (formData.get('name') as string).trim() || username;
                const response = await fetch(`${API_BASE}/register`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ username, password: pass }),
                });

                if (!response.ok) {
                    const body = await response.json().catch(() => null);
                    throw new Error(body?.detail || response.statusText || 'Đăng ký thất bại');
                }
                await loginUser(username, pass, name);
            } else {
                await loginUser(username, pass);
            }
        } catch (error) {
            console.error(error);
            alert(error instanceof Error ? error.message : 'Lỗi khi xác thực.');
        }
    };

    const handleLogout = () => {
        clearSession();
    };

    // --- CHAT LOGIC ---

    // Tải danh sách các phòng ở Sidebar
    const loadChatSessions = async () => {
        if (!session) return;
        try {
            const response = await fetch(`${API_BASE}/chat/sessions`, {
                headers: { Authorization: `Bearer ${session.token}` },
            });
            if (response.ok) {
                const data: ChatSession[] = await response.json();
                setSessions(data);
            }
        } catch (error) {
            console.error('Không tải được danh sách phiên chat', error);
        }
    };

    // Khi người dùng bấm vào 1 phòng bên Sidebar
    const handleSelectSession = async (sessionId: number) => {
        if (!session) return;
        setCurrentSessionId(sessionId);
        setIsLoading(true);
        try {
            const response = await fetch(`${API_BASE}/chat/sessions/${sessionId}/messages`, {
                headers: { Authorization: `Bearer ${session.token}` },
            });
            if (!response.ok) throw new Error("Không thể tải lịch sử tin nhắn");

            const data = await response.json();

            // Ép kiểu từ DB sang mảng Chat của UI (1 cặp Q-A)
            const formattedChats: Chat[] = [];
            for (let i = 0; i < data.length; i += 2) {
                if (data[i] && data[i].role === 'user') {
                    formattedChats.push({
                        id: data[i].id,
                        question: data[i].content,
                        answer: data[i + 1] ? data[i + 1].content : ''
                    });
                }
            }
            setChats(formattedChats);
        } catch (error) {
            console.error(error);
        } finally {
            setIsLoading(false);
        }
    };

    // Bấm nút tạo Cuộc hội thoại mới
    const createNewChat = () => {
        setCurrentSessionId(null); // Đưa về null để tạo phòng mới
        setChats([]);              // Làm trống màn hình
        setInput('');
    };

    // Xóa một phiên chat
    const deleteSession = async (e: React.MouseEvent, id: number) => {
        e.stopPropagation();
        if (!session) return;

        const confirmed = window.confirm("Bạn có chắc chắn muốn xóa cuộc hội thoại này?");
        if (!confirmed) return;

        try {
            const response = await fetch(`${API_BASE}/chat/sessions/${id}`, {
                method: 'DELETE',
                headers: {
                    'Authorization': `Bearer ${session.token}`
                }
            });

            if (!response.ok) {
                throw new Error("Không thể xóa trên server");
            }

            setSessions(prev => prev.filter(s => s.id !== id));

            setCurrentSessionId((prevCurrentId) => {
                if (prevCurrentId === id) {
                    createNewChat();
                    return null;
                }
                return prevCurrentId;
            });

        } catch (error) {
            console.error("Lỗi khi xóa phòng:", error);
            alert("Có lỗi xảy ra, không thể xóa phòng này!");
        }
    }

    // --- ACTION BUTTON HANDLERS ---
    const handleCopy = (text: string, chatId: number) => {
        navigator.clipboard.writeText(text).then(() => {
            setCopiedId(chatId);
            setTimeout(() => setCopiedId(null), 2000);
        });
    };

    const handleFeedback = (chatId: number, type: 'like' | 'dislike') => {
        setFeedbackMap((prev) => {
            // Toggle: nếu đã chọn rồi thì bỏ, nếu chưa thì đặt
            if (prev[chatId] === type) {
                const next = { ...prev };
                delete next[chatId];
                return next;
            }
            return { ...prev, [chatId]: type };
        });
    };

    const handleEditStart = (chat: Chat) => {
        setEditingChatId(chat.id);
        setEditText(chat.question);
    };

    const handleEditCancel = () => {
        setEditingChatId(null);
        setEditText('');
    };

    const handleEditSubmit = async (chatId: number) => {
        if (!editText.trim() || !session) return;
        // Xóa tất cả tin nhắn từ tin nhắn đang sửa trở đi (bao gồm cả nó)
        setChats((prev) => {
            const idx = prev.findIndex((c) => c.id === chatId);
            if (idx === -1) return prev;
            return prev.slice(idx + 1);
        });
        setEditingChatId(null);
        // Gửi lại câu hỏi đã sửa
        setInput(editText.trim());
        setEditText('');
        // Trigger gửi tin nhắn sau khi state input cập nhật
        setTimeout(() => {
            const sendBtn = document.querySelector('.chat-send-btn') as HTMLButtonElement;
            if (sendBtn) sendBtn.click();
        }, 50);
    };

    const handleRegenerate = async (chat: Chat) => {
        if (!session || !currentSessionId || isLoading) return;
        setIsLoading(true);
        const tempId = chat.id;
        // Reset câu trả lời cũ
        setChats((prev) =>
            prev.map((c) => c.id === tempId ? { ...c, answer: '' } : c)
        );

        try {
            const response = await fetch(`${API_BASE}/chat/stream`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    Authorization: `Bearer ${session.token}`,
                },
                body: JSON.stringify({
                    session_id: currentSessionId,
                    message: chat.question,
                }),
            });

            if (!response.ok) {
                const bodyText = await response.text();
                throw new Error(bodyText || response.statusText);
            }
            if (!response.body) throw new Error('Không có dữ liệu trả về');

            const reader = response.body.getReader();
            const decoder = new TextDecoder('utf-8');
            let aiAnswer = '';

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                const chunkText = decoder.decode(value, { stream: true });
                const events = parseSseEvents(chunkText);
                for (const event of events) {
                    if (event.content) {
                        aiAnswer += event.content;
                        setChats((prev) =>
                            prev.map((c) =>
                                c.id === tempId ? { ...c, answer: aiAnswer } : c
                            )
                        );
                    }
                }
            }
        } catch (error) {
            console.error('Regenerate thất bại:', error);
            alert(error instanceof Error ? error.message : 'Tạo lại thất bại');
        } finally {
            setIsLoading(false);
        }
    };

    // Gửi tin nhắn
    const handleSendMessage = async () => {
        if (!input.trim() || !session) return;
        setIsLoading(true);

        const question = input.trim();
        let activeSessionId = currentSessionId;

        try {
            // NẾU CHƯA CÓ PHÒNG -> TỰ ĐỘNG TẠO PHÒNG VÀ LẤY CÂU HỎI LÀM TIÊU ĐỀ
            if (!activeSessionId) {
                const res = await fetch(`${API_BASE}/chat/sessions`, {
                    method: 'POST',
                    headers: {
                        'Authorization': `Bearer ${session.token}`,
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ title: question })
                });

                if (!res.ok) throw new Error("Không thể khởi tạo phiên chat mới");
                const newSession = await res.json();

                activeSessionId = newSession.id;
                setCurrentSessionId(activeSessionId);
                setSessions((prev) => [newSession, ...prev]);
            }

            // GIAI ĐOẠN HIỂN THỊ UI
            const tempId = Date.now();
            const newChat: Chat = { id: tempId, question, answer: '' };
            setChats((prev) => [newChat, ...prev]);
            setInput('');

            // GỌI API STREAM
            const response = await fetch(`${API_BASE}/chat/stream`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    Authorization: `Bearer ${session.token}`,
                },
                body: JSON.stringify({
                    session_id: activeSessionId, // Bắt buộc phải là ID thật
                    message: question
                }),
            });

            if (!response.ok) {
                const bodyText = await response.text();
                throw new Error(bodyText || response.statusText);
            }

            if (!response.body) throw new Error("Khong co du lieu tra ve");
            const reader = response.body.getReader();
            const decoder = new TextDecoder('utf-8');
            let aiAnswer = '';

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;

                const chunkText = decoder.decode(value, { stream: true });
                const events = parseSseEvents(chunkText);

                for (const event of events) {
                    if (event.content) {
                        aiAnswer += event.content;
                        setChats((prev) =>
                            prev.map((chat) =>
                                chat.id === tempId ? { ...chat, answer: aiAnswer } : chat
                            )
                        );
                    }
                }
            }
        } catch (error) {
            console.error('Gửi tin nhắn thất bại:', error);
            alert(error instanceof Error ? error.message : 'Gửi yêu cầu thất bại');
            // Xóa tin nhắn tạm nếu xịt
            setChats((prev) => prev.filter((chat) => chat.question !== question));
        } finally {
            setIsLoading(false);
        }
    };

    // --- UI RENDER: AUTH ---
    if (!session) {
        return (
            <div className="auth-page">
                <div className="auth-card">
                    <div className="auth-header">
                        <div className="auth-logo">💬</div>
                        <h1 className="auth-title">Chat Assistant</h1>
                        <p className="auth-subtitle">Vui lòng đăng nhập để tiếp tục</p>
                    </div>

                    <div className="auth-tabs">
                        <button className={`auth-tab ${authTab === 'login' ? 'auth-tab-active' : ''}`} onClick={() => setAuthTab('login')}>Đăng nhập</button>
                        <button className={`auth-tab ${authTab === 'register' ? 'auth-tab-active' : ''}`} onClick={() => setAuthTab('register')}>Đăng ký</button>
                    </div>

                    <form onSubmit={handleAuth} className="auth-form">
                        {authTab === 'register' && <Input name="name" placeholder="Tên hiển thị" required />}
                        <Input name="username" type="text" placeholder="Tên đăng nhập" required />
                        <Input name="pass" type="password" placeholder="Mật khẩu" required />
                        <Button type="submit" className="auth-submit-btn">Tiếp tục</Button>
                    </form>
                </div>
            </div>
        );
    }

    // --- Chat view (shared by admin & user) ---
    const activeSessionInfo = sessions.find(s => s.id === currentSessionId);

    const chatView = (
        <div className="flex h-screen bg-background overflow-hidden font-sans text-foreground">
            {/* SIDEBAR */}
            <aside className="chat-sidebar">
                <div className="sidebar-header">
                    <div className="sidebar-logo">
                        <MessageSquare size={18} />
                    </div>
                    <span className="sidebar-brand">ChatPro</span>
                    {isAdmin && (
                        <span className="role-badge role-badge-admin">
                            <Shield size={10} />
                            Admin
                        </span>
                    )}
                </div>
                <div className="sidebar-new-chat">
                    <Button variant="outline" className="w-full justify-start gap-2 bg-background" onClick={createNewChat}>
                        <Plus size={16} /> Cuộc hội thoại mới
                    </Button>
                </div>
                <div className="sidebar-sessions">
                    {sessions.map((item) => (
                        <div
                            key={item.id}
                            onClick={() => handleSelectSession(item.id)}
                            className={`sidebar-session-item ${currentSessionId === item.id ? 'sidebar-session-active' : ''}`}
                        >
                            <div className="sidebar-session-title">{item.title}</div>
                            <button onClick={(e) => deleteSession(e, item.id)}>
                                <Trash2 size={14} className="sidebar-delete-icon" />
                            </button>
                        </div>
                    ))}
                </div>
                <div className="sidebar-footer">
                    <div className="sidebar-user">
                        <div className="sidebar-avatar">
                            {session.displayName[0]?.toUpperCase()}
                        </div>
                        <div className="sidebar-username">{session.displayName}</div>
                        <button onClick={handleLogout} className="sidebar-logout">
                            <LogOut size={16} />
                        </button>
                    </div>
                </div>
            </aside>

            {/* CHAT AREA */}
            <main className="chat-main">
                <header className="chat-header">
                    <h2 className="chat-header-title">{activeSessionInfo ? activeSessionInfo.title : 'Cuộc hội thoại mới'}</h2>
                    {isAdmin && (
                        <div className="admin-role-indicator">
                            <Shield size={14} />
                            Quản trị viên
                        </div>
                    )}
                </header>

                <div ref={scrollRef} className="chat-messages">
                    {/* Hiển thị màn hình trống khi tạo phiên mới */}
                    {chats.length === 0 && !isLoading && (
                        <div className="chat-empty">
                            <div className="chat-empty-icon">✨</div>
                            <h3 className="chat-empty-title">Bắt đầu trò chuyện</h3>
                            <p className="chat-empty-subtitle">Hỏi tôi bất cứ điều gì về tài liệu của bạn.</p>
                        </div>
                    )}

                    <div className="chat-messages-list">
                        {/* Lật ngược mảng chats để tin nhắn cũ ở trên, mới ở dưới */}
                        {[...chats].reverse().map((chat) => (
                            <div key={chat.id} className="chat-pair">
                                {/* Khu vực Câu hỏi của User */}
                                <div className="chat-msg-group chat-msg-group-user">
                                    <div className="chat-msg chat-msg-user">
                                        <div className="chat-avatar chat-avatar-user">
                                            <User size={16} />
                                        </div>
                                        {editingChatId === chat.id ? (
                                            <div className="chat-edit-area">
                                                <textarea
                                                    className="chat-edit-textarea"
                                                    value={editText}
                                                    onChange={(e) => setEditText(e.target.value)}
                                                    onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleEditSubmit(chat.id); } }}
                                                    rows={3}
                                                    autoFocus
                                                />
                                                <div className="chat-edit-buttons">
                                                    <button className="chat-edit-cancel" onClick={handleEditCancel}>
                                                        <X size={14} /> Hủy
                                                    </button>
                                                    <button className="chat-edit-submit" onClick={() => handleEditSubmit(chat.id)}>
                                                        <Send size={14} /> Gửi lại
                                                    </button>
                                                </div>
                                            </div>
                                        ) : (
                                            <div className="chat-bubble chat-bubble-user">
                                                {chat.question}
                                            </div>
                                        )}
                                    </div>
                                    {/* Nút Edit cho tin nhắn User */}
                                    {editingChatId !== chat.id && (
                                        <div className="chat-actions chat-actions-user">
                                            <button
                                                className="chat-action-btn"
                                                onClick={() => handleEditStart(chat)}
                                                title="Chỉnh sửa"
                                            >
                                                <Pencil size={14} />
                                            </button>
                                        </div>
                                    )}
                                </div>

                                {/* Khu vực Trả lời của AI */}
                                <div className="chat-msg-group chat-msg-group-ai">
                                    <div className="chat-msg chat-msg-ai">
                                        <div className="chat-avatar chat-avatar-ai">
                                            <Bot size={16} />
                                        </div>
                                        <div className="chat-bubble chat-bubble-ai">
                                            {chat.answer ? (
                                                <div className="ai-markdown">
                                                    <MarkdownRenderer content={chat.answer} />
                                                </div>
                                            ) : (
                                                <span>{isLoading && chat.answer === '' ? 'AI đang suy nghĩ...' : 'Chưa có phản hồi'}</span>
                                            )}
                                        </div>
                                    </div>
                                    {/* Nút Copy / Regenerate / Like / Dislike cho AI */}
                                    {chat.answer && (
                                        <div className="chat-actions chat-actions-ai">
                                            <button
                                                className={`chat-action-btn ${copiedId === chat.id ? 'chat-action-btn-active' : ''}`}
                                                onClick={() => handleCopy(chat.answer, chat.id)}
                                                title={copiedId === chat.id ? 'Đã copy!' : 'Copy'}
                                            >
                                                {copiedId === chat.id ? <Check size={14} /> : <Copy size={14} />}
                                            </button>
                                            <button
                                                className="chat-action-btn"
                                                onClick={() => handleRegenerate(chat)}
                                                disabled={isLoading}
                                                title="Tạo lại"
                                            >
                                                <RefreshCw size={14} />
                                            </button>
                                            <div className="chat-action-divider"></div>
                                            <button
                                                className={`chat-action-btn ${feedbackMap[chat.id] === 'like' ? 'chat-action-btn-liked' : ''}`}
                                                onClick={() => handleFeedback(chat.id, 'like')}
                                                title="Hữu ích"
                                            >
                                                <ThumbsUp size={14} />
                                            </button>
                                            <button
                                                className={`chat-action-btn ${feedbackMap[chat.id] === 'dislike' ? 'chat-action-btn-disliked' : ''}`}
                                                onClick={() => handleFeedback(chat.id, 'dislike')}
                                                title="Không hữu ích"
                                            >
                                                <ThumbsDown size={14} />
                                            </button>
                                        </div>
                                    )}
                                </div>
                            </div>
                        ))}
                    </div>

                    {/* Hiệu ứng loading nhấp nháy cho câu mới nhất */}
                    {isLoading && (
                        <div className="chat-loading">
                            <div className="chat-loading-avatar"></div>
                            <div className="chat-loading-bubble"></div>
                        </div>
                    )}
                </div>

                <div className="chat-input-area">
                    <div className="chat-input-wrapper">
                        <Input
                            value={input}
                            onChange={(e) => setInput(e.target.value)}
                            onKeyDown={(e) => e.key === 'Enter' && handleSendMessage()}
                            placeholder="Hỏi AI..."
                            className="chat-input"
                        />
                        <Button size="icon" onClick={handleSendMessage} disabled={!input.trim() || isLoading} className="chat-send-btn">
                            <Send size={18} />
                        </Button>
                    </div>
                </div>
            </main>
        </div>
    );

    // --- UI RENDER: ADMIN LAYOUT ---
    if (isAdmin) {
        return (
            <div className="app-layout">
                {/* Admin top navigation */}
                <nav className="admin-nav">
                    <div className="admin-nav-left">
                        <div className="admin-nav-logo">
                            <Shield size={18} />
                        </div>
                        <span className="admin-nav-brand">AI System Admin</span>
                    </div>
                    <div className="admin-nav-tabs">
                        <button
                            className={`admin-nav-tab ${adminView === 'documents' ? 'admin-nav-tab-active' : ''}`}
                            onClick={() => setAdminView('documents')}
                        >
                            <FileStack size={16} />
                            Quản lý tài liệu
                        </button>
                        <button
                            className={`admin-nav-tab ${adminView === 'chat' ? 'admin-nav-tab-active' : ''}`}
                            onClick={() => setAdminView('chat')}
                        >
                            <MessageCircle size={16} />
                            Chat AI
                        </button>
                    </div>
                    <div className="admin-nav-right">
                        <div className="admin-nav-user">
                            <div className="admin-nav-avatar">
                                {session.displayName[0]?.toUpperCase()}
                            </div>
                            <span className="admin-nav-username">{session.displayName}</span>
                            <span className="role-badge role-badge-admin">
                                <Shield size={10} />
                                Admin
                            </span>
                        </div>
                        <button onClick={handleLogout} className="admin-nav-logout" title="Đăng xuất">
                            <LogOut size={16} />
                        </button>
                    </div>
                </nav>

                {/* Admin content area */}
                <div className="admin-content">
                    {adminView === 'documents' ? (
                        <AdminPanel token={session.token} />
                    ) : (
                        chatView
                    )}
                </div>
            </div>
        );
    }

    // --- UI RENDER: USER LAYOUT (chat only) ---
    return chatView;
}