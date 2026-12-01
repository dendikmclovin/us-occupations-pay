// U.S. Occupations and Pay — back-end API
// A tiny HTTP service for Deno Deploy. It serves the project's summary
// data (top occupations by pay and employment) as JSON so the static
// website — and anyone else — can fetch it live instead of hard-coding it.
//
// Run locally with:  deno run --allow-net main.ts
// Deploy: see README.md (Deno Deploy, no build step, no dependencies).

// Where the live summary data lives: the data/summary.json file in the
// project's GitHub repo, served raw. Fetched fresh on every request.
const SUMMARY_URL =
  "https://raw.githubusercontent.com/dendikmclovin/us-occupations-pay/main/data/summary.json";

// Built-in fallback, used only if the live fetch fails (e.g. GitHub is
// unreachable). These are the project's headline numbers from the BLS
// OEWS May 2025 data, so the API still answers with real figures.
const FALLBACK_SUMMARY = {
  largestOccupation: {
    title: "Home Health and Personal Care Aides",
    employment: 4305810,
  },
  allOccupationsMedianAnnual: 50980,
  topPaidOccupation: {
    title: "Pediatric Surgeons",
    medianAnnual: 559030,
  },
};

// Headers sent with every response: JSON content type, plus CORS open to
// any origin so the GitHub Pages site (a different domain) may call us.
const HEADERS = {
  "content-type": "application/json; charset=utf-8",
  "access-control-allow-origin": "*",
};

// Small helper: build a JSON response with the shared headers.
function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body, null, 2), { status, headers: HEADERS });
}

// The server: one handler that routes on the request path.
Deno.serve((req: Request) => {
  const path = new URL(req.url).pathname;

  // GET / — service info and the list of endpoints.
  if (path === "/") {
    return json({
      service: "U.S. Occupations and Pay API",
      version: "1.0.0",
      endpoints: [
        { path: "/", description: "Service name, version, and this endpoint list" },
        { path: "/summary", description: "Project summary data (top occupations by pay and employment, counts)" },
        { path: "/health", description: "Health check" },
      ],
    });
  }

  // GET /health — simple liveness check.
  if (path === "/health") {
    return json({ status: "ok" });
  }

  // GET /summary — fetch the live summary.json from GitHub; on any
  // failure, serve the built-in fallback instead. The "source" field
  // says which one the caller got.
  if (path === "/summary") {
    return fetch(SUMMARY_URL)
      .then((res) => {
        if (!res.ok) throw new Error(`GitHub returned ${res.status}`);
        return res.json();
      })
      .then((data) => json({ source: "live", data }))
      .catch(() => json({ source: "fallback", data: FALLBACK_SUMMARY }));
  }

  // Anything else is a 404.
  return json({ error: "not found", path }, 404);
});
