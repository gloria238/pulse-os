"use client";

import { useEffect, useState } from "react";

const API = "/api/pulse";
const DEFAULT_TENANT = "00000000-0000-0000-0000-000000000000";

interface Entity {
  id: string;
  type: string;
  name: string;
  aliases: string[];
  updated_at: string;
}

export default function HomePage() {
  const [entities, setEntities] = useState<Entity[]>([]);
  const [typeFilter, setTypeFilter] = useState("");
  const [contextStatuses, setContextStatuses] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);

  const fetchEntities = async () => {
    setLoading(true);
    const params = new URLSearchParams({ tenant_id: DEFAULT_TENANT });
    if (typeFilter) params.set("type", typeFilter);
    const res = await fetch(`${API}/entities?${params}`);
    const data = await res.json();
    setEntities(Array.isArray(data) ? data : []);

    // Fetch context status for each entity
    const statuses: Record<string, string> = {};
    await Promise.all(
      (Array.isArray(data) ? data : []).map(async (e: Entity) => {
        try {
          const cr = await fetch(`${API}/contexts/${e.id}?tenant_id=${DEFAULT_TENANT}`);
          const cd = await cr.json();
          statuses[e.id] = cd.status || "unknown";
        } catch {
          statuses[e.id] = "error";
        }
      })
    );
    setContextStatuses(statuses);
    setLoading(false);
  };

  useEffect(() => {
    fetchEntities();
  }, [typeFilter]);

  const statusBadge = (status: string) => {
    const colors: Record<string, string> = {
      fresh: "bg-green-100 text-green-700",
      stale: "bg-yellow-100 text-yellow-700",
      rebuilding: "bg-blue-100 text-blue-700",
      building: "bg-purple-100 text-purple-700",
      archived: "bg-gray-100 text-gray-500",
    };
    return (
      <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${colors[status] || "bg-gray-100"}`}>
        {status}
      </span>
    );
  };

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h1 className="text-xl font-bold">Entities</h1>
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="border rounded px-3 py-1 text-sm"
        >
          <option value="">All Types</option>
          <option value="person">Person</option>
          <option value="company">Company</option>
          <option value="project">Project</option>
          <option value="topic">Topic</option>
          <option value="technology">Technology</option>
        </select>
      </div>

      {loading ? (
        <p className="text-gray-500">Loading…</p>
      ) : entities.length === 0 ? (
        <p className="text-gray-500">No entities yet. Push some events to create entities.</p>
      ) : (
        <div className="grid gap-3">
          {entities.map((e) => (
            <a
              key={e.id}
              href={`/entities/${e.id}`}
              className="block bg-white rounded-lg border p-4 hover:shadow transition-shadow"
            >
              <div className="flex items-center justify-between">
                <div>
                  <span className="font-semibold">{e.name}</span>
                  <span className="ml-2 text-xs text-gray-400 bg-gray-100 px-2 py-0.5 rounded">
                    {e.type}
                  </span>
                </div>
                {statusBadge(contextStatuses[e.id] || "loading")}
              </div>
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
