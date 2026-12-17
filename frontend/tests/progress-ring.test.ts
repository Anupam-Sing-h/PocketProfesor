import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ProgressRing } from "@/components/ui/progress-ring";

describe("ProgressRing", () => {
    it("shows the supplied progress label and renders a quarter circle", () => {
        const html = renderToStaticMarkup(createElement(ProgressRing, {
            value: 25,
            label: "25%",
            sublabel: "Quiz score",
        }));
        expect(html).toContain(">25%</span>");
        expect(html).toContain(">Quiz score</span>");

        const trackLength = Number(html.match(/stroke-dasharray="([^"]+)"/)?.[1]);
        const remainingLength = Number(html.match(/stroke-dashoffset="([^"]+)"/)?.[1]);
        expect(remainingLength / trackLength).toBeCloseTo(0.75);
    });

    it("fills the circle when the progress reaches 100 percent", () => {
        const html = renderToStaticMarkup(createElement(ProgressRing, { value: 100 }));
        expect(html).toContain('stroke-dashoffset="0"');
    });
});
