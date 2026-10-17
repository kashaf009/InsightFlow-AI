export const healthContract = {
  method: "GET",
  path: "/api/v1/health",
  access: "public",
  response: {
    status: "ok",
    version: "0.1.0",
  },
} as const;
