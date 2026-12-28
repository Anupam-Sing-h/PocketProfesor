import type { Metadata } from "next";
import "@fontsource-variable/plus-jakarta-sans";
import "@fontsource-variable/geist-mono";
import "./globals.css";

import { ThemeProvider } from "@/components/providers/theme-provider";
import { SessionGate } from "@/components/providers/session-gate";
import { SidebarProvider } from "@/components/ui/sidebar";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AppSidebar } from "@/components/layout/app-sidebar";
import { Header } from "@/components/layout/header";
import { Toaster } from "@/components/ui/sonner";

export const metadata: Metadata = {
  title: "PocketProfesor — AI Learning Assistant",
  description:
    "Transform YouTube videos and PDFs into interactive flashcards, quizzes, and AI-powered Q&A — powered by Gemini.",
  icons: { icon: '/favicon.ico' },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="antialiased">
        <ThemeProvider>
          <SessionGate>
            <TooltipProvider>
              <SidebarProvider>
                <AppSidebar />
                <main className="flex-1 min-w-0 flex flex-col min-h-svh">
                  <Header />
                  <div className="flex-1 p-6 page-enter">{children}</div>
                </main>
              </SidebarProvider>
            </TooltipProvider>
            <Toaster richColors position="bottom-right" />
          </SessionGate>
        </ThemeProvider>
      </body>
    </html>
  );
}
