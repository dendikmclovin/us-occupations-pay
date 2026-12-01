// U.S. Occupations and Pay — back-end API (Vercel serverless function)
// Serves the project's summary data (top occupations by pay and by
// number of jobs) as JSON, so the static website can fetch it live
// instead of hard-coding the numbers.
//
// Live endpoint: GET /api/summary
// (This is the Node/Vercel version of the API in /api/main.ts, which
// was written for Deno Deploy; the logic is identical.)

// Where the live summary data lives: data/summary.json in the project's
// GitHub repo, served raw. Fetched fresh on every request.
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

// The handler: fetch the live summary; on any failure, serve the
// fallback instead. The "source" field says which one the caller got.
// CORS is open so the GitHub Pages site (a different domain) may call us.
export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  try {
    const r = await fetch(SUMMARY_URL);
    if (!r.ok) throw new Error(`GitHub returned ${r.status}`);
    const data = await r.json();
    return res.status(200).json({ source: "live", data });
  } catch {
    return res.status(200).json({ source: "fallback", data: FALLBACK_SUMMARY });
  }
}
