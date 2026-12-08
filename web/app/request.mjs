export async function readApi(path, token, options = {}, fetcher = fetch) {
  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (options.body) headers.set("Content-Type", "application/json");
  const response = await fetcher(`/api${path}`, { ...options, headers, cache: "no-store" });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Dashboard API unavailable.");
  }
  return response.json();
}

export function investigationBody(targets, question, start, end) {
  const from = new Date(start);
  const to = new Date(end);
  if (!targets.length || !question.trim() || !(from < to)) {
    throw new Error("Select at least one log group, enter a question, and choose a valid time range.");
  }
  return {
    target_ids: targets,
    question: question.trim(),
    start_time: from.toISOString(),
    end_time: to.toISOString(),
  };
}
