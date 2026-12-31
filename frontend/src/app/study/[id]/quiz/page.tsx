"use client";

import { useEffect, useState, useRef, type FormEvent } from "react";
import { useParams, useRouter } from "next/navigation";
import { BrainCircuit, RotateCcw, ArrowLeft, Trophy } from "lucide-react";
import { Card, CardContent, CardFooter, CardHeader } from "@/components/ui/card";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { PageLoading } from "@/components/ui/page-loading";
import { QuizReviewSuggestion } from "@/components/flashcard/quiz-review-suggestion";
import { useGeneration } from "@/hooks/use-generation";
import { ApiError, api } from "@/lib/api";
import type { Quiz, QuizEvaluation } from "@/types";
import { cn } from "@/lib/utils";

type QuizState = 'loading' | 'answering' | 'failed' | 'completed';

export default function QuizPage() {
    const contentId = useParams<{id: string}>().id;
    return <QuizSession key={contentId} contentId={contentId} />;
}

function QuizSession({ contentId }: { contentId: string }) {
    const router = useRouter();


    const [quiz, setQuiz] = useState<Quiz | null>(null);
    const [state, setState] = useState<QuizState>('loading');
    const [isEvaluating, setIsEvaluating] = useState(false);
    const [submissionError, setSubmissionError] = useState<string | null>(null);

    const [currentIndex, setCurrentIndex] = useState(0);
    const [selectedOption, setSelectedOption] = useState<string>("");
    const [answers, setAnswers] = useState<Record<number, string>>({});

    const attempt = useRef<string | null>(null);
    const evaluating = useRef(false);
    const questionHeading = useRef<HTMLHeadingElement>(null);
    const retryButton = useRef<HTMLButtonElement>(null);
    const focusQuestion = useRef(false);
    const [evaluation, setEvaluation] = useState<QuizEvaluation | null>(null);
    const [loadFailed, setLoadFailed] = useState(false);

    useEffect(() => {
        let active = true;
        api.getQuiz(contentId).then(data => {
            if (active) setQuiz(data);
        }).catch(error => {
            if (active && !(error instanceof ApiError && error.status === 404)) setLoadFailed(true);
        }).finally(() => {
            if (active) setState("answering");
        });
        return () => { active = false; };
    }, [contentId]);

    function resetQuizState() {
        focusQuestion.current = true;
        setCurrentIndex(0);
        setSelectedOption("");
        setAnswers({});
        attempt.current = null;
        setEvaluation(null);
        setSubmissionError(null);
        setState("answering");
    }

    useEffect(() => {
        if (state === "failed" && !isEvaluating) retryButton.current?.focus();
        if (state === "answering" && focusQuestion.current && questionHeading.current) {
            questionHeading.current.focus();
            focusQuestion.current = false;
        }
    }, [currentIndex, isEvaluating, quiz, state]);

    const { run: handleGenerateContent, pending: isGenerating, error: generationError } = useGeneration(
        id => api.generateQuiz(contentId, id),
        data => {
            setQuiz(data);
            resetQuizState();
        },
        true,
    );

    async function advance(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (!quiz || !selectedOption || evaluating.current || state === "completed") return;
        const next = { ...answers, [quiz.questions[currentIndex].id]: selectedOption };
        setAnswers(next);
        if (currentIndex < quiz.questions.length - 1) {
            focusQuestion.current = true;
            setCurrentIndex(currentIndex + 1);
            setSelectedOption("");
            return;
        }

        attempt.current ??= crypto.randomUUID();
        evaluating.current = true;
        setSubmissionError(null);
        setIsEvaluating(true);
        try {
            const result = await api.evaluateQuiz(contentId, next, quiz.version_id, attempt.current);
            setEvaluation(result);
            setQuiz({ ...quiz, latest_result: result });
            setState("completed");
        } catch (error) {
            setSubmissionError(error instanceof ApiError && error.status < 500 ? error.message : null);
            setState("failed");
        } finally {
            evaluating.current = false;
            setIsEvaluating(false);
        }
    }

    if (state === "loading") return <PageLoading count={1} />;
    if (loadFailed) return <p role="alert">Quiz unavailable. <Button onClick={() => location.reload()}>Retry</Button></p>;

    if (!quiz || quiz.questions.length === 0) {
        return (
            <div className="mx-auto max-w-3xl space-y-6 pt-6 px-4">
                <div className="flex items-center gap-4">
                    <Button variant="ghost" size="icon" aria-label="Back to study dashboard" onClick={() => router.push(`/study/${contentId}`)}>
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <h1 className="text-3xl font-bold tracking-tight">Quiz</h1>
                </div>

                <div className="flex flex-col items-center justify-center py-12 sm:py-24 text-center glass rounded-2xl border-dashed border-2 px-4 sm:px-8">
                    <div className="flex h-20 w-20 items-center justify-center rounded-3xl bg-primary/10 mb-6 text-primary">
                        <BrainCircuit className="h-10 w-10" />
                    </div>
                    <h2 className="text-2xl font-semibold mb-2">No quiz yet</h2>
                    <p className="mt-2 text-muted-foreground max-w-md mb-8">
                        A quiz hasn&apos;t been generated for this content. Click &quot;Generate&quot; to create multiple-choice questions.
                    </p>
                    <Button onClick={handleGenerateContent} aria-disabled={isGenerating} size="lg">
                        {isGenerating ? "Generating..." : generationError ? "Retry generation" : "Generate Quiz"}
                    </Button>
                    {generationError && <p role="alert" className="mt-3 text-sm">Could not confirm generation. {generationError}</p>}
                </div>
            </div>
        );
    }

    const question = quiz.questions[currentIndex];
    const questionId = `question-${question.id}`;
    const position = `Question ${currentIndex + 1} of ${quiz.questions.length}`;
    const progressNumber = ((currentIndex + 1) / quiz.questions.length) * 100;

    const getPerformanceMessage = (percentage: number) => {
        if (percentage >= 90) return "Outstanding! 🎉";
        if (percentage >= 70) return "Great job! 👏";
        if (percentage >= 50) return "Good effort! Keep studying 📚";
        return "Keep learning, you'll get there! 💪";
    };

    return (
        <div className="mx-auto max-w-3xl space-y-8 pt-6 px-4 pb-12">
            <div className="flex items-center justify-between">
                <div className="flex items-center gap-4">
                    <Button variant="ghost" size="icon" aria-label="Back to study dashboard" onClick={() => router.push(`/study/${contentId}`)}>
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <div>
                        <h1 className="text-2xl md:text-3xl font-bold tracking-tight">Knowledge Check</h1>
                        <p className="text-sm text-muted-foreground mt-1">
                            {position}
                        </p>
                    </div>
                </div>
            </div>

            <Progress value={progressNumber} aria-label="Quiz position" aria-valuetext={position} className="h-2" />

            {quiz.latest_result && (
                <p>Last saved score: {quiz.latest_result.score} / {quiz.latest_result.total} ({quiz.latest_result.percentage}%)</p>
            )}
            <form onSubmit={advance}>
                <Card className="glass shadow-lg border-primary/10">
                    <CardHeader className="px-4 sm:px-6">
                        <h2 id={questionId} ref={questionHeading} tabIndex={-1} className="text-xl font-semibold [overflow-wrap:anywhere]">
                            <span className="sr-only">{position}. </span>{question.question}
                        </h2>
                    </CardHeader>
                    <CardContent className="space-y-4 px-4 sm:px-6">
                        <RadioGroup
                            key={question.id}
                            aria-labelledby={questionId}
                            value={selectedOption}
                            onValueChange={setSelectedOption}
                            disabled={state !== "answering" || isEvaluating}
                            onKeyDownCapture={event => {
                                if (event.altKey || event.ctrlKey || event.metaKey || isEvaluating || state !== "answering") return;
                                if (event.key === "Enter") {
                                    event.preventDefault();
                                    if (!event.repeat) retryButton.current?.form?.requestSubmit();
                                    return;
                                }

                                const count = question.options.length;
                                let optionIndex = /^[1-9]$/.test(event.key) ? Number(event.key) - 1 : -1;
                                if (["ArrowDown", "ArrowRight", "ArrowUp", "ArrowLeft"].includes(event.key)) {
                                    const focusedIndex = question.options.findIndex((_, index) =>
                                        document.activeElement?.id === `${questionId}-option-${index}`);
                                    const delta = event.key === "ArrowDown" || event.key === "ArrowRight" ? 1 : -1;
                                    if (focusedIndex >= 0) optionIndex = (focusedIndex + delta + count) % count;
                                }
                                if (optionIndex < 0 || optionIndex >= count) return;
                                event.preventDefault();
                                event.stopPropagation();
                                setSelectedOption(question.options[optionIndex]);
                                document.getElementById(`${questionId}-option-${optionIndex}`)?.focus();
                            }}
                            className="space-y-3"
                        >
                            {question.options.map((option, idx) => (
                                <Label key={idx} htmlFor={`${questionId}-option-${idx}`} className={cn(
                                    "flex min-h-12 items-center gap-3 rounded-xl border-2 p-3 sm:p-4 cursor-pointer transition-all hover:bg-muted/50 focus-within:border-ring",
                                    selectedOption === option ? "border-primary bg-primary/5" : "border-muted"
                                )}>
                                    <RadioGroupItem value={option} id={`${questionId}-option-${idx}`} />
                                    <span className="min-w-0 text-base font-medium leading-relaxed [overflow-wrap:anywhere]">{option}</span>
                                </Label>
                            ))}
                        </RadioGroup>
                        {state === "failed" && !isEvaluating && (
                            <p role="alert">Could not confirm your score. {submissionError ?? "Your choices are ready to retry."}</p>
                        )}
                    </CardContent>
                    <CardFooter className="px-4 sm:px-6">
                        <Button ref={retryButton} type="submit" disabled={!selectedOption || state === "completed"} aria-disabled={isEvaluating} className="w-full text-base h-12">
                            {isEvaluating ? "Submitting..." : state === "failed" ? "Retry submission" :
                                currentIndex < quiz.questions.length - 1 ? "Next Question" : "Complete Quiz"}
                        </Button>
                    </CardFooter>
                </Card>
            </form>

            {/* Completed Dialog */}
            <Dialog open={state === 'completed'} onOpenChange={(open) => {
                if (!open) router.push(`/study/${contentId}`);
            }}>
                <DialogContent
                    className="sm:max-w-md text-center p-4 sm:p-8 max-h-[calc(100dvh-2rem)] overflow-y-auto [overflow-wrap:anywhere]"
                    onCloseAutoFocus={event => {
                        event.preventDefault();
                        questionHeading.current?.focus();
                    }}
                >
                    <DialogHeader className="flex flex-col items-center">
                        <div className="h-20 w-20 bg-primary/10 rounded-full flex items-center justify-center mb-4">
                            <Trophy className="h-10 w-10 text-primary" />
                        </div>
                        <DialogTitle className="text-3xl font-bold">Quiz Complete!</DialogTitle>
                        <DialogDescription className="text-base mt-2">
                            {evaluation ? getPerformanceMessage(evaluation.percentage) : ""}
                        </DialogDescription>
                    </DialogHeader>

                    {evaluation && (
                        <div className="my-8">
                            <div className="text-5xl font-black text-primary mb-2">
                                {evaluation.score} <span className="text-2xl text-muted-foreground mr-1">/</span> <span className="text-3xl text-muted-foreground">{evaluation.total}</span>
                            </div>
                            <Badge variant="outline" className="text-lg px-4 py-1">{evaluation.percentage}%</Badge>

                            <details className="mt-4 text-left">
                                <summary className="min-h-11 py-2 cursor-pointer focus-visible:outline-2 focus-visible:outline-ring">Review answers</summary>
                                {evaluation.results.map(item => (
                                    <div key={item.question_id} className="mt-4">
                                        <strong>{quiz.questions.find(q => q.id === item.question_id)?.question}</strong>
                                        <p>Your choice: {item.selected_answer}</p>
                                        <p>Correct answer: {item.correct_answer}</p>
                                        <p>{item.explanation}</p>
                                        {!item.correct && <QuizReviewSuggestion contentId={contentId}
                                            versionId={quiz.version_id} questionId={item.question_id} />}
                                    </div>
                                ))}
                            </details>
                            <div className="flex justify-center gap-1.5 mt-8 max-w-[80%] mx-auto flex-wrap">
                                {evaluation.results.map((result, i) => (
                                    <div
                                        key={i}
                                        className={cn(
                                            "w-6 h-2 rounded-full",
                                            result.correct ? "bg-green-500 shadow-[0_0_10px_rgba(34,197,94,0.4)]" : "bg-red-500 shadow-[0_0_10px_rgba(239,68,68,0.4)]"
                                        )}
                                        title={`Question ${i + 1}`}
                                    />
                                ))}
                            </div>
                        </div>
                    )}

                    <DialogFooter className="flex-col sm:flex-col gap-3">
                        {generationError && <p role="alert" className="text-sm">Could not confirm generation. {generationError}</p>}
                        <Button
                            className="w-full h-12 text-base"
                            disabled={isGenerating}
                            onClick={resetQuizState}
                        >
                            <RotateCcw className="mr-2 h-4 w-4" /> Retry Quiz
                        </Button>
                        <Button
                            variant="outline"
                            className="w-full h-12 text-base"
                            onClick={handleGenerateContent}
                            aria-disabled={isGenerating}
                        >
                            {isGenerating ? "Generating..." : generationError ? "Retry generation" : "Generate New Test"}
                        </Button>
                        <Button
                            variant="ghost"
                            className="w-full h-12"
                            onClick={() => router.push(`/study/${contentId}`)}
                        >
                            Back to Dashboard
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </div>
    );
}
