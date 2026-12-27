import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Content } from "@/types";

type Status = Content["status"] | "missing" | "unavailable" | "paused";

export function pollContent(contentId: string, publish: (status: Status, content?: Content) => void) {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const deadline = setTimeout(() => {
        stop();
        publish("paused");
    }, 300_000);

    function stop() {
        controller.abort();
        clearTimeout(timer);
        clearTimeout(deadline);
    }

    async function check() {
        try {
            const data = await api.getContent(contentId, controller.signal);
            if (controller.signal.aborted) return;
            publish(data.status, data);
            if (data.status !== "processing") {
                stop();
                return;
            }
        } catch (error) {
            if (controller.signal.aborted) return;
            if (error instanceof ApiError && error.status === 404) {
                stop();
                publish("missing");
                return;
            }
            publish("unavailable");
        }
        timer = setTimeout(check, 3000);
    }

    void check();
    return stop;
}

export function useContentStatus(contentId: string) {
    const [status, setStatus] = useState<Status>("processing");
    const [content, setContent] = useState<Content | null>(null);
    const [pollVersion, setPollVersion] = useState(0);

    useEffect(() => pollContent(contentId, (status, data) => {
        setStatus(status);
        if (data) setContent(data);
    }), [contentId, pollVersion]);

    return { status, content, refresh: () => setPollVersion(version => version + 1) };
}
