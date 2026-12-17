"use client";

import { useEffect, useState, useRef } from "react";
import { useParams, useRouter } from "next/navigation";
import { BrainCircuit, RotateCcw, ArrowLeft, Trophy } from "lucide-react";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { PageLoading } from "@/components/ui/page-loading";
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

    const [currentIndex, setCurrentIndex] = useState(0);
    const [selectedOption, setSelectedOption] = useState<string>("");
    const [answers, setAnswers] = useState<Record<number, string>>({});

    const attempt = useRef<string | null>(null);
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
        setCurrentIndex(0);
        setSelectedOption("");
        setAnswers({});
        attempt.current = null;
        setEvaluation(null);
        setState("answering");
    }

    const { run: handleGenerateContent, pending: isGenerating } = useGeneration(
        id => api.generateQuiz(contentId, id),
        data => {
            setQuiz(data);
            resetQuizState();
        }
    );

    async function advance() {
        if (!quiz || !selectedOption || isEvaluating || state === "completed") return;
        const next = { ...answers, [quiz.questions[currentIndex].id]: selectedOption };
        setAnswers(next);
        if (currentIndex < quiz.questions.length - 1) {
            setCurrentIndex(currentIndex + 1);
            setSelectedOption("");
            return;
        }

        attempt.current ??= crypto.randomUUID();
        setIsEvaluating(true);
        try {
            const result = await api.evaluateQuiz(contentId, next, quiz.version_id, attempt.current);
            setEvaluation(result);
            setQuiz({ ...quiz, latest_result: result });
            setState("completed");
        } catch {
            setState("failed");
        } finally {
            setIsEvaluating(false);
        }
    }

    if (state === "loading") return <PageLoading count={1} />;
    if (loadFailed) return <p role="alert">Quiz unavailable. <Button onClick={() => location.reload()}>Retry</Button></p>;

    if (!quiz || quiz.questions.length === 0) {
        return (
            <div className="mx-auto max-w-3xl space-y-6 pt-6 px-4">
                <div className="flex items-center gap-4">
                    <Button variant="ghost" size="icon" onClick={() => router.push(`/study/${contentId}`)}>
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <h1 className="text-3xl font-bold tracking-tight">Quiz</h1>
                </div>

                <div className="flex flex-col items-center justify-center py-24 text-center glass rounded-2xl border-dashed border-2 p-8">
                    <div className="flex h-20 w-20 items-center justify-center rounded-3xl bg-primary/10 mb-6 text-primary">
                        <BrainCircuit className="h-10 w-10" />
                    </div>
                    <h2 className="text-2xl font-semibold mb-2">No quiz yet</h2>
                    <p className="mt-2 text-muted-foreground max-w-md mb-8">
                        A quiz hasn&apos;t been generated for this content. Click &quot;Generate&quot; to create multiple-choice questions.
                    </p>
                    <Button onClick={handleGenerateContent} disabled={isGenerating} size="lg">
                        {isGenerating ? "Generating..." : "Generate Quiz"}
                    </Button>
                </div>
            </div>
        );
    }

    const question = quiz.questions[currentIndex];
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
                    <Button variant="ghost" size="icon" onClick={() => router.push(`/study/${contentId}`)}>
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <div>
                        <h1 className="text-2xl md:text-3xl font-bold tracking-tight">Knowledge Check</h1>
                        <p className="text-sm text-muted-foreground mt-1">
                            Question {currentIndex + 1} of {quiz.questions.length}
                        </p>
                    </div>
                </div>
            </div>

            <Progress value={progressNumber} className="h-2" />

            {quiz.latest_result && (
                <p>Last saved score: {quiz.latest_result.score} / {quiz.latest_result.total} ({quiz.latest_result.percentage}%)</p>
            )}
            <Card className="glass shadow-lg border-primary/10">
                <CardHeader>
                    <CardTitle className="text-xl">{question.question}</CardTitle>
                </CardHeader>
                <CardContent className="space-y-6">
                    <RadioGroup
                        value={selectedOption}
                        onValueChange={setSelectedOption}
                        disabled={state !== "answering" || isEvaluating}
                        onKeyDown={event => {
                            if (event.repeat || event.altKey || event.ctrlKey || event.metaKey || isEvaluating || state !== "answering") return;
                            if (/^[1-4]$/.test(event.key)) setSelectedOption(question.options[Number(event.key) - 1]);
                            if (event.key === "Enter") {
                                event.preventDefault();
                                void advance();
                            }
                        }}
                        className="space-y-3"
                    >
                        {question.options.map((option, idx) => (
                            <Label key={idx} htmlFor={`option-${idx}`} className={cn(
                                "flex items-center rounded-xl border-2 p-4 cursor-pointer transition-all hover:bg-muted/50",
                                selectedOption === option ? "border-primary bg-primary/5" : "border-muted"
                            )}>
                                <RadioGroupItem value={option} id={`option-${idx}`} />
                                <span className="text-base font-medium leading-relaxed">{option}</span>
                            </Label>
                        ))}
                    </RadioGroup>
                    {state === "failed" && <p role="alert">Could not confirm your score. Your choices are ready to retry.</p>}
                </CardContent>
                <CardFooter>
                    <Button onClick={advance} disabled={!selectedOption || isEvaluating || state === "completed"} className="w-full text-base h-12">
                        {isEvaluating ? "Submitting..." : state === "failed" ? "Retry submission" :
                            currentIndex < quiz.questions.length - 1 ? "Next Question" : "Complete Quiz"}
                    </Button>
                </CardFooter>
            </Card>

            {/* Completed Dialog */}
            <Dialog open={state === 'completed'} onOpenChange={(open) => {
                if (!open) router.push(`/study/${contentId}`);
            }}>
                <DialogContent className="sm:max-w-md text-center p-8 max-h-[90vh] overflow-y-auto">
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
                                <summary>Review answers</summary>
                                {evaluation.results.map(item => (
                                    <div key={item.question_id} className="mt-4">
                                        <strong>{quiz.questions.find(q => q.id === item.question_id)?.question}</strong>
                                        <p>Your choice: {item.selected_answer}</p>
                                        <p>Correct answer: {item.correct_answer}</p>
                                        <p>{item.explanation}</p>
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
                            disabled={isGenerating}
                        >
                            {isGenerating ? "Generating..." : "Generate New Test"}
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
