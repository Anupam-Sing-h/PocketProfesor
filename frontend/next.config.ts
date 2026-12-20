import type { NextConfig } from "next";

import { stagingSecret } from "./src/lib/staging-server";

stagingSecret();

const nextConfig: NextConfig = {
  /* config options here */
};

export default nextConfig;
