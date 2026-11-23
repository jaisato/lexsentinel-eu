"use client";

import { useState } from "react";

export default function HomePage() {
  const [question, setQuestion] = useState("Ministerio Fiscal");
  const [asOf, setAsOf] = useState("2026-11-20");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  async function onSubmit(event) {
    event.preventDefault();
    setError("");
    const response = await fetch("/lex/ask", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ question, as_of: asOf }),
    });
    const body = await response.json();
    if (!response.ok) {
      setResult(null);
      setError(body.detail || "La consulta no se completó");
      return;
    }
    setResult(body);
  }

  return (
    <main>
      <form onSubmit={onSubmit}>
        <h1>Consulta el texto vigente</h1>
        <label htmlFor="question">Pregunta</label>
        <input id="question" value={question} onChange={(event) => setQuestion(event.target.value)} />
        <label htmlFor="asof">Fecha de vigencia</label>
        <input id="asof" value={asOf} onChange={(event) => setAsOf(event.target.value)} />
        <button type="submit">Preguntar</button>
        {error ? <p className="meta">{error}</p> : null}
        {result ? (
          <p className="meta">
            {result.status} · {result.latency_ms} ms · {result.input_tokens} tokens · coste por 1.000: {result.cost_per_thousand}
          </p>
        ) : null}
      </form>
      <section>
        {(result?.citations || []).map((citation) => (
          <article className="card" key={`${citation.instrument_id}-${citation.version_id}`}>
            <h2>{citation.article_id} · {citation.version_id}</h2>
            <p>{citation.instrument_id}</p>
            <p className="law">{citation.text}</p>
            <p><a href={citation.official_url}>{citation.eli || citation.official_url}</a></p>
          </article>
        ))}
        {result?.status === "interrupted" ? <p>Está en la cola hasta que alguien la apruebe.</p> : null}
      </section>
    </main>
  );
}
