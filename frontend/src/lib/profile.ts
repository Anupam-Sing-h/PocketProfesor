// Public build settings only. Never import the server validator into a client component.
export const synthetic = process.env.NEXT_PUBLIC_APP_MODE === "synthetic-staging" ||
    process.env.NEXT_PUBLIC_APP_MODE === "hosted-staging";
export const pdfMiB = synthetic ? Number(process.env.NEXT_PUBLIC_STAGING_PDF_MIB ?? "4") : 20;
export const pdfBytes = pdfMiB * 1024 * 1024;
