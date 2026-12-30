"use client";

import { useState, useRef, useEffect, FormEvent } from "react";
import { useParams, useRouter } from "next/navigation";
import { Send, History, Trash2, ArrowLeft, Bot } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sheet, SheetClose, SheetContent, SheetHeader, SheetTitle, SheetTrigger, SheetDescription } from "@/components/ui/sheet";
import { Badge } from "@/components/ui/badge";
import { ChatBubble } from "@/components/chat/chat-bubble";
import { TypingIndicator } from "@/components/chat/typing-indicator";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import type { ChatMessage, ContentSummary } from "@/types";

export default function ChatPage() {
    const params = useParams();
    const contentId = params.id as string;
    return <Conversation key={contentId} contentId={contentId} />;
}

const CHAT_MAX_CHARACTERS = 4000;

function Conversation({ contentId }: { contentId: string }) {
    const router = useRouter();

    const [content, setContent] = useState<ContentSummary | null>(null);
    const [allMessages, setAllMessages] = useState<ChatMessage[]>([]);
    const [messages, setMessages] = useState<ChatMessage[]>([]);

    const [inputValue, setInputValue] = useState("");
    const [isStreaming, setIsStreaming] = useState(false);
    const [streamingText, setStreamingText] = useState("");
    const [failure, setFailure] = useState<{ turn: ChatMessage; reason: string } | null>(null);
    const [loadingHistory, setLoadingHistory] = useState(true);
    const [historyFailed, setHistoryFailed] = useState(false);
    const [historyLoad, setHistoryLoad] = useState(0);
    const [historyOpen, setHistoryOpen] = useState(false);
    const [sessionId, setSessionId] = useState<string>("");

    const transcript = useRef<HTMLDivElement>(null);
    const composer = useRef<HTMLInputElement>(null);
    const followReply = useRef(true);
    const sending = useRef(false);
    const retry = useRef<HTMLButtonElement>(null);
    const restoreFocus = useRef(false);

    useEffect(() => {
        let active = true;
        api.getContentSummary(contentId).then(data => {
            if (active) setContent(data);
        }).catch(() => {
            if (active) toast.error("Document details are unavailable.");
        });
        return () => { active = false; };
    }, [contentId]);

    useEffect(() => {
        let active = true;
        api.getChatHistory(contentId).then(({ messages }) => {
            if (!active) return;
            followReply.current = true;
            setAllMessages(messages);
            const latest = messages.at(-1)?.session_id ?? crypto.randomUUID();
            setSessionId(latest);
            setMessages(messages.filter(msg => msg.session_id === latest));
        }).catch(() => {
            if (!active) return;
            setHistoryFailed(true);
        }).finally(() => {
            if (active) setLoadingHistory(false);
        });
        return () => { active = false; };
    }, [contentId, historyLoad]);

    const sessions = (() => {
        const map = new Map<string, { id: string, preview: string, date: string, count: number }>();
        allMessages.forEach(msg => {
            if (!msg.session_id) return;
            if (!map.has(msg.session_id)) {
                map.set(msg.session_id, {
                    id: msg.session_id,
                    preview: msg.role === 'user' ? msg.message : 'Chat Session',
                    date: msg.created_at,
                    count: 1
                });
            } else {
                const data = map.get(msg.session_id)!;
                data.count++;
                if (msg.role === 'user' && data.preview === 'Chat Session') {
                    data.preview = msg.message;
                }
            }
        });
        return Array.from(map.values()).sort((a, b) => new Date(b.date).getTime() - new Date(a.date).getTime());
    })();

    useEffect(() => {
        const element = transcript.current;
        if (followReply.current && element) element.scrollTop = element.scrollHeight;
    }, [messages, streamingText, isStreaming, failure]);

    useEffect(() => {
        if (isStreaming || !restoreFocus.current) return;
        restoreFocus.current = false;
        if (document.activeElement !== document.body && document.activeElement !== composer.current) return;
        if (failure) retry.current?.focus();
        else composer.current?.focus({ preventScroll: true });
    }, [failure, isStreaming]);

    const handleSendMessage = async (e: FormEvent) => {
        e.preventDefault();
        if (!userMessage || messageTooLong || sending.current || loadingHistory || historyFailed || failure) return;
        setInputValue("");

        const newMsg: ChatMessage = {
            id: crypto.randomUUID(),
            role: "user",
            message: userMessage,
            created_at: new Date().toISOString(),
            session_id: sessionId
        };

        await send(newMsg);
    };

    const send = async (turn: ChatMessage) => {
        if (sending.current || loadingHistory || historyFailed) return;
        sending.current = true;
        followReply.current = true;
        restoreFocus.current = document.activeElement === retry.current ||
            Boolean(composer.current?.form?.contains(document.activeElement));
        const conversationId = turn.session_id ?? sessionId;
        setFailure(null);
        setMessages(prev => [...prev, turn]);
        setIsStreaming(true);
        setStreamingText("");

        try {
            let fullText = "";
            let sources: ChatMessage["sources"] = [];
            for await (const event of api.chat(contentId, turn.message, conversationId, turn.id)) {
                if (event.type === "chunk") {
                    fullText += event.content;
                    setStreamingText(fullText);
                } else {
                    sources = event.sources;
                }
            }

            const assistant: ChatMessage = {
                id: crypto.randomUUID(),
                role: "assistant",
                message: fullText,
                sources,
                created_at: new Date().toISOString(),
                session_id: conversationId
            };

            setMessages(prev => [...prev, assistant]);
            setAllMessages(prev => [...prev, turn, assistant]);
        } catch (error) {
            setMessages(prev => prev.filter(msg => msg.id !== turn.id));
            if (error instanceof ApiError && error.code === "chat_too_long") {
                setInputValue(turn.message);
            } else {
                setFailure({ turn, reason: error instanceof Error ? error.message : "Connection failed." });
            }
        } finally {
            sending.current = false;
            setStreamingText("");
            setIsStreaming(false);
        }
    };

    const clearHistory = async () => {
        setLoadingHistory(true);
        try {
            await api.clearChatHistory(contentId);
            setAllMessages([]);
            setFailure(null);
            setMessages([]);
            setSessionId(crypto.randomUUID());
            toast.success("Chat history cleared");
        } catch (error) {
            toast.error("Failed to clear history", { description: error instanceof Error ? error.message : "Unknown error" });
        } finally {
            setLoadingHistory(false);
        }
    };

    const busy = isStreaming || loadingHistory;
    const canSend = !busy && !historyFailed && !failure;
    const userMessage = inputValue.trim();
    const messageTooLong = Array.from(userMessage).length > CHAT_MAX_CHARACTERS;

    return (
        <div className="flex flex-col h-[calc(100dvh-6.5rem)] min-h-80 max-w-5xl mx-auto w-full pt-2 pb-2 sm:p-4">
            {/* Header */}
            <div className="flex flex-wrap items-center justify-between gap-x-3 bg-card border rounded-t-2xl p-2 sm:p-4 shadow-sm z-10 glass">
                <div className="flex flex-1 basis-full sm:basis-0 min-w-0 items-center gap-2 sm:gap-4">
                    <Button variant="ghost" size="icon" aria-label="Back to study dashboard" onClick={() => router.push(`/study/${contentId}`)} className="size-11 shrink-0 group">
                        <ArrowLeft className="h-5 w-5 transition-transform group-hover:-translate-x-1" />
                    </Button>
                    <div className="overflow-hidden">
                        <h1 className="text-xl md:text-2xl font-bold tracking-tight truncate">
                            Chat: {content?.title || "Loading..."}
                        </h1>
                        <div className="flex items-center gap-2 mt-1">
                            <Badge variant="secondary" className="bg-primary/10 text-foreground text-[10px] uppercase font-medium">
                                AI Assistant
                            </Badge>
                            <span className="text-xs text-muted-foreground hidden md:inline">Ask anything about this document</span>
                        </div>
                    </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                    <Button variant="ghost" size="icon" disabled={busy || historyFailed || (!messages.length && !failure)} onClick={clearHistory} aria-label="Clear chat" className="size-11">
                        <Trash2 className="h-4 w-4 text-muted-foreground hover:text-destructive transition-colors" />
                    </Button>

                    <Sheet open={historyOpen} onOpenChange={setHistoryOpen}>
                        <SheetTrigger asChild>
                            <Button variant="outline" disabled={busy || historyFailed} className="min-h-11"
                                {...(!historyOpen && { "aria-controls": undefined })}>
                                <History className="h-4 w-4 mr-2" /> History
                            </Button>
                        </SheetTrigger>
                        <SheetContent className="w-full sm:max-w-md flex flex-col" showCloseButton={false}>
                            <SheetHeader className="pr-16">
                                <SheetTitle>Chat History</SheetTitle>
                                <SheetDescription>Previous sessions for this document.</SheetDescription>
                                <SheetClose asChild>
                                    <Button variant="outline" className="self-start min-h-11" onClick={() => { setSessionId(crypto.randomUUID()); setMessages([]); setFailure(null); }}>
                                        New Chat
                                    </Button>
                                </SheetClose>
                                <SheetClose asChild>
                                    <Button variant="ghost" className="absolute top-2 right-2 min-h-11">Close</Button>
                                </SheetClose>
                            </SheetHeader>
                            <div className="flex-1 min-h-0 overflow-y-auto space-y-4 p-4">
                                    {sessions.length === 0 ? (
                                        <p className="text-sm text-muted-foreground text-center py-4">No history yet.</p>
                                    ) : (
                                        sessions.map((sess) => (
                                            <SheetClose asChild key={sess.id}>
                                            <button
                                                type="button"
                                                aria-current={sessionId === sess.id ? "true" : undefined}
                                                onClick={() => {
                                                    setSessionId(sess.id);
                                                    followReply.current = true;
                                                    setFailure(null);
                                                    setMessages(allMessages.filter(m => m.session_id === sess.id));
                                                }}
                                                className={`w-full text-left p-4 rounded-xl border transition-all hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring ${sessionId === sess.id ? 'bg-muted border-primary/50' : 'bg-background'}`}
                                            >
                                                <div className="flex justify-between items-start mb-2">
                                                    <span className="text-xs font-medium text-muted-foreground">
                                                        {new Date(sess.date).toLocaleDateString()} {new Date(sess.date).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                                                    </span>
                                                    <Badge variant="outline" className="text-[10px]">{sess.count} msgs</Badge>
                                                </div>
                                                <p className="text-sm font-medium line-clamp-2 [overflow-wrap:anywhere]">
                                                    {sess.preview}
                                                </p>
                                            </button>
                                            </SheetClose>
                                        ))
                                    )}
                            </div>
                        </SheetContent>
                    </Sheet>
                </div>
            </div>

            {/* Chat Area */}
            <div
                ref={transcript}
                role="region"
                aria-label="Chat transcript"
                tabIndex={0}
                onScroll={event => {
                    const { scrollHeight, scrollTop, clientHeight } = event.currentTarget;
                    followReply.current = scrollHeight - scrollTop - clientHeight < 40;
                }}
                className="flex-1 min-h-0 bg-muted/20 border-x overflow-y-auto overscroll-contain focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring"
            >
                {loadingHistory && !isStreaming && <p role="status" className="p-4">Loading chat history…</p>}
                {historyFailed && (
                    <div className="space-y-2 p-4">
                        <p role="alert">Chat history is unavailable.</p>
                        <Button className="min-h-11" onClick={() => {
                            setHistoryFailed(false);
                            setLoadingHistory(true);
                            setHistoryLoad(value => value + 1);
                            composer.current?.focus({ preventScroll: true });
                        }}>Retry loading history</Button>
                    </div>
                )}
                {messages.length === 0 && !busy && !failure && !historyFailed && (
                    <div className="min-h-full flex flex-col items-center justify-center p-4 sm:p-8 text-center">
                        <div className="h-20 w-20 bg-primary/10 rounded-full flex items-center justify-center mb-6">
                            <Bot className="h-10 w-10 text-primary" />
                        </div>
                        <h3 className="text-2xl font-semibold mb-2">How can I help you?</h3>
                        <p className="text-muted-foreground max-w-sm mb-8">
                            I&apos;m an AI assistant with deep knowledge of <strong>{content?.title || "this content"}</strong>. Ask me anything to jump-start your learning.
                        </p>
                        <div className="flex flex-col gap-2 w-full max-w-md">
                            <Button variant="outline" className="justify-start text-left whitespace-normal h-auto min-h-11 py-3 px-4" onClick={() => {
                                setInputValue("Summarize the main points of this content.");
                                composer.current?.focus();
                            }}>
                                Summarize the main points of this content
                            </Button>
                            <Button variant="outline" className="justify-start text-left whitespace-normal h-auto min-h-11 py-3 px-4" onClick={() => {
                                setInputValue("What are the key definitions I should remember?");
                                composer.current?.focus();
                            }}>
                                What are the key definitions I should remember?
                            </Button>
                        </div>
                    </div>
                )}

                {(messages.length > 0 || isStreaming || failure) && (
                    <div className="flex flex-col gap-6 max-w-4xl mx-auto p-4 md:p-6 pb-4">
                        {messages.map((msg, idx) => (
                            <ChatBubble key={msg.id || idx} message={msg} contentId={contentId} />
                        ))}

                        {isStreaming && (
                            <div className="flex flex-col gap-2">
                                {streamingText ? (
                                    <ChatBubble
                                        message={{
                                            id: "streaming",
                                            role: "assistant",
                                            message: streamingText,
                                            created_at: new Date().toISOString()
                                        }}
                                    />
                                ) : (
                                    <div className="flex w-full justify-start">
                                        {/* Using the component directly to match structure */}
                                        <TypingIndicator />
                                    </div>
                                )}
                            </div>
                        )}
                        {failure && (
                            <div className="space-y-2">
                                <ChatBubble message={failure.turn} />
                                <p id="chat-reply-error" role="alert">Incomplete reply. {failure.reason}</p>
                                <Button ref={retry} aria-describedby="chat-reply-error" disabled={busy} className="min-h-11" onClick={() => send(failure.turn)}>Retry reply</Button>
                            </div>
                        )}
                    </div>
                )}
            </div>

            {/* Input Area */}
            <div className="bg-card border rounded-b-2xl p-2 sm:p-4 glass relative z-10">
                <p role="status" className="sr-only">
                    {isStreaming ? "Generating reply" : !failure && messages.at(-1)?.role === "assistant" ? "Reply ready" : ""}
                </p>
                <form onSubmit={handleSendMessage} className="max-w-4xl mx-auto flex items-end gap-2 sm:gap-3">
                    <div className="flex-1 min-w-0">
                        <Input
                            ref={composer}
                            aria-label="Message"
                            aria-describedby={messageTooLong ? "chat-message-length" : undefined}
                            aria-invalid={messageTooLong || undefined}
                            value={inputValue}
                            onChange={(e) => setInputValue(e.target.value)}
                            placeholder="Ask a question about this content..."
                            className="h-12 px-3 rounded-xl border-primary/20 bg-background/50 focus-visible:ring-primary/30 text-base"
                            readOnly={!canSend}
                        />
                    </div>
                    <Button
                        type="submit"
                        aria-label="Send message"
                        disabled={!userMessage || messageTooLong || !canSend}
                        size="icon"
                        className="h-12 w-12 rounded-xl shrink-0 transition-all hover:scale-105 active:scale-95 disabled:hover:scale-100 disabled:opacity-50"
                    >
                        <Send className="h-5 w-5" />
                    </Button>
                </form>
                {messageTooLong && <p id="chat-message-length" role="alert" className="mt-2 text-sm">Shorten your message to 4,000 characters or fewer.</p>}
                <div className="text-center mt-3 hidden md:block">
                    <span className="text-[10px] text-muted-foreground">AI can make mistakes. Verify important information with the original source.</span>
                </div>
            </div>
        </div>
    );
}
