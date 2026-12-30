"use client";

import { useState, useRef, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Upload, Youtube, FileText, CheckCircle2, XCircle, Loader2, CalendarClock } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, CardFooter } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { toast } from "sonner";
import { synthetic, pdfBytes, pdfMiB } from "@/lib/profile";
import { api, ApiError } from "@/lib/api";
import type { ContentSummary } from "@/types";

export default function HomePage() {
  const router = useRouter();

  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [isYoutubeValid, setIsYoutubeValid] = useState<boolean | null>(null);
  const [isProcessingYoutube, setIsProcessingYoutube] = useState(false);

  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [isProcessingPdf, setIsProcessingPdf] = useState(false);
  const [knownPdf, setKnownPdf] = useState<File | null>(null);
  const [pdfError, setPdfError] = useState<{ message: string; quota?: boolean } | null>(null);
  const submittingPdf = useRef(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [recentUploads, setRecentUploads] = useState<ContentSummary[] | null>(null);
  const [isLoadingUploads, setIsLoadingUploads] = useState(true);
  const [uploadsRevision, setUploadsRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void api.getContentSummaries({ limit: 3, signal: controller.signal }).then(response => {
      if (!controller.signal.aborted) setRecentUploads(response.contents);
    }).catch(() => {
      if (!controller.signal.aborted) setRecentUploads(null);
    }).finally(() => {
      if (!controller.signal.aborted) setIsLoadingUploads(false);
    });
    return () => controller.abort();
  }, [uploadsRevision]);

  useEffect(() => {
    if (!pdfFile) return;
    let active = true;
    void api.hasPdfUpload(pdfFile).then(known => {
      if (active) setKnownPdf(known ? pdfFile : null);
    }).catch(() => undefined);
    return () => { active = false; };
  }, [pdfFile]);

  const validateYoutubeUrl = (url: string) => {
    setYoutubeUrl(url);
    if (!url) {
      setIsYoutubeValid(null);
      return;
    }
    // Basic YouTube regex matching https://www.youtube.com/watch?v=... and https://youtu.be/...
    const regex = /^(https?:\/\/)?(www\.)?(youtube\.com|youtu\.?be)\/.+$/;
    setIsYoutubeValid(regex.test(url));
  };

  const handleProcessYoutube = async () => {
    if (!isYoutubeValid) return;

    setIsProcessingYoutube(true);

    try {
      const result = await api.processVideo(youtubeUrl);

      router.push(`/study/${result.content_id}`);
    } catch (error) {
      toast.error("Could not confirm video processing", { description: error instanceof Error ? error.message : "Unknown error" });
      setIsProcessingYoutube(false);
    }
  };

  const selectPdf = (file: File) => {
    if (file.type !== "application/pdf") {
      setPdfFile(null);
      setPdfError({ message: "Choose a PDF file." });
      return;
    }
    if (file.size > pdfBytes) {
      setPdfFile(null);
      setPdfError({ message: `Choose a PDF up to ${pdfMiB} MiB.` });
      return;
    }
    setPdfError(null);
    setPdfFile(file);
  };

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.currentTarget.files?.[0];
    if (file) selectPdf(file);
    event.currentTarget.value = "";
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const file = e.dataTransfer.files?.[0];
    if (!isProcessing && file) selectPdf(file);
  };

  const handleProcessPdf = async (copy = false) => {
    if (!pdfFile || submittingPdf.current) return;

    submittingPdf.current = true;
    setIsProcessingPdf(true);
    setPdfError(null);

    try {
      const result = await (copy ? api.processPdfCopy(pdfFile) : api.processPdf(pdfFile));

      router.push(`/study/${result.content_id}`);
    } catch (error) {
      setPdfError({
        message: error instanceof Error ? error.message : "Could not confirm PDF processing. Try again with the same file.",
        quota: error instanceof ApiError && error.status === 429,
      });
      if (error instanceof ApiError && error.code === "pdf_import_unavailable") setKnownPdf(pdfFile);
      submittingPdf.current = false;
      setIsProcessingPdf(false);
    }
  };

  const isProcessing = isProcessingYoutube || isProcessingPdf;

  return (
    <div className="mx-auto max-w-5xl space-y-12 pb-12 pt-8">
      {/* Hero Section */}
      <section className="relative overflow-hidden rounded-3xl bg-[#110826] p-12 text-center md:p-20 shadow-2xl outline-1 outline-white/10">
        {!synthetic && <div className="absolute inset-0 bg-gradient-to-br from-primary/40 via-transparent to-accent/30 pointer-events-none" />}
        <div className="relative z-10 space-y-4">
          <h1 className="text-4xl md:text-5xl font-bold tracking-tight text-white">
            {synthetic ? "Synthetic staging" : "Transform Any Content Into Interactive Learning"}
          </h1>
          <p className="text-white/80 text-lg md:text-xl max-w-2xl mx-auto font-light">
            {synthetic ? "Use the supplied dummy PDFs. Study responses are generated from those lessons without a live provider." : "Paste a YouTube URL or upload a PDF to generate flashcards, quizzes, and chat with AI"}
          </p>
        </div>
      </section>

      <section aria-labelledby="home-review" className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border bg-card p-5 sm:p-6">
        <div className="flex items-start gap-3">
          <CalendarClock aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-primary" />
          <div>
            <h2 id="home-review" className="font-semibold">Daily review</h2>
            <p className="mt-1 text-sm text-muted-foreground">Practice new cards and revisit the ones due now.</p>
          </div>
        </div>
        <Button asChild className="min-h-11"><Link href="/review">Open review queue</Link></Button>
      </section>

      {/* Upload Cards */}
      <section className="grid gap-6 lg:grid-cols-2">
        {/* YouTube Card */}
        <Card className="glass glass-strong group relative overflow-hidden transition-all hover:glow-border flex flex-col">
          <CardHeader className="relative">
            <div className="flex items-center justify-between mb-4">
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-red-500/10 text-red-500 transition-transform group-hover:scale-110 duration-300">
                <Youtube className="h-6 w-6" />
              </div>
              <Badge variant="outline" className="border-red-500/30 text-red-700 dark:text-red-300 font-medium">Video</Badge>
            </div>
            <CardTitle className="text-xl">YouTube Video</CardTitle>
            <CardDescription>
              {synthetic ? "External video requests are disabled in staging." : "Paste a URL to extract the transcript and generate study materials."}
            </CardDescription>
          </CardHeader>
          <CardContent className="relative flex-1">
            <div className="relative flex items-center">
              <Input
                placeholder="https://youtube.com/watch?v=..."
                value={youtubeUrl}
                onChange={(e) => validateYoutubeUrl(e.target.value)}
                disabled={synthetic || isProcessing}
                className="pr-10"
              />
              {isYoutubeValid === true && (
                <CheckCircle2 className="absolute right-3 h-5 w-5 text-green-500" />
              )}
              {isYoutubeValid === false && (
                <XCircle className="absolute right-3 h-5 w-5 text-red-500" />
              )}
            </div>
          </CardContent>
          <CardFooter className="relative flex-col items-stretch space-y-4 pt-0">
            <Button
              onClick={handleProcessYoutube}
              disabled={synthetic || !isYoutubeValid || isProcessing}
              className="w-full transition-all duration-300 relative overflow-hidden"
            >
              {isProcessingYoutube ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Sending request...
                </>
              ) : (
                "Process Video"
              )}
            </Button>

            {isProcessingYoutube && <p role="status">Waiting for the server to confirm receipt.</p>}
          </CardFooter>
        </Card>

        {/* PDF Card */}
        <Card className="glass glass-strong group relative overflow-hidden transition-all hover:glow-border flex flex-col">
          <CardHeader className="relative">
            <div className="flex items-center justify-between mb-4">
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-blue-500/10 text-blue-500 transition-transform group-hover:scale-110 duration-300">
                <FileText className="h-6 w-6" />
              </div>
              <Badge variant="outline" className="border-blue-500/30 text-blue-700 dark:text-blue-300 font-medium">PDF</Badge>
            </div>
            <CardTitle className="text-xl">PDF Document</CardTitle>
            <CardDescription id="pdf-upload-help">
              Upload a PDF to create study material. To resume an interrupted upload, choose the original PDF with the same filename in this tab.
            </CardDescription>
          </CardHeader>
          <CardContent className="relative flex-1">
            <input
              type="file"
              ref={fileInputRef}
              hidden
              accept=".pdf,application/pdf"
              onChange={handleFileChange}
              disabled={isProcessing}
            />
            <button
              type="button"
              disabled={isProcessing}
              aria-labelledby="pdf-picker-label"
              aria-describedby={pdfFile ? "pdf-upload-help pdf-upload-selection" : "pdf-upload-help"}
              className={`flex w-full flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed transition-all duration-300 ${pdfFile ? 'border-primary/50 bg-primary/5' : 'border-muted-foreground/25 bg-muted/10'} p-8 text-center enabled:cursor-pointer enabled:hover:border-primary/50 enabled:hover:bg-primary/5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:opacity-50`}
              onDragOver={(e) => e.preventDefault()}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
            >
              <Upload aria-hidden="true" className={`h-8 w-8 mb-2 transition-colors duration-300 ${pdfFile ? 'text-primary' : 'text-muted-foreground'}`} />
              <span id="pdf-picker-label" className="text-sm font-medium text-foreground">{pdfFile ? "Choose another PDF" : "Choose PDF file"}</span>
              {pdfFile ? (
                <span id="pdf-upload-selection" className="w-full max-w-[200px] truncate text-xs font-semibold text-foreground">{pdfFile.name}</span>
              ) : (
                <span className="text-xs text-muted-foreground">Or drop it here (max {pdfMiB} MiB)</span>
              )}
            </button>
          </CardContent>
          <CardFooter className="relative flex-col items-stretch space-y-4 pt-0">
            {pdfError && (
              <Alert variant="destructive">
                <AlertDescription>
                  <p>{pdfError.message}</p>
                  {pdfError.quota && <p>You can still open saved lessons. To retry an interrupted PDF, choose the original file in this tab. A separate copy uses a new request.</p>}
                </AlertDescription>
              </Alert>
            )}
            <Button
              onClick={() => void handleProcessPdf()}
              disabled={!pdfFile || isProcessing}
              className="w-full transition-all duration-300 relative overflow-hidden"
            >
              {isProcessingPdf ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Sending request...
                </>
              ) : (
                knownPdf === pdfFile && pdfFile ? "Resume or open PDF" : "Upload & Process"
              )}
            </Button>

            {knownPdf === pdfFile && pdfFile && (
              <Button variant="outline" onClick={() => void handleProcessPdf(true)} disabled={isProcessing}>
                Upload a separate copy
              </Button>
            )}
            {isProcessingPdf && <p role="status">Waiting for the server to confirm receipt.</p>}
          </CardFooter>
        </Card>
      </section>

      {/* Recent Uploads Section */}
      <section className="space-y-6 pt-4">
        <div className="flex items-center justify-between">
          <h2 className="text-2xl font-bold tracking-tight">Recent Content</h2>
          <Button variant="ghost" className="text-muted-foreground hover:text-foreground" onClick={() => router.push('/library')}>
            View all
          </Button>
        </div>

        {isLoadingUploads ? (
          <div className="grid gap-4 md:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-[90px] w-full rounded-xl" />
            ))}
          </div>
        ) : recentUploads === null ? (
          <p role="status">Recent uploads unavailable. <Button variant="outline" onClick={() => {
            setIsLoadingUploads(true);
            setUploadsRevision(value => value + 1);
          }}>Retry</Button></p>
        ) : recentUploads.length > 0 ? (
          <div className="grid gap-4 md:grid-cols-3">
            {recentUploads.map((content) => (
              <Card
                key={content.id}
                className="glass overflow-hidden transition-all duration-300 hover:glow-border hover:shadow-md hover:-translate-y-1"
              >
                <Link href={`/study/${content.id}`} aria-labelledby={`recent-lesson-${content.id}`}
                  className="p-4 flex gap-4 items-center h-full rounded-xl text-left focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring">
                  <div className={`shrink-0 p-3 rounded-xl transition-colors ${content.source_type === 'youtube' ? 'bg-red-500/10 text-red-500' : 'bg-blue-500/10 text-blue-500'}`}>
                    {content.source_type === 'youtube' ? <Youtube className="h-6 w-6" /> : <FileText className="h-6 w-6" />}
                  </div>
                  <div className="overflow-hidden flex-1 space-y-1">
                    <h3 id={`recent-lesson-${content.id}`} className="font-semibold truncate text-sm leading-tight text-foreground">{content.title}</h3>
                    <div className="flex items-center gap-2">
                      <Badge variant="secondary" className="text-[10px] px-1.5 py-0 font-medium capitalize">
                        {content.status}
                      </Badge>
                      <span className="text-[10px] text-muted-foreground">
                        {new Date(content.created_at).toLocaleDateString()}
                      </span>
                    </div>
                  </div>
                </Link>
              </Card>
            ))}
          </div>
        ) : (
          <Card className="glass border-dashed !bg-transparent">
            <div className="flex flex-col items-center justify-center p-12 text-center text-muted-foreground">
              <div className="h-12 w-12 rounded-full bg-muted/50 flex items-center justify-center mb-3">
                <FileText className="h-6 w-6 opacity-40" />
              </div>
              <p className="font-medium text-foreground">No content processed yet</p>
              <p className="text-sm mt-1">Upload a YouTube video or PDF to get started.</p>
            </div>
          </Card>
        )}
      </section>
    </div>
  );
}
