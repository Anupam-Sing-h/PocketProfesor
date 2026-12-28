import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Content, StudyOverview } from "@/types";

type Status = Content["status"] | "missing" | "unavailable" | "paused";

export function pollContent(contentId: string, publish: (status: Status, overview?: StudyOverview) => void) {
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
            const data = await api.getStudyOverview(contentId, controller.signal);
            if (controller.signal.aborted) return;
            publish(data.content.status, data);
            if (data.content.status !== "processing") {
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
    const [overview, setOverview] = useState<StudyOverview | null>(null);
    const [pollVersion, setPollVersion] = useState(0);

    useEffect(() => pollContent(contentId, (status, data) => {
        setStatus(status);
        if (data) setOverview(data);
    }), [contentId, pollVersion]);

    return { status, overview, refresh: () => setPollVersion(version => version + 1) };
}
