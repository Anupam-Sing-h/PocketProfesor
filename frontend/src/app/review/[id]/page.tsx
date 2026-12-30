import { DailyReview } from "@/components/flashcard/daily-review";

export default async function LessonReviewPage({ params }: { params: Promise<{ id: string }> }) {
    const { id } = await params;
    return <DailyReview key={id} contentId={id} />;
}
