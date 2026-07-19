import { useState, useEffect, useCallback, useRef } from 'react';
import { Upload, Link2, Trash2, RefreshCw, FileText, Globe, Loader2, CheckCircle2, XCircle, Clock, RotateCcw, Search } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';

const API_BASE = '';

interface DocItem {
    id: number;
    filename: string;
    source_type: string;
    uploader_id: string;
    status: string;
    uploaded_at: string | null;
}

interface AdminPanelProps {
    token: string;
}

const statusConfig: Record<string, { icon: React.ReactNode; label: string; className: string }> = {
    PENDING: { icon: <Clock size={12} />, label: 'Đang chờ', className: 'admin-badge-pending' },
    PROCESSING: { icon: <Loader2 size={12} className="animate-spin" />, label: 'Đang xử lý', className: 'admin-badge-processing' },
    SUCCESS: { icon: <CheckCircle2 size={12} />, label: 'Hoàn thành', className: 'admin-badge-done' },
    FAILED: { icon: <XCircle size={12} />, label: 'Lỗi', className: 'admin-badge-error' },
    DELETED: { icon: <Trash2 size={12} />, label: 'Đã xóa', className: 'admin-badge-deleted' },
};

function StatusBadge({ status }: { status: string }) {
    const config = statusConfig[status] || { icon: null, label: status, className: 'admin-badge-default' };
    return (
        <span className={`admin-badge ${config.className}`}>
            {config.icon}
            {config.label}
        </span>
    );
}

function SourceIcon({ type }: { type: string }) {
    if (type === 'web') return <Globe size={16} className="text-blue-400" />;
    return <FileText size={16} className="text-violet-400" />;
}

export default function AdminPanel({ token }: AdminPanelProps) {
    const [documents, setDocuments] = useState<DocItem[]>([]);
    const [isLoadingDocs, setIsLoadingDocs] = useState(false);
    const [uploadingFile, setUploadingFile] = useState(false);
    const [uploadingUrl, setUploadingUrl] = useState(false);
    const [urlInput, setUrlInput] = useState('');
    const [searchQuery, setSearchQuery] = useState('');
    const [dragActive, setDragActive] = useState(false);
    const fileInputRef = useRef<HTMLInputElement>(null);

    const headers = useCallback(() => ({
        'Authorization': `Bearer ${token}`,
    }), [token]);

    const loadDocuments = useCallback(async () => {
        setIsLoadingDocs(true);
        try {
            const res = await fetch(`${API_BASE}/admin/documents`, { headers: headers() });
            if (res.ok) {
                const data = await res.json();
                setDocuments(data);
            }
        } catch (err) {
            console.error('Error loading documents:', err);
        } finally {
            setIsLoadingDocs(false);
        }
    }, [headers]);

    useEffect(() => {
        loadDocuments();
    }, [loadDocuments]);

    // Upload file
    const handleFileUpload = async (files: FileList | null) => {
        if (!files || files.length === 0) return;
        const file = files[0];
        const ext = file.name.split('.').pop()?.toLowerCase();
        if (!['pdf', 'docx'].includes(ext || '')) {
            alert('Chỉ chấp nhận file PDF và DOCX');
            return;
        }

        setUploadingFile(true);
        try {
            const formData = new FormData();
            formData.append('file', file);
            const res = await fetch(`${API_BASE}/admin/upload-document/`, {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${token}` },
                body: formData,
            });
            if (!res.ok) {
                const body = await res.json().catch(() => null);
                throw new Error(body?.detail || 'Upload thất bại');
            }
            await loadDocuments();
        } catch (err) {
            alert(err instanceof Error ? err.message : 'Upload thất bại');
        } finally {
            setUploadingFile(false);
            if (fileInputRef.current) fileInputRef.current.value = '';
        }
    };

    // Upload URL
    const handleUrlUpload = async () => {
        if (!urlInput.trim()) return;
        setUploadingUrl(true);
        try {
            const res = await fetch(`${API_BASE}/admin/upload-url/`, {
                method: 'POST',
                headers: { ...headers(), 'Content-Type': 'application/json' },
                body: JSON.stringify({ url: urlInput.trim() }),
            });
            if (!res.ok) {
                const body = await res.json().catch(() => null);
                throw new Error(body?.detail || 'Upload URL thất bại');
            }
            setUrlInput('');
            await loadDocuments();
        } catch (err) {
            alert(err instanceof Error ? err.message : 'Upload URL thất bại');
        } finally {
            setUploadingUrl(false);
        }
    };

    // Delete document
    const handleDelete = async (docId: number) => {
        if (!confirm('Bạn có chắc chắn muốn xóa tài liệu này?')) return;
        try {
            const res = await fetch(`${API_BASE}/admin/documents/${docId}`, {
                method: 'DELETE',
                headers: headers(),
            });
            if (res.ok) {
                await loadDocuments();
            }
        } catch (err) {
            console.error('Delete failed:', err);
        }
    };

    // Reindex document
    const handleReindex = async (docId: number) => {
        try {
            const res = await fetch(`${API_BASE}/admin/documents/${docId}/reindex`, {
                method: 'POST',
                headers: headers(),
            });
            if (res.ok) {
                await loadDocuments();
            }
        } catch (err) {
            console.error('Reindex failed:', err);
        }
    };

    // Reindex all
    const handleReindexAll = async () => {
        if (!confirm('Reindex toàn bộ tài liệu? Quá trình này có thể mất thời gian.')) return;
        try {
            await fetch(`${API_BASE}/admin/documents/reindex_all`, {
                method: 'POST',
                headers: headers(),
            });
            await loadDocuments();
        } catch (err) {
            console.error('Reindex all failed:', err);
        }
    };

    // Drag and drop handlers
    const handleDrag = (e: React.DragEvent) => {
        e.preventDefault();
        e.stopPropagation();
        if (e.type === 'dragenter' || e.type === 'dragover') setDragActive(true);
        else if (e.type === 'dragleave') setDragActive(false);
    };

    const handleDrop = (e: React.DragEvent) => {
        e.preventDefault();
        e.stopPropagation();
        setDragActive(false);
        handleFileUpload(e.dataTransfer.files);
    };

    // Filter documents
    const filteredDocs = documents.filter(d =>
        d.filename.toLowerCase().includes(searchQuery.toLowerCase()) ||
        d.source_type.toLowerCase().includes(searchQuery.toLowerCase())
    );

    const stats = {
        total: documents.length,
        done: documents.filter(d => d.status === 'SUCCESS').length,
        pending: documents.filter(d => d.status === 'PENDING' || d.status === 'PROCESSING').length,
        error: documents.filter(d => d.status === 'FAILED').length,
    };

    return (
        <div className="admin-panel">
            {/* Stats cards */}
            <div className="admin-stats-grid">
                <div className="admin-stat-card admin-stat-total">
                    <div className="admin-stat-number">{stats.total}</div>
                    <div className="admin-stat-label">Tổng tài liệu</div>
                </div>
                <div className="admin-stat-card admin-stat-done">
                    <div className="admin-stat-number">{stats.done}</div>
                    <div className="admin-stat-label">Đã xử lý</div>
                </div>
                <div className="admin-stat-card admin-stat-pending">
                    <div className="admin-stat-number">{stats.pending}</div>
                    <div className="admin-stat-label">Đang chờ</div>
                </div>
                <div className="admin-stat-card admin-stat-error">
                    <div className="admin-stat-number">{stats.error}</div>
                    <div className="admin-stat-label">Lỗi</div>
                </div>
            </div>

            {/* Upload section */}
            <div className="admin-upload-section">
                <h3 className="admin-section-title">
                    <Upload size={18} />
                    Tải tài liệu lên
                </h3>

                <div className="admin-upload-grid">
                    {/* File upload */}
                    <div
                        className={`admin-dropzone ${dragActive ? 'admin-dropzone-active' : ''}`}
                        onDragEnter={handleDrag}
                        onDragLeave={handleDrag}
                        onDragOver={handleDrag}
                        onDrop={handleDrop}
                        onClick={() => fileInputRef.current?.click()}
                    >
                        <input
                            ref={fileInputRef}
                            type="file"
                            accept=".pdf,.docx"
                            onChange={(e) => handleFileUpload(e.target.files)}
                            className="hidden"
                        />
                        {uploadingFile ? (
                            <div className="admin-dropzone-content">
                                <Loader2 size={32} className="animate-spin text-violet-400" />
                                <p className="admin-dropzone-title">Đang tải lên...</p>
                            </div>
                        ) : (
                            <div className="admin-dropzone-content">
                                <div className="admin-dropzone-icon">
                                    <FileText size={28} />
                                </div>
                                <p className="admin-dropzone-title">Kéo thả file hoặc nhấp để chọn</p>
                                <p className="admin-dropzone-subtitle">Hỗ trợ PDF, DOCX</p>
                            </div>
                        )}
                    </div>

                    {/* URL upload */}
                    <div className="admin-url-upload">
                        <div className="admin-url-icon">
                            <Globe size={28} />
                        </div>
                        <p className="admin-dropzone-title">Thêm từ URL</p>
                        <p className="admin-dropzone-subtitle">Nhập đường dẫn trang web</p>
                        <div className="admin-url-input-group">
                            <Input
                                value={urlInput}
                                onChange={(e) => setUrlInput(e.target.value)}
                                onKeyDown={(e) => e.key === 'Enter' && handleUrlUpload()}
                                placeholder="https://example.com/article"
                                className="admin-url-input"
                            />
                            <Button
                                onClick={handleUrlUpload}
                                disabled={!urlInput.trim() || uploadingUrl}
                                size="sm"
                                className="admin-url-btn"
                            >
                                {uploadingUrl ? <Loader2 size={16} className="animate-spin" /> : <Link2 size={16} />}
                            </Button>
                        </div>
                    </div>
                </div>
            </div>

            {/* Documents list */}
            <div className="admin-docs-section">
                <div className="admin-docs-header">
                    <h3 className="admin-section-title">
                        <FileText size={18} />
                        Tài liệu ({filteredDocs.length})
                    </h3>
                    <div className="admin-docs-actions">
                        <div className="admin-search-wrapper">
                            <Search size={14} className="admin-search-icon" />
                            <Input
                                value={searchQuery}
                                onChange={(e) => setSearchQuery(e.target.value)}
                                placeholder="Tìm kiếm..."
                                className="admin-search-input"
                            />
                        </div>
                        <Button variant="outline" size="sm" onClick={loadDocuments} className="admin-action-btn">
                            <RefreshCw size={14} />
                        </Button>
                        <Button variant="outline" size="sm" onClick={handleReindexAll} className="admin-action-btn">
                            <RotateCcw size={14} />
                            Reindex All
                        </Button>
                    </div>
                </div>

                {isLoadingDocs ? (
                    <div className="admin-loading">
                        <Loader2 size={24} className="animate-spin" />
                        <span>Đang tải...</span>
                    </div>
                ) : filteredDocs.length === 0 ? (
                    <div className="admin-empty">
                        <FileText size={40} />
                        <p>Chưa có tài liệu nào</p>
                        <p className="admin-empty-subtitle">Tải tài liệu lên để bắt đầu</p>
                    </div>
                ) : (
                    <div className="admin-docs-list">
                        {filteredDocs.map((doc, index) => (
                            <div
                                key={doc.id}
                                className="admin-doc-item"
                                style={{ animationDelay: `${index * 40}ms` }}
                            >
                                <div className="admin-doc-info">
                                    <SourceIcon type={doc.source_type} />
                                    <div className="admin-doc-details">
                                        <span className="admin-doc-name" title={doc.filename}>
                                            {doc.filename}
                                        </span>
                                        <div className="admin-doc-meta">
                                            <span className="admin-doc-type">{doc.source_type.toUpperCase()}</span>
                                            <span className="admin-doc-separator">•</span>
                                            <span>{doc.uploader_id}</span>
                                            {doc.uploaded_at && (
                                                <>
                                                    <span className="admin-doc-separator">•</span>
                                                    <span>{new Date(doc.uploaded_at).toLocaleDateString('vi-VN')}</span>
                                                </>
                                            )}
                                        </div>
                                    </div>
                                </div>
                                <div className="admin-doc-actions">
                                    <StatusBadge status={doc.status} />
                                    <button
                                        className="admin-icon-btn admin-icon-btn-reindex"
                                        onClick={() => handleReindex(doc.id)}
                                        title="Reindex"
                                    >
                                        <RotateCcw size={14} />
                                    </button>
                                    <button
                                        className="admin-icon-btn admin-icon-btn-delete"
                                        onClick={() => handleDelete(doc.id)}
                                        title="Xóa"
                                    >
                                        <Trash2 size={14} />
                                    </button>
                                </div>
                            </div>
                        ))}
                    </div>
                )}
            </div>
        </div>
    );
}
