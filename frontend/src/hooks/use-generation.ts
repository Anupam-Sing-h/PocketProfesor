import { useRef, useState } from "react";
import { toast } from "sonner";

export function useGeneration<T>(generate: (requestId: string) => Promise<T>, apply: (data: T) => void) {
    const request = useRef<string | null>(null);
    const [pending, setPending] = useState(false);

    async function run(event: React.MouseEvent) {
        event.stopPropagation();
        if (pending) return;
        request.current ??= crypto.randomUUID();
        setPending(true);
        try {
            const data = await generate(request.current);
            request.current = null;
            apply(data);
        } catch (error) {
            toast.error("Could not confirm generation", {
                description: error instanceof Error ? error.message : "Please try again.",
            });
        } finally {
            setPending(false);
        }
    }

    return { pending, run };
}
