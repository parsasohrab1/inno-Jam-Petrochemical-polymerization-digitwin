import { useEffect, useState } from "react";
import { api } from "../api.js";

export default function AnomalyFeed({ unit, alertBump }) {
  const [events, setEvents] = useState([]);

  async function load() {
    try {
      setEvents(await api.anomalyEvents(unit));
    } catch {
      /* ignore */
    }
  }

  useEffect(() => {
    load();
  }, [unit, alertBump]);

  return (
    <div className="card col-4">
      <h2>Anomaly & alerts (FR-8)</h2>
      {events.length === 0 && <div className="muted small">no events</div>}
      <div className="feed">
        {events.map((e) => (
          <div className={`item ${e.severity}`} key={e.id}>
            <div className="row between">
              <b>{e.severity.toUpperCase()}</b>
              <span className="when">{new Date(e.ts).toLocaleTimeString()}</span>
            </div>
            <div className="small">{e.message}</div>
            {!e.acknowledged && (
              <button
                className="small"
                style={{ marginTop: 6, padding: "3px 8px" }}
                onClick={() => api.ackEvent(e.id).then(load)}
              >
                acknowledge
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
