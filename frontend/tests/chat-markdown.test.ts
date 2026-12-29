import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { ChatBubble } from "@/components/chat/chat-bubble";

it("keeps image descriptions without embedding remote images in saved chat", () => {
    const message = "![Diagram of the axes](https://images.example.invalid/axes.png)\n\n[Course page](https://course.example.invalid/)";
    const html = renderToStaticMarkup(createElement(ChatBubble, {
        message: { id: "synthetic", role: "assistant", message, created_at: "2026-12-29T00:00:00Z" },
    }));

    expect(html).not.toContain("images.example.invalid");
    expect(html).not.toContain("<img");
    expect(html).toContain(">Diagram of the axes</span>");
    expect(html).toContain('href="https://course.example.invalid/"');
});
