# U.S. Occupations and Pay — Back-End API

A tiny back-end API for the **U.S. Occupations and Pay** final project
(static site: https://dendikmclovin.github.io/us-occupations-pay/,
data repo: https://github.com/dendikmclovin/us-occupations-pay).

The website's numbers come from BLS OEWS May 2025 data. A summary of that
data (top occupations by pay and by employment, occupation counts) is kept
in the repo as `data/summary.json`. This API serves that summary over HTTP
as JSON, so the website can fetch its headline figures live from a real
back-end service instead of having every number hard-coded into the page.

- **Runtime:** Deno (deployed on Deno Deploy)
- **Code:** a single file, [`main.ts`](main.ts) — no dependencies, no build step
- **CORS:** open (`Access-Control-Allow-Origin: *`), so the GitHub Pages
  site can call it from the browser

## Endpoints

| Method | Path       | What it returns |
| ------ | ---------- | --------------- |
| GET    | `/`        | Service name, version, and the list of endpoints |
| GET    | `/summary` | The project summary data, fetched fresh from the repo's `data/summary.json` on every request. Response shape: `{ "source": "live", "data": { … } }`. If the GitHub fetch fails, it returns the project's built-in headline numbers instead, with `"source": "fallback"` — so the API never goes empty. |
| GET    | `/health`  | `{ "status": "ok" }` — liveness check |

Example (after deployment, replacing `<project>` with the real name):

```
curl https://<project>.deno.dev/health
curl https://<project>.deno.dev/summary
```

## Deploying to Deno Deploy

Deno Deploy is Deno's hosting platform; a project like this deploys in a
couple of minutes and gets a public `*.deno.dev` URL.

1. **Sign in.** Go to https://console.deno.com (Deno Deploy's console;
   https://deploy.deno.com redirects there) and sign in with GitHub.
2. **Create a project.** Click **New Project** (a.k.a. "Create Project").
3. **Give it the code** — either way works:
   - **Link the GitHub repo (recommended once `main.ts` is committed to a
     repo):** choose the repository, set the entrypoint file to `main.ts`,
     and Deno Deploy will redeploy automatically on every push.
   - **Or paste it:** create the project with the playground/blank option
     and paste the contents of `main.ts` into the editor.
4. **Deploy.** Click **Deploy**. Deno Deploy builds nothing (there is
   nothing to build) and starts the service.
5. **Note the URL.** The project gets a public address like
   `https://<project-name>.deno.dev`. Test it in a browser:
   - `https://<project-name>.deno.dev/` → service info
   - `https://<project-name>.deno.dev/health` → `{"status":"ok"}`
   - `https://<project-name>.deno.dev/summary` → the summary JSON with
     `"source": "live"`

No environment variables, secrets, or configuration are needed — the data
URL is written directly in `main.ts`.

## How the website will call it

Once deployed, the static site adds a small script that fetches the
summary from the API and fills in the headline figures on the page:

```html
<script>
  fetch("https://<project-name>.deno.dev/summary")
    .then((res) => res.json())
    .then(({ data }) => {
      // Use `data` to update the page, e.g. the largest occupation,
      // the all-occupations median, and the top-paid occupation.
      console.log(data);
    })
    .catch(() => {
      // If the API is unreachable, the page keeps its built-in numbers.
    });
</script>
```

Because the API sends `Access-Control-Allow-Origin: *`, the browser
allows this cross-domain call from the GitHub Pages site. If the API ever
fails to respond, the page simply keeps the figures already written into
its HTML, so the site never breaks.

## Local development (optional)

With Deno installed (https://deno.com), from this folder:

```
deno run --allow-net main.ts
```

then open http://localhost:8000/ , http://localhost:8000/summary , or
http://localhost:8000/health .
