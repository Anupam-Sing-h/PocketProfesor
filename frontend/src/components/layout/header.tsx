"use client";

import { usePathname } from "next/navigation";
import { SidebarTrigger } from "@/components/ui/sidebar";
import { Separator } from "@/components/ui/separator";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { Button } from "@/components/ui/button";
import { signOut } from "@/lib/session";

const pageTitles: Record<string, string> = {
    "/": "Home",
    "/library": "Content Library",
};

function getPageTitle(pathname: string): string {
    // Exact match
    if (pageTitles[pathname]) return pageTitles[pathname];
    if (pathname === "/review" || pathname.startsWith("/review/")) return "Daily review";

    // Dynamic study routes
    if (pathname.match(/^\/study\/[^/]+\/flashcards$/)) return "Flashcards";
    if (pathname.match(/^\/study\/[^/]+\/quiz$/)) return "Quiz";
    if (pathname.match(/^\/study\/[^/]+\/chat$/)) return "Chat with Content";
    if (pathname.match(/^\/study\/[^/]+$/)) return "Study Dashboard";

    return "PocketProfesor";
}

export function Header() {
    const pathname = usePathname();
    const title = getPageTitle(pathname);

    return (
        <header className="flex h-14 shrink-0 items-center gap-2 border-b px-4">
            <SidebarTrigger className="-ml-1" />
            <Separator orientation="vertical" className="mr-2 !h-4" />
            <h1 className="text-sm font-semibold">{title}</h1>
            <div className="ml-auto flex items-center gap-2">
                <Button variant="ghost" size="sm" onClick={signOut}>Sign out</Button>
                <ThemeToggle />
            </div>
        </header>
    );
}
