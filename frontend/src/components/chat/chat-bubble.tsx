"use client";

import { User, Sparkles } from "lucide-react";
import ReactMarkdown from "react-markdown";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";
import type { ChatMessage } from "@/types";
import { SourcePassage } from "./source-passage";

interface ChatBubbleProps {
    message: ChatMessage;
    contentId?: string;
}

export function ChatBubble({ message, contentId }: ChatBubbleProps) {
    const isUser = message.role === "user";

    return (
        <div className={cn("flex w-full gap-2 sm:gap-4 chat-message-enter", isUser ? "justify-end" : "justify-start")}>
            {!isUser && (
                <Avatar aria-hidden className="h-8 w-8 shrink-0 border-primary/20 bg-primary/10">
                    <AvatarFallback className="bg-transparent text-primary">
                        <Sparkles className="h-4 w-4" />
                    </AvatarFallback>
                </Avatar>
            )}

            <div className={cn(
                "flex min-w-0 flex-col gap-2 md:max-w-[75%]",
                isUser ? "items-end" : "items-start"
            )}>
                <div
                    className={cn(
                        "min-w-0 max-w-full px-3 sm:px-4 py-3 rounded-2xl shadow-sm [overflow-wrap:anywhere]",
                        isUser
                            ? "bg-primary text-primary-foreground rounded-tr-sm"
                            : "bg-card border border-primary/10 rounded-tl-sm text-card-foreground"
                    )}
                >
                    <span className="sr-only">{isUser ? "You" : "Assistant"}</span>
                    <div className="prose prose-sm dark:prose-invert max-w-none [&_p]:text-inherit
                        prose-p:leading-relaxed prose-pre:bg-muted prose-pre:border prose-pre:overflow-x-auto
                        [&_a]:text-inherit [&_a]:underline">
                        <ReactMarkdown components={{ img: ({ alt }) => alt ? <span>{alt}</span> : null }}>
                            {message.message}
                        </ReactMarkdown>
                    </div>
                </div>

                {/* Sources / Citations for AI */}
                {!isUser && message.sources && message.sources.length > 0 && (
                    <details className="max-w-full rounded-lg border px-3 text-sm [overflow-wrap:anywhere]">
                        <summary className="min-h-11 py-3 cursor-pointer focus-visible:outline-2 focus-visible:outline-ring">
                            Sources ({message.sources.length})
                        </summary>
                        <ol className="list-decimal space-y-2 pb-3 pl-4 text-muted-foreground">
                            {message.sources.map((source, idx) => {
                                if (typeof source === "string") return <li key={idx}>{source}</li>;
                                const index = source.chunk_index;
                                return (
                                    <li key={idx}>
                                        {source.text_preview || `Source ${idx + 1}`}
                                        {contentId && typeof index === "number" && Number.isInteger(index) && index >= 0 && (
                                            <SourcePassage key={`${contentId}:${index}`} contentId={contentId} index={index} sourceNumber={idx + 1} />
                                        )}
                                    </li>
                                );
                            })}
                        </ol>
                    </details>
                )}
            </div>

            {isUser && (
                <Avatar aria-hidden className="h-8 w-8 shrink-0 bg-primary text-primary-foreground">
                    <AvatarFallback className="bg-primary text-primary-foreground">
                        <User className="h-4 w-4" />
                    </AvatarFallback>
                </Avatar>
            )}
        </div>
    );
}
