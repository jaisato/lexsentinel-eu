"use client";

import { useEffect, useState } from "react";

export default function QueuePage() {
  const [items, setItems] = useState([]);
  const [note, setNote] = useState("");

  async function load() {
    const response = await fetch("/lex/queue");
    setItems(await response.json());
  }

  useEffect(() => {
    load();
  }, []);

  async function decide(threadId, approved) {
    const response = await fetch("/lex/resume", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ thread_id: threadId, approved }),
    });
    const body = await response.json();
    setNote(`${threadId.slice(0, 8)} · ${body.status || body.detail}`);
    await load();
  }

  return (
    <main className="queue">
      <section>
        <h1>Cola de aprobación</h1>
        <p className="meta">{note}</p>
        {items.length === 0 ? <p>No hay consultas paradas.</p> : null}
        {items.map((item) => (
          <article key={item.thread_id}>
            <h2>{item.question}</h2>
            {(item.citations || []).map((citation) => (
              <div key={citation.version_id}>
                <p>
                  <a href={citation.official_url}>{citation.eli || citation.instrument_id}</a>
                  {" · "}{citation.article_id}
                </p>
                <p className="law">{citation.text}</p>
              </div>
            ))}
            <div className="row">
              <button type="button" onClick={() => decide(item.thread_id, true)}>Aprobar</button>
              <button type="button" onClick={() => decide(item.thread_id, false)}>Rechazar</button>
            </div>
          </article>
        ))}
      </section>
    </main>
  );
}
