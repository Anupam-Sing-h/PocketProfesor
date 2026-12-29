"use client";

import { useState, useEffect, useRef } from "react";
import { synthetic } from "@/lib/profile";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Search, Library as LibraryIcon, Youtube, FileText, Trash2 } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { PageLoading } from "@/components/ui/page-loading";
import { toast } from "sonner";
import { api, type LibraryCursor, type LibraryPage as LibraryPageData } from "@/lib/api";
import type { ContentSummary } from "@/types";

const firstPage = [null];
const sourceTabs = ["all", "youtube", "pdf"];

export default function LibraryPage() {
    const router = useRouter();

    const [searchQuery, setSearchQuery] = useState("");
    const [debouncedQuery, setDebouncedQuery] = useState("");
    const [activeTab, setActiveTab] = useState("all");

    const [contentToDelete, setContentToDelete] = useState<ContentSummary | null>(null);
    const deleteTrigger = useRef<HTMLButtonElement | null>(null);
    const libraryHeading = useRef<HTMLHeadingElement | null>(null);
    const [isDeleting, setIsDeleting] = useState(false);

    const [pagination, setPagination] = useState<{ filter: string; cursors: (LibraryCursor | null)[] }>();
    const [result, setResult] = useState<{ key: string; page?: LibraryPageData; unavailable: boolean }>();
    const [revision, setRevision] = useState(0);
    const sourceType = activeTab === "pdf" || activeTab === "youtube" ? activeTab : undefined;
    const filter = JSON.stringify([debouncedQuery, sourceType]);
    const cursors = pagination?.filter === filter ? pagination.cursors : firstPage;
    const cursor = cursors[cursors.length - 1];
    const key = JSON.stringify([filter, cursor, revision]);
    const current = result?.key === key ? result : undefined;
    const page = current?.page;
    const unavailable = current?.unavailable;

    useEffect(() => {
        const controller = new AbortController();
        let timer: ReturnType<typeof setTimeout>;
        async function refresh() {
            try {
                const response = await api.getLibraryPage({
                    search: debouncedQuery, sourceType, cursor, signal: controller.signal,
                });
                if (controller.signal.aborted) return;
                if (cursor && response.contents.length === 0) {
                    setPagination(previous => previous?.filter === filter && previous.cursors.at(-1) === cursor
                        ? { filter, cursors: previous.cursors.slice(0, -1) }
                        : previous);
                    return;
                }
                setResult({ key, page: response, unavailable: false });
                if (!response.contents.some(c => c.status === "processing")) return;
            } catch {
                if (controller.signal.aborted) return;
                setResult(previous => ({ key, page: previous?.key === key ? previous.page : undefined, unavailable: true }));
            }
            timer = setTimeout(refresh, 5000);
        }
        void refresh();
        return () => {
            controller.abort();
            clearTimeout(timer);
        };
    }, [cursor, debouncedQuery, filter, key, sourceType]);

    useEffect(() => {
        const search = searchQuery.trim();
        if (search === debouncedQuery) return;
        const timer = setTimeout(() => {
            setDebouncedQuery(search);
            setPagination(undefined);
        }, 300);
        return () => clearTimeout(timer);
    }, [searchQuery, debouncedQuery]);

    const handleDelete = async () => {
        if (!contentToDelete) return;

        setIsDeleting(true);
        try {
            await api.deleteContent(contentToDelete.id);
            setRevision(value => value + 1);
            toast.success("Content deleted successfully");
        } catch (error) {
            toast.error("Failed to delete content", { description: error instanceof Error ? error.message : "Unknown error" });
        } finally {
            setIsDeleting(false);
            setContentToDelete(null);
        }
    };

    return (
        <Tabs value={activeTab} onValueChange={value => {
            setActiveTab(value);
            setPagination(undefined);
        }} className="mx-auto block max-w-6xl space-y-8 pb-12 pt-6 px-4 md:px-6">
            <div className="flex flex-col md:flex-row gap-4 items-start md:items-center justify-between">
                <div>
                    <h1 ref={libraryHeading} tabIndex={-1} className="text-3xl font-bold tracking-tight">Content Library</h1>
                    <p className="text-muted-foreground mt-1 text-sm">Manage and review your processed materials</p>
                </div>
            </div>

            <div className="flex flex-col lg:flex-row gap-4 justify-between items-center bg-card p-4 rounded-xl border shadow-sm">
                <TabsList aria-label="Filter by source type" className="grid w-full grid-cols-3 lg:w-auto lg:flex">
                    <TabsTrigger value="all">All Content</TabsTrigger>
                    <TabsTrigger value="youtube" className="flex gap-2">
                        <Youtube aria-hidden="true" className="h-4 w-4" />
                        <span className="sr-only sm:not-sr-only">YouTube</span>
                    </TabsTrigger>
                    <TabsTrigger value="pdf" className="flex gap-2">
                        <FileText aria-hidden="true" className="h-4 w-4" />
                        <span className="sr-only sm:not-sr-only">PDF</span>
                    </TabsTrigger>
                </TabsList>

                <div className="relative w-full lg:w-72">
                    <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
                    <Input
                        placeholder="Search content..."
                        aria-label="Search content"
                        maxLength={160}
                        className="pl-9 bg-background/50 focus:bg-background transition-colors"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                    />
                </div>
            </div>

            {sourceTabs.filter(value => value !== activeTab).map(value => <TabsContent key={value} value={value} />)}
            <TabsContent value={activeTab} className="space-y-8 rounded-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
                {unavailable && <p role="status">Library updates unavailable. Retrying...</p>}
                {!page ? (
                    <PageLoading count={6} />
                ) : page.contents.length === 0 && !debouncedQuery && !sourceType ? (
                    <div className="flex flex-col items-center justify-center py-24 text-center border-2 border-dashed rounded-xl glass mt-8">
                        <div className="flex h-20 w-20 items-center justify-center rounded-3xl bg-primary/10 mb-6 text-primary">
                            <LibraryIcon className="h-10 w-10" />
                        </div>
                        <h2 className="text-2xl font-semibold mb-2">Your library is empty</h2>
                        <p className="text-muted-foreground max-w-md mb-6">
                            Upload a YouTube video or PDF from the Home page to start building
                            your study materials.
                        </p>
                        <Button onClick={() => router.push('/')} size="lg">Upload Your First Content</Button>
                    </div>
                ) : page.contents.length === 0 ? (
                    <div className="flex flex-col items-center justify-center py-24 text-center">
                        <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-muted mb-4">
                            <Search className="h-8 w-8 text-muted-foreground" />
                        </div>
                        <h2 className="text-xl font-semibold">No results found</h2>
                        <p className="mt-2 text-muted-foreground">Try adjusting your search query or filters.</p>
                    </div>
                ) : (
                    <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3 mt-8">
                        {page.contents.map((content) => (
                            <Card
                                key={content.id}
                                className="glass group relative flex flex-col overflow-hidden transition-all duration-300 hover:glow-border hover:shadow-lg hover:-translate-y-1"
                            >
                                <div className="pointer-events-none absolute inset-0 bg-gradient-to-br from-primary/5 to-transparent opacity-0 transition-opacity group-hover:opacity-100" />
                                <Link
                                    href={`/study/${content.id}`}
                                    aria-labelledby={`library-lesson-${content.id}`}
                                    className="relative flex flex-1 flex-col rounded-xl p-5 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring"
                                >
                                    <div className="mb-4 flex items-center justify-between pr-9">
                                        <div className={`flex h-12 w-12 items-center justify-center rounded-xl shadow-inner ${content.source_type === 'youtube' ? 'bg-red-500/10 text-red-500' : 'bg-blue-500/10 text-blue-500'}`}>
                                            {content.source_type === 'youtube' ? <Youtube className="h-6 w-6" /> : <FileText className="h-6 w-6" />}
                                        </div>
                                        <div className="flex flex-col items-end gap-1">
                                            <Badge variant="outline" className={`font-medium capitalize ${content.status === 'ready' ? 'text-green-700 dark:text-green-300 border-green-500/30 bg-green-500/5' : content.status === 'processing' ? 'text-amber-800 dark:text-amber-300 border-yellow-500/30 bg-yellow-500/5' : 'text-red-700 dark:text-red-300 border-red-500/30 bg-red-500/5'}`}>
                                                {content.status}
                                            </Badge>
                                            <span className="text-xs text-muted-foreground font-medium">
                                                {new Date(content.created_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })}
                                            </span>
                                        </div>
                                    </div>

                                    <h3 id={`library-lesson-${content.id}`} className="font-semibold text-lg leading-tight mb-2 line-clamp-2 text-foreground group-hover:text-primary transition-colors">
                                        {content.title}
                                    </h3>

                                    {!synthetic && content.source_type === 'youtube' && content.thumbnail_url && (
                                        <div className="mt-auto pt-4 relative">
                                            <div className="aspect-video w-full overflow-hidden rounded-lg bg-muted relative">
                                                {/* Using standard img to avoid next/image domain config issues */}
                                                <Image
                                                    src={content.thumbnail_url}
                                                    alt={content.title}
                                                    fill
                                                    className="object-cover transition-transform duration-500 group-hover:scale-105"
                                                    unoptimized
                                                />
                                                <div className="absolute top-2 left-2">
                                                    <Badge variant="secondary" className="bg-black/60 text-white hover:bg-black/60 backdrop-blur-md border-0 uppercase text-[10px]">
                                                        YouTube
                                                    </Badge>
                                                </div>
                                                {content.duration && (
                                                    <div className="absolute bottom-2 right-2">
                                                        <Badge variant="secondary" className="bg-black/60 text-white hover:bg-black/60 backdrop-blur-md border-0 text-[10px]">
                                                            {content.duration}
                                                        </Badge>
                                                    </div>
                                                )}
                                            </div>
                                        </div>
                                    )}
                                    {content.source_type === 'pdf' && (
                                        <div className="mt-auto pt-4">
                                            <div className="h-32 w-full overflow-hidden rounded-lg bg-muted text-muted-foreground flex flex-col gap-2 items-center justify-center relative border border-dashed hover:bg-muted/50 transition-colors">
                                                <FileText className="h-8 w-8 opacity-50" />
                                                <span className="text-xs font-medium">PDF Document</span>
                                                {content.page_count && (
                                                    <div className="absolute bottom-2 right-2">
                                                        <Badge variant="secondary" className="bg-background/80 text-foreground backdrop-blur-md text-[10px]">
                                                            {content.page_count} Pages
                                                        </Badge>
                                                    </div>
                                                )}
                                            </div>
                                        </div>
                                    )}
                                </Link>
                                <Button
                                    variant="destructive"
                                    size="icon"
                                    className="absolute right-3 top-3 z-10 h-8 w-8 rounded-full bg-destructive/80 shadow-md backdrop-blur-md hover:bg-destructive focus-visible:ring-2 md:opacity-0 md:transition-opacity md:group-hover:opacity-100 md:group-focus-within:opacity-100"
                                    aria-label={`Delete ${content.title}`}
                                    onClick={(event) => {
                                        deleteTrigger.current = event.currentTarget;
                                        setContentToDelete(content);
                                    }}
                                >
                                    <Trash2 aria-hidden="true" className="h-4 w-4" />
                                </Button>
                            </Card>
                        ))}
                    </div>
                )}

                {(cursors.length > 1 || page?.next_cursor) && (
                    <nav aria-label="Library pagination" className="flex items-center justify-between gap-3">
                        <Button variant="outline" disabled={cursors.length === 1} onClick={() => {
                            setPagination({ filter, cursors: cursors.slice(0, -1) });
                        }}>Previous page</Button>
                        <span role="status">Page {cursors.length}</span>
                        <Button variant="outline" disabled={!page?.next_cursor} onClick={() => {
                            if (page?.next_cursor) setPagination({ filter, cursors: [...cursors, page.next_cursor] });
                        }}>Next page</Button>
                    </nav>
                )}

            </TabsContent>

            {/* Delete Confirmation Dialog */}
            <Dialog open={!!contentToDelete} onOpenChange={(open) => !open && setContentToDelete(null)}>
                <DialogContent className="sm:max-w-md" onCloseAutoFocus={(event) => {
                    event.preventDefault();
                    (deleteTrigger.current?.isConnected ? deleteTrigger.current : libraryHeading.current)?.focus();
                    deleteTrigger.current = null;
                }}>
                    <DialogHeader>
                        <DialogTitle>Delete Content</DialogTitle>
                        <DialogDescription>
                            Are you sure you want to delete &quot;{contentToDelete?.title}&quot;? This action cannot be undone and will remove all generated flashcards, quizzes, and chat history.
                        </DialogDescription>
                    </DialogHeader>
                    <DialogFooter className="sm:justify-end gap-2 mt-4 mt:0">
                        <Button
                            type="button"
                            variant="outline"
                            onClick={() => setContentToDelete(null)}
                            disabled={isDeleting}
                        >
                            Cancel
                        </Button>
                        <Button
                            type="button"
                            variant="destructive"
                            onClick={handleDelete}
                            disabled={isDeleting}
                        >
                            {isDeleting ? "Deleting..." : "Delete Permanently"}
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </Tabs>
    );
}
