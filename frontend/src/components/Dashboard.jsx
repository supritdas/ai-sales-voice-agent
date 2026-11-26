import { useCallback, useEffect, useState } from "react";
import { adminFetch, fmtTime, setAdminKey } from "../api";

const LABEL_STYLE = { hot: "bg-red-600", warm: "bg-amber-600", cold: "bg-sky-700" };
const SENT_STYLE = {
  positive: "text-green-400",
  neutral: "text-slate-300",
  negative: "text-red-400",
};

function LabelBadge({ label }) {
  if (!label) return <span className="text-slate-500">-</span>;
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-semibold uppercase ${LABEL_STYLE[label]}`}>
      {label}
    </span>
  );
}

function StatCard({ title, value, hint }) {
  return (
    <div className="rounded-lg bg-slate-800 p-4">
      <p className="text-xs uppercase text-slate-400">{title}</p>
      <p className="text-2xl font-bold">{value}</p>
      {hint && <p className="text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

function CallsChart({ data }) {
  const max = Math.max(1, ...data.map((d) => d.count));
  return (
    <div className="rounded-lg bg-slate-800 p-4">
      <p className="mb-3 text-sm font-semibold">Calls, last 7 days</p>
      <div className="flex h-28 items-end gap-2">
        {data.map((d) => (
          <div key={d.date} className="flex flex-1 flex-col items-center justify-end gap-1">
            <span className="text-xs text-slate-400">{d.count}</span>
            <div
              className="w-full rounded-t bg-blue-600"
              style={{ height: `${(d.count / max) * 80}%`, minHeight: d.count ? 4 : 1 }}
            />
            <span className="text-[10px] text-slate-500">{d.date.slice(5)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function CallDetail({ call, onClose }) {
  return (
    <div className="space-y-3 rounded-lg bg-slate-800 p-4 text-sm">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-lg font-semibold">{call.customer?.name || "Unknown caller"}</p>
          <p className="text-slate-400">
            {[call.customer?.email, call.customer?.phone, call.customer?.company]
              .filter(Boolean)
              .join(" · ") || "No contact details"}
          </p>
        </div>
        <button onClick={onClose} className="rounded bg-slate-700 px-3 py-1">
          Close
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <LabelBadge label={call.lead_label} />
        <span>Score: <b>{call.lead_score}</b>/100</span>
        <span className={SENT_STYLE[call.sentiment]}>Sentiment: {call.sentiment || "-"}</span>
        <span>Demo: <b>{call.appointment || "none"}</b></span>
      </div>

      <div className="flex flex-wrap gap-2">
        {Object.entries(call.score_breakdown).map(([k, v]) => (
          <span key={k} className="rounded bg-slate-700 px-2 py-0.5 text-xs">
            {k.replace("_", " ")} +{v}
          </span>
        ))}
      </div>

      <div className="grid gap-1 text-slate-300 sm:grid-cols-2">
        <p>Need: {call.need || "-"}</p>
        <p>Budget: {call.budget || "-"}</p>
        <p>Timeline: {call.timeline || "-"}</p>
        <p>Product: {call.product_interest || "-"}</p>
      </div>

      <div>
        <p className="font-semibold">Summary</p>
        <p className="text-slate-300">{call.summary || "Call still in progress or not summarized."}</p>
        {call.next_step && (
          <p className="mt-1 text-slate-400">Next step: {call.next_step}</p>
        )}
      </div>

      <div>
        <p className="mb-1 font-semibold">Transcript</p>
        <div className="max-h-64 space-y-1 overflow-y-auto rounded bg-slate-900 p-3">
          {call.messages.map((m, i) => (
            <p key={i}>
              <b className={m.role === "user" ? "text-blue-400" : "text-green-400"}>
                {m.role === "user" ? "Customer" : "Ava"}:
              </b>{" "}
              {m.text}
            </p>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function Dashboard({ active }) {
  const [stats, setStats] = useState(null);
  const [calls, setCalls] = useState([]);
  const [appointments, setAppointments] = useState([]);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");
  const [needsKey, setNeedsKey] = useState(false);
  const [keyInput, setKeyInput] = useState("");

  const load = useCallback(async () => {
    try {
      const query = filter ? `?label=${filter}` : "";
      const [s, c, a] = await Promise.all([
        adminFetch("/stats"),
        adminFetch(`/calls${query}`),
        adminFetch("/appointments"),
      ]);
      setStats(s);
      setCalls(c);
      setAppointments(a);
      setNeedsKey(false);
      setError("");
    } catch (e) {
      if (e.message === "AUTH") setNeedsKey(true);
      else setError("Could not load dashboard data.");
    }
  }, [filter]);

  // Load when the tab is opened; refresh every 15 seconds while visible
  useEffect(() => {
    if (!active) return;
    load();
    const timer = setInterval(load, 15000);
    return () => clearInterval(timer);
  }, [active, load]);

  const openCall = async (id) => {
    try {
      setSelected(await adminFetch(`/calls/${id}`));
    } catch {
      setError("Could not load call details.");
    }
  };

  if (needsKey) {
    return (
      <div className="mx-auto max-w-sm space-y-3 rounded-lg bg-slate-800 p-6">
        <p className="font-semibold">Admin key required</p>
        <input
          type="password"
          value={keyInput}
          onChange={(e) => setKeyInput(e.target.value)}
          className="w-full rounded bg-slate-900 p-2"
          placeholder="ADMIN_API_KEY"
        />
        <button
          onClick={() => {
            setAdminKey(keyInput);
            load();
          }}
          className="w-full rounded bg-blue-600 py-2 font-semibold"
        >
          Unlock
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {error && <p className="text-sm text-red-400">{error}</p>}

      {stats && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <StatCard title="Total calls" value={stats.total_calls} hint={`${stats.completed_calls} completed`} />
            <StatCard title="Avg lead score" value={stats.avg_lead_score} />
            <StatCard title="Demos booked" value={stats.appointments} />
            <StatCard title="Demo conversion" value={`${stats.demo_conversion_pct}%`} />
            <StatCard
              title="Hot / Warm / Cold"
              value={`${stats.labels.hot} / ${stats.labels.warm} / ${stats.labels.cold}`}
            />
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <CallsChart data={stats.calls_per_day} />
            <div className="rounded-lg bg-slate-800 p-4">
              <p className="mb-3 text-sm font-semibold">Sentiment</p>
              {Object.entries(stats.sentiments).map(([k, v]) => (
                <p key={k} className={`text-sm ${SENT_STYLE[k]}`}>
                  {k}: <b>{v}</b>
                </p>
              ))}
            </div>
          </div>
        </>
      )}

      {selected && <CallDetail call={selected} onClose={() => setSelected(null)} />}

      <div className="rounded-lg bg-slate-800 p-4">
        <div className="mb-3 flex items-center justify-between">
          <p className="font-semibold">Leads and calls</p>
          <div className="flex items-center gap-2 text-sm">
            <select
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              className="rounded bg-slate-900 p-1"
            >
              <option value="">All</option>
              <option value="hot">Hot</option>
              <option value="warm">Warm</option>
              <option value="cold">Cold</option>
            </select>
            <button onClick={load} className="rounded bg-slate-700 px-3 py-1">
              Refresh
            </button>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-400">
              <tr>
                <th className="p-2">Customer</th>
                <th className="p-2">Score</th>
                <th className="p-2">Label</th>
                <th className="p-2">Sentiment</th>
                <th className="p-2">Demo</th>
                <th className="p-2">Status</th>
                <th className="p-2">Started</th>
              </tr>
            </thead>
            <tbody>
              {calls.map((c) => (
                <tr
                  key={c.call_id}
                  onClick={() => openCall(c.call_id)}
                  className="cursor-pointer border-t border-slate-700 hover:bg-slate-700/50"
                >
                  <td className="p-2">
                    {c.customer?.name || "Unknown"}
                    <span className="block text-xs text-slate-400">{c.customer?.email}</span>
                  </td>
                  <td className="p-2">{c.lead_score}</td>
                  <td className="p-2"><LabelBadge label={c.lead_label} /></td>
                  <td className={`p-2 ${SENT_STYLE[c.sentiment] || ""}`}>{c.sentiment || "-"}</td>
                  <td className="p-2">{c.appointment || "-"}</td>
                  <td className="p-2">{c.status}</td>
                  <td className="p-2">{fmtTime(c.started_at)}</td>
                </tr>
              ))}
              {calls.length === 0 && (
                <tr>
                  <td colSpan={7} className="p-4 text-center text-slate-500">
                    No calls yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="rounded-lg bg-slate-800 p-4">
        <p className="mb-3 font-semibold">Appointments</p>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-400">
              <tr>
                <th className="p-2">Slot</th>
                <th className="p-2">Customer</th>
                <th className="p-2">Email</th>
                <th className="p-2">Company</th>
                <th className="p-2">Status</th>
              </tr>
            </thead>
            <tbody>
              {appointments.map((a) => (
                <tr key={a.id} className="border-t border-slate-700">
                  <td className="p-2 font-medium">{a.slot}</td>
                  <td className="p-2">{a.name || "-"}</td>
                  <td className="p-2">{a.email || "-"}</td>
                  <td className="p-2">{a.company || "-"}</td>
                  <td className="p-2">{a.status}</td>
                </tr>
              ))}
              {appointments.length === 0 && (
                <tr>
                  <td colSpan={5} className="p-4 text-center text-slate-500">
                    No appointments booked.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
