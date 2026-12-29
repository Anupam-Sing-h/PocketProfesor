"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { SchedulePreferences } from "@/lib/study-material";

const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export function ScheduleForm({ saved, pending, label, onSubmit }: {
    saved?: SchedulePreferences;
    pending: boolean;
    label: string;
    onSubmit: (event: FormEvent<HTMLFormElement>, preferences: SchedulePreferences) => void;
}) {
    const [dayError, setDayError] = useState(false);

    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const values = new FormData(event.currentTarget);
        const selected = values.getAll("weekday").map(Number);
        if (!selected.length) {
            setDayError(true);
            return;
        }
        onSubmit(event, { goal: String(values.get("goal")), start_date: String(values.get("start_date")), weekdays: selected,
            minutes: Number(values.get("minutes")), session_count: Number(values.get("session_count")) });
    }

    return (
        <form onSubmit={submit} onChange={() => setDayError(false)}>
            <fieldset disabled={pending} className="space-y-4">
                <label className="block space-y-1">Study goal
                    <Input name="goal" required maxLength={500} defaultValue={saved?.goal} />
                </label>
                <div className="grid gap-4 sm:grid-cols-3">
                    <label className="block space-y-1">Start date
                        <Input name="start_date" type="date" required defaultValue={saved?.start_date} />
                    </label>
                    <label className="block space-y-1">Minutes per session
                        <Input name="minutes" type="number" min={10} max={120} required defaultValue={saved?.minutes ?? 30} />
                    </label>
                    <label className="block space-y-1">Number of sessions
                        <Input name="session_count" type="number" min={1} max={12} required defaultValue={saved?.session_count ?? 6} />
                    </label>
                </div>
                <fieldset aria-describedby={dayError ? "schedule-days-error" : undefined}>
                    <legend className="font-medium">Available weekdays</legend>
                    <div className="flex flex-wrap gap-x-4">
                        {weekdays.map((day, index) => <label key={day} className="flex min-h-11 items-center gap-2">
                            <input type="checkbox" name="weekday" value={index} defaultChecked={(saved?.weekdays ?? [0, 2, 4]).includes(index)} />
                            {day}
                        </label>)}
                    </div>
                    {dayError && <p role="alert" id="schedule-days-error">Select at least one weekday.</p>}
                </fieldset>
                <Button type="submit">{label}</Button>
            </fieldset>
        </form>
    );
}
