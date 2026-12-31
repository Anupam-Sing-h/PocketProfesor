"use client";

import { type FormEvent, useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { synthetic } from "@/lib/profile";
import Image from "next/image";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { BookOpen, BrainCircuit, MessageSquare, Youtube, FileText, ChevronRight, Play, AlertCircle } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { PageLoading } from "@/components/ui/page-loading";
import { useGeneration } from "@/hooks/use-generation";
import { api } from "@/lib/api";
import { useContentStatus } from "@/hooks/use-content-status";
import { subscribeToSession } from "@/lib/session";
import { materialTitles } from "@/lib/study-material";

export default function StudyDashboardPage() {
    const contentId = useParams<{id: string}>().id;
    return <Dashboard key={contentId} contentId={contentId} />;
}

function ResumePdf({ contentId, onResumed }: { contentId: string; onResumed: () => void }) {
    const canResume = useSyncExternalStore(subscribeToSession, () => api.canResumePdf(contentId), () => false);
    const fileInput = useId();
    const [file, setFile] = useState<File | null>(null);
    const [pending, setPending] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const sending = useRef(false);

    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (!file || sending.current) return;
        const form = event.currentTarget;
        sending.current = true;
        setPending(true);
        setError(null);
        try {
            await api.resumePdf(contentId, file);
            form.reset();
            setFile(null);
            onResumed();
        } catch (failure) {
            setError(failure instanceof Error ? failure.message : "PDF upload could not be resumed.");
        } finally {
            sending.current = false;
            setPending(false);
        }
    }

    if (!canResume) return null;
    return (
        <form className="flex flex-col items-start gap-3" onSubmit={submit}>
            <label htmlFor={fileInput}>Original PDF</label>
            <input id={fileInput} type="file" accept=".pdf,application/pdf" disabled={pending}
                onChange={event => setFile(event.target.files?.[0] ?? null)} />
            <Button type="submit" disabled={!file || pending}>
                {pending ? "Resuming upload…" : "Resume PDF upload"}
            </Button>
            {error && <p role="alert">{error}</p>}
        </form>
    );
}

function SourcePreview({ contentId, title }: { contentId: string; title: string }) {
    const [text, setText] = useState<string | null>(null);
    const [state, setState] = useState<"idle" | "loading" | "error">("idle");
    const heading = useRef<HTMLHeadingElement>(null);

    useEffect(() => {
        if (window.location.hash === "#lesson-source") heading.current?.focus();
    }, []);

    async function load() {
        setState("loading");
        try {
            setText((await api.getContentPreview(contentId)).text);
            setState("idle");
        } catch {
            setState("error");
        }
    }

    return (
        <div className="min-w-0 flex-1">
            <h3 id="lesson-source" ref={heading} tabIndex={-1} className="mb-2 scroll-mt-8 font-semibold">{title}</h3>
            {text === null ? (
                <>
                    <Button variant="outline" onClick={load} disabled={state === "loading"}>
                        {state === "loading" ? "Loading preview…" : state === "error" ? "Retry preview" : "Show preview"}
                    </Button>
                    {state === "error" && <p role="alert" className="mt-2 text-sm">Preview unavailable.</p>}
                </>
            ) : <p className="whitespace-pre-wrap text-sm leading-relaxed text-muted-foreground [overflow-wrap:anywhere]">
                {text || "No preview text is available."}
            </p>}
        </div>
    );
}

function Dashboard({ contentId }: { contentId: string }) {
    const router = useRouter();
    const { status, overview, refresh } = useContentStatus(contentId);
    const { pending: isGeneratingCards, run: handleGenerateFlashcards } = useGeneration(
        id => api.generateFlashcards(contentId, id),
        () => router.push(`/study/${contentId}/flashcards`)
    );
    const { pending: isGeneratingQuiz, run: handleGenerateQuiz } = useGeneration(
        id => api.generateQuiz(contentId, id),
        () => router.push(`/study/${contentId}/quiz`)
    );

    if (status === "missing") return (
        <div className="space-y-4">
            <p role="alert">Document not found.</p>
            <Button onClick={() => router.push("/library")}>Return to Library</Button>
        </div>
    );
    if (status === "unavailable") return <p role="status">Status temporarily unavailable. Retrying...</p>;
    const resume = overview?.content.source_type === "pdf" && <ResumePdf contentId={contentId} onResumed={refresh} />;
    if (status === "paused") return (
        <div className="space-y-4">
            <p role="status">Status checks paused. <Button onClick={refresh}>Check again</Button></p>
            {resume}
        </div>
    );
    if (!overview) return <PageLoading count={3} />;
    const { content, flashcard_count: flashcardCount, quiz_count: quizCount, chat_count: chatCount, progress } = overview;
    const hasFlashcards = flashcardCount > 0;
    const hasQuiz = quizCount > 0;
    if (status === "processing") return (
        <div className="space-y-4">
            <p role="status">{content.title} is currently being processed.</p>
            {resume}
        </div>
    );

    if (status === 'error') {
        return (
            <div className="mx-auto max-w-2xl mt-12">
                <Card className="glass flex flex-col items-center justify-center p-12 text-center border-red-500/20">
                    <div className="h-16 w-16 rounded-full bg-red-500/10 flex items-center justify-center mb-6">
                        <AlertCircle className="h-8 w-8 text-red-500" />
                    </div>
                    <h2 className="text-2xl font-bold mb-2">Content Processing Failed</h2>
                    <p className="text-muted-foreground mb-6">The server reported a processing error for this item.</p>
                    <div className="flex gap-4">
                        <Button variant="outline" onClick={() => router.push('/library')}>
                            Return to Library
                        </Button>
                    </div>
                    {resume && <div className="mt-6">{resume}</div>}
                </Card>
            </div>
        );
    }

    return (
        <div className="mx-auto max-w-5xl space-y-8 pb-12 pt-6 px-4 md:px-0">
            {/* Context Header */}
            <div className="space-y-4">
                <div className="flex items-center gap-3 mb-2">
                    <Badge variant="outline" className={`font-medium capitalize ${content.source_type === 'youtube' ? 'text-red-700 dark:text-red-300 border-red-500/30 bg-red-500/5' : 'text-blue-700 dark:text-blue-300 border-blue-500/30 bg-blue-500/5'}`}>
                        {content.source_type === 'youtube' ? <Youtube className="w-3 h-3 mr-1 inline" /> : <FileText className="w-3 h-3 mr-1 inline" />}
                        {content.source_type}
                    </Badge>
                    <Badge variant="outline" className="font-medium capitalize text-green-800 dark:text-green-300 border-green-500/30 bg-green-500/5">
                        {status}
                    </Badge>
                    <span className="text-sm text-muted-foreground">{new Date(content.created_at).toLocaleDateString()}</span>
                </div>

                <h1 className="text-3xl md:text-4xl font-bold tracking-tight text-foreground">{content.title}</h1>


                <Card className="glass overflow-hidden bg-muted/10 border-muted">
                    <CardContent className="p-4 relative">
                        {content.source_type === 'youtube' && (
                            <div className="flex flex-col md:flex-row gap-6 items-start">
                                {!synthetic && content.thumbnail_url && (
                                    <div className="relative w-full md:w-1/3 aspect-video rounded-lg overflow-hidden shrink-0 bg-muted">
                                        <Image src={content.thumbnail_url} alt="Thumbnail" fill className="object-cover" unoptimized />
                                    </div>
                                )}
                                <SourcePreview contentId={contentId} title="Transcript Preview" />
                            </div>
                        )}
                        {content.source_type === 'pdf' && (
                            <div className="flex flex-col md:flex-row gap-6 items-start">
                                <div className="w-full md:w-1/4 h-32 rounded-lg bg-muted flex flex-col gap-2 items-center justify-center border border-dashed shrink-0">
                                    <FileText className="h-8 w-8 text-muted-foreground/50" />
                                    {content.page_count && <span className="text-xs text-muted-foreground">{content.page_count} Pages</span>}
                                </div>
                                <SourcePreview contentId={contentId} title="Document Preview" />
                            </div>
                        )}
                    </CardContent>
                </Card>
            </div>

            <Separator className="opacity-50" />

            <section className="space-y-4">
                <h2 className="text-xl font-bold tracking-tight">Study Progress</h2>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                    <Card className="glass p-6">
                        <h3>Flashcards</h3>
                        <p>{flashcardCount} cards in deck</p>
                    </Card>
                    <Card className="glass p-6">
                        <h3>Quiz</h3>
                        <p>{progress.quiz_attempts
                            ? `Best score ${progress.quiz_score}% across ${progress.quiz_attempts} attempt${progress.quiz_attempts === 1 ? "" : "s"}`
                            : "No saved attempts"}</p>
                    </Card>
                    <Card className="glass p-6">
                        <h3>Chat AI</h3>
                        <p>{chatCount} saved questions</p>
                    </Card>
                </div>
            </section>

            <Separator className="opacity-50" />

            {/* Action Cards */}
            <section className="space-y-4 pt-2">
                <h2 className="text-xl font-bold tracking-tight">Activities</h2>
                <div className="flex flex-wrap gap-2">
                    {Object.entries(materialTitles).map(([kind, label]) => <Button asChild key={kind} variant="outline" className="min-h-11">
                        <Link href={`/study/${contentId}/materials/${kind}`}>{label}</Link>
                    </Button>)}
                </div>
                <div className="grid gap-6 md:grid-cols-3">
                    <Card
                        className="glass group cursor-pointer transition-all duration-300 hover:glow-border hover:shadow-lg hover:-translate-y-1 overflow-hidden"
                        onClick={() => hasFlashcards ? router.push(`/study/${contentId}/flashcards`) : null}
                    >
                        <div className="absolute inset-0 bg-blue-500/5 opacity-0 transition-opacity group-hover:opacity-100" />
                        <CardHeader className="relative">
                            <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-xl bg-blue-500/10 text-blue-500 transition-transform group-hover:scale-110">
                                <BookOpen className="h-7 w-7" />
                            </div>
                            <CardTitle className="flex items-center justify-between">
                                Flashcards
                                {hasFlashcards && <Badge variant="secondary" className="bg-blue-500/10 text-blue-700 dark:text-blue-300">{flashcardCount} cards</Badge>}
                            </CardTitle>
                            <CardDescription className="pt-2 text-sm leading-relaxed">
                                Review extracted key concepts, terms, and facts with interactive flip cards.
                            </CardDescription>
                        </CardHeader>
                        <div className="p-6 pt-0 relative mt-auto">
                            {hasFlashcards ? (
                                <Button className="w-full bg-blue-600 hover:bg-blue-700 text-white transition-colors">
                                    Start Flashcards <Play className="w-4 h-4 ml-2 fill-current" />
                                </Button>
                            ) : (
                                <Button
                                    variant="outline"
                                    className="w-full border-blue-500/30 text-blue-700 hover:bg-blue-500/10 dark:text-blue-300"
                                    onClick={handleGenerateFlashcards}
                                    disabled={isGeneratingCards}
                                >
                                    {isGeneratingCards ? "Generating..." : "Generate Flashcards"}
                                </Button>
                            )}
                        </div>
                    </Card>

                    <Card
                        className="glass group cursor-pointer transition-all duration-300 hover:glow-border hover:shadow-lg hover:-translate-y-1 overflow-hidden"
                        onClick={() => hasQuiz ? router.push(`/study/${contentId}/quiz`) : null}
                    >
                        <div className="absolute inset-0 bg-green-500/5 opacity-0 transition-opacity group-hover:opacity-100" />
                        <CardHeader className="relative">
                            <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-xl bg-green-500/10 text-green-500 transition-transform group-hover:scale-110">
                                <BrainCircuit className="h-7 w-7" />
                            </div>
                            <CardTitle className="flex items-center justify-between">
                                Quiz
                                {hasQuiz && <Badge variant="secondary" className="bg-green-500/10 text-green-800 dark:text-green-300">{quizCount} Qs</Badge>}
                            </CardTitle>
                            <CardDescription className="pt-2 text-sm leading-relaxed">
                                Test your knowledge and comprehension with generated multiple-choice questions.
                            </CardDescription>
                        </CardHeader>
                        <div className="p-6 pt-0 relative mt-auto">
                            {hasQuiz ? (
                                <Button className="w-full bg-green-700 hover:bg-green-800 text-white transition-colors">
                                    Take Quiz <Play className="w-4 h-4 ml-2 fill-current" />
                                </Button>
                            ) : (
                                <Button
                                    variant="outline"
                                    className="w-full border-green-500/30 text-green-800 hover:bg-green-500/10 dark:text-green-300"
                                    onClick={handleGenerateQuiz}
                                    disabled={isGeneratingQuiz}
                                >
                                    {isGeneratingQuiz ? "Generating..." : "Generate Quiz"}
                                </Button>
                            )}
                        </div>
                    </Card>

                    <Card
                        className="glass group cursor-pointer transition-all duration-300 hover:glow-border hover:shadow-lg hover:-translate-y-1 overflow-hidden"
                        onClick={() => router.push(`/study/${contentId}/chat`)}
                    >
                        <div className="absolute inset-0 bg-purple-500/5 opacity-0 transition-opacity group-hover:opacity-100" />
                        <CardHeader className="relative">
                            <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-xl bg-purple-500/10 text-purple-500 transition-transform group-hover:scale-110">
                                <MessageSquare className="h-7 w-7" />
                            </div>
                            <CardTitle className="flex items-center justify-between">
                                Chat Assistant
                                <Badge variant="secondary" className="bg-purple-500/10 text-purple-700 dark:text-purple-300">Ready</Badge>
                            </CardTitle>
                            <CardDescription className="pt-2 text-sm leading-relaxed">
                                Ask questions and dive deeper into the specific material with an AI tutor.
                            </CardDescription>
                        </CardHeader>
                        <div className="p-6 pt-0 relative mt-auto flex items-end min-h-[50px]">
                            <Button className="w-full bg-purple-600 hover:bg-purple-700 text-white transition-colors">
                                Open Chat <ChevronRight className="w-4 h-4 ml-2" />
                            </Button>
                        </div>
                    </Card>
                </div>
            </section>
        </div>
    );
}
