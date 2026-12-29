import { useRef, useState } from "react";
import { toast } from "sonner";

export function useGeneration<T>(
    generate: (requestId: string) => Promise<T>,
    apply: (data: T) => void,
    inlineError = false,
) {
    const request = useRef<string | null>(null);
    const running = useRef(false);
    const [pending, setPending] = useState(false);
    const [error, setError] = useState<string | null>(null);

    function reset() {
        if (running.current) return;
        request.current = null;
        setError(null);
    }

    async function run(event: Pick<React.SyntheticEvent, "stopPropagation">) {
        event.stopPropagation();
        if (running.current) return;
        running.current = true;
        request.current ??= crypto.randomUUID();
        setPending(true);
        setError(null);
        try {
            const data = await generate(request.current);
            request.current = null;
            apply(data);
        } catch (cause) {
            const message = cause instanceof Error ? cause.message : "Please try again.";
            if (inlineError) setError(message);
            else toast.error("Could not confirm generation", { description: message });
        } finally {
            running.current = false;
            setPending(false);
        }
    }

    return { pending, run, error, reset };
}
