import { useRef } from "react";

type Point = Pick<Touch, "clientX" | "clientY">;

export function swipeDistance(start: Point, end: Point) {
    const dx = start.clientX - end.clientX;
    const dy = start.clientY - end.clientY;
    return Math.abs(dx) > Math.max(50, Math.abs(dy)) ? dx : 0;
}

export function useSwipe(onSwipeLeft: () => void, onSwipeRight: () => void, deck: unknown) {
    const start = useRef<{ point: Point; deck: unknown } | null>(null);
    const swiped = useRef(false);

    return {
        onPointerDown() {
            swiped.current = false;
        },
        onClickCapture(event: React.MouseEvent) {
            if (swiped.current && event.detail > 0) event.stopPropagation();
        },
        onTouchStart(event: React.TouchEvent) {
            start.current = event.touches.length === 1 ? { point: event.touches[0], deck } : null;
        },
        onTouchCancel() {
            start.current = null;
        },
        onTouchEnd(event: React.TouchEvent) {
            const origin = start.current;
            start.current = null;
            if (!origin || origin.deck !== deck || !event.changedTouches.length) return;
            const distance = swipeDistance(origin.point, event.changedTouches[0]);
            if (!distance) return;
            swiped.current = true;
            if (distance > 0) onSwipeLeft();
            else onSwipeRight();
        },
    };
}
