import { useState, useRef, useEffect } from 'react';
import { UploadCloud, CheckCircle, AlertCircle, FileText, Send, Bot, User, Trash2 } from 'lucide-react';

const API_URL = import.meta.env.VITE_API_URL || (import.meta.env.PROD ? '' : 'http://localhost:8000');

export default function App() {
    const [file, setFile] = useState(null);
    const [uploadStatus, setUploadStatus] = useState({ type: '', msg: '' });
    const [isUploading, setIsUploading] = useState(false);
    const [isDragActive, setIsDragActive] = useState(false);
    const [hasDocument, setHasDocument] = useState(false);
    const fileInputRef = useRef(null);

    const [messages, setMessages] = useState([
        { role: 'bot', text: 'Hello! Please upload a PDF to start asking questions.' }
    ]);
    const [inputMessage, setInputMessage] = useState('');
    const [isTyping, setIsTyping] = useState(false);

    useEffect(() => {
        const checkStatus = async () => {
            try {
                const response = await fetch(`${API_URL}/api/status`);
                if (response.ok) {
                    const data = await response.json();
                    setHasDocument(data.has_document);
                }
            } catch (error) {
                console.error("Error checking document status", error);
            }
        };
        checkStatus();
    }, []);

    const handleDrag = (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (e.type === "dragenter" || e.type === "dragover") {
            setIsDragActive(true);
        } else if (e.type === "dragleave") {
            setIsDragActive(false);
        }
    };

    const handleDrop = (e) => {
        e.preventDefault();
        e.stopPropagation();
        setIsDragActive(false);
        if (e.dataTransfer.files && e.dataTransfer.files[0]) {
            const droppedFile = e.dataTransfer.files[0];
            if (droppedFile.type === "application/pdf") {
                setFile(droppedFile);
                setUploadStatus({ type: '', msg: '' });
            } else {
                setUploadStatus({ type: 'error', msg: 'Please select a valid PDF file.' });
            }
        }
    };

    const handleFileChange = (e) => {
        if (e.target.files && e.target.files[0]) {
            const selectedFile = e.target.files[0];
            if (selectedFile.type === "application/pdf") {
                setFile(selectedFile);
                setUploadStatus({ type: '', msg: '' });
            } else {
                setUploadStatus({ type: 'error', msg: 'Please select a valid PDF file.' });
            }
        }
    };

    const handleUploadClick = () => {
        fileInputRef.current?.click();
    };

    const handleUploadSubmit = async () => {
        if (!file) return;

        setIsUploading(true);
        setUploadStatus({ type: '', msg: '' });

        const formData = new FormData();
        formData.append('file', file);

        try {
            const response = await fetch(`${API_URL}/api/upload`, {
                method: 'POST',
                body: formData,
            });

            const data = await response.json();

            if (response.ok) {
                setUploadStatus({ type: 'success', msg: data.message || 'File uploaded successfully!' });
                setHasDocument(true);
            } else {
                setUploadStatus({ type: 'error', msg: data.detail || 'Failed to upload file.' });
            }
        } catch (error) {
            setUploadStatus({ type: 'error', msg: 'Error connecting to the server.' });
        } finally {
            setIsUploading(false);
        }
    };

    const handleClear = async () => {
        try {
            await fetch(`${API_URL}/api/clear`, { method: 'DELETE' });
            setFile(null);
            setHasDocument(false);
            setUploadStatus({ type: 'success', msg: 'Document cleared successfully!' });
            setMessages([{ role: 'bot', text: 'Hello! Please upload a PDF to start asking questions.' }]);
            if (fileInputRef.current) fileInputRef.current.value = '';
            
            // Clear the success message after 3 seconds
            setTimeout(() => {
                setUploadStatus({ type: '', msg: '' });
            }, 3000);
        } catch (error) {
            console.error("Error clearing database", error);
            setUploadStatus({ type: 'error', msg: 'Failed to clear document.' });
        }
    };

    const handleSendMessage = async (e) => {
        e.preventDefault();
        if (!inputMessage.trim() || isTyping) return;

        const userMsg = inputMessage.trim();
        setInputMessage('');
        
        const requestHistory = messages
            .filter(m => m.text && !m.text.includes('Error:') && m.text.trim() !== '')
            .map(m => ({ role: m.role, text: m.text }));

        setMessages(prev => [...prev, { role: 'user', text: userMsg }]);
        setIsTyping(true);

        try {
            const response = await fetch(`${API_URL}/api/chat`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ message: userMsg, history: requestHistory }),
            });

            if (!response.ok) {
                const data = await response.json().catch(() => ({}));
                setMessages(prev => [...prev, { role: 'bot', text: `Error: ${data.detail || 'Failed to get response'}` }]);
                setIsTyping(false);
                return;
            }

            setMessages(prev => [...prev, { role: 'bot', text: '', sources: [] }]);
            
            const reader = response.body.getReader();
            const decoder = new TextDecoder("utf-8");
            let accumulatedText = "";
            let currentSources = [];

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;

                const chunk = decoder.decode(value, { stream: true });
                const lines = chunk.split('\n');

                for (const line of lines) {
                    if (line.startsWith('data: ')) {
                        try {
                            const data = JSON.parse(line.substring(6));
                            if (data.error) {
                                accumulatedText += " " + data.error;
                            } else if (data.chunk !== undefined) {
                                accumulatedText += data.chunk;
                            } else if (data.sources) {
                                currentSources = data.sources;
                            }

                            setMessages(prev => {
                                const newMessages = [...prev];
                                const lastIdx = newMessages.length - 1;
                                newMessages[lastIdx] = { 
                                    ...newMessages[lastIdx], 
                                    text: accumulatedText,
                                    sources: currentSources 
                                };
                                return newMessages;
                            });
                        } catch (e) {
                            console.error("Error parsing stream chunk", e);
                        }
                    }
                }
            }
        } catch (error) {
            setMessages(prev => [...prev, { role: 'bot', text: 'Error connecting to the server.' }]);
        } finally {
            setIsTyping(false);
        }
    };

    return (
        <div className="app-container">
            <header>
                <h1>DocuChat AI</h1>
                <p className="subtitle">Upload your PDF and get instant answers powered by Gemini</p>
            </header>

            <main className="main-content">
                {/* Sidebar for Upload */}
                <div className="sidebar">
                    <div className="upload-section">
                        <h2>Document Upload</h2>

                        <div
                            className={`upload-box ${isDragActive ? 'drag-active' : ''}`}
                            onDragEnter={handleDrag}
                            onDragLeave={handleDrag}
                            onDragOver={handleDrag}
                            onDrop={handleDrop}
                            onClick={handleUploadClick}
                        >
                            <input
                                ref={fileInputRef}
                                type="file"
                                accept=".pdf"
                                className="file-input"
                                onChange={handleFileChange}
                            />
                            {file ? (
                                <>
                                    <FileText className="upload-icon" size={48} />
                                    <p>{file.name}</p>
                                </>
                            ) : (
                                <>
                                    <UploadCloud className="upload-icon" size={48} />
                                    <p>Drag & drop your PDF here, or click to browse</p>
                                </>
                            )}
                        </div>

                        <button
                            className="btn"
                            onClick={handleUploadSubmit}
                            disabled={!file || isUploading}
                        >
                            {isUploading ? 'Uploading...' : 'Process Document'}
                        </button>

                        {uploadStatus.msg && (
                            <div className={`status-message ${uploadStatus.type === 'error' ? 'status-error' : ''}`}>
                                {uploadStatus.type === 'success' ? (
                                    <CheckCircle size={18} style={{ marginRight: '8px', verticalAlign: 'middle' }} />
                                ) : (
                                    <AlertCircle size={18} style={{ marginRight: '8px', verticalAlign: 'middle' }} />
                                )}
                                {uploadStatus.msg}
                            </div>
                        )}
                        
                        <button
                            className="btn"
                            onClick={handleClear}
                            disabled={!hasDocument}
                            style={{
                                marginTop: '12px',
                                backgroundColor: 'transparent',
                                border: hasDocument ? '1px solid #ef4444' : '1px solid #475569',
                                color: hasDocument ? '#ef4444' : '#475569'
                            }}
                        >
                            <Trash2 size={18} style={{ marginRight: '8px', verticalAlign: 'middle' }} />
                            Clear Document
                        </button>
                    </div>
                </div>

                {/* Chat Area */}
                <div className="chat-container">
                    <div className="chat-header">
                        <h2>Chat Session</h2>
                    </div>

                    <div className="messages-area">
                        {messages.length === 0 ? (
                            <div className="empty-state">
                                <Bot size={48} />
                                <p>No messages yet. Ask something about your uploaded PDF!</p>
                            </div>
                        ) : (
                            messages.map((msg, idx) => (
                                <div key={idx} className={`message-wrapper ${msg.role}`}>
                                    <div className="message-content-wrapper">
                                        <div className={`message ${msg.role}`}>
                                            {msg.text}
                                        </div>
                                        {msg.sources && msg.sources.length > 0 && (
                                            <div className="sources-container">
                                                <h4>Sources</h4>
                                                <div className="sources-list">
                                                    {msg.sources.map((src, i) => (
                                                        <div key={i} className="source-item">
                                                            <span className="source-page">Page {src.page}</span>
                                                            <p className="source-text">"{src.text.length > 200 ? src.text.substring(0, 200) + '...' : src.text}"</p>
                                                        </div>
                                                    ))}
                                                </div>
                                            </div>
                                        )}
                                    </div>
                                </div>
                            ))
                        )}

                        {isTyping && (
                            <div className="message-wrapper py-2">
                                <div className="typing-indicator">
                                    <div className="dot"></div>
                                    <div className="dot"></div>
                                    <div className="dot"></div>
                                </div>
                            </div>
                        )}
                    </div>

                    <form className="input-area" onSubmit={handleSendMessage}>
                        <div className="input-wrapper">
                            <input
                                type="text"
                                placeholder="Ask about the document..."
                                value={inputMessage}
                                onChange={(e) => setInputMessage(e.target.value)}
                                autoFocus
                            />
                            <button
                                type="submit"
                                className="send-btn"
                                disabled={!inputMessage.trim() || isTyping}
                            >
                                <Send size={20} />
                            </button>
                        </div>
                    </form>
                </div>
            </main>
        </div>
    );
}
