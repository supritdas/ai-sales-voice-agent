import { useState } from "react";
import Dashboard from "./components/Dashboard";
import VoiceAgent from "./components/VoiceAgent";

export default function App() {
  const [tab, setTab] = useState("voice");

  const tabClass = (name) =>
    `rounded-lg px-4 py-2 text-sm font-semibold ${
      tab === name ? "bg-blue-600" : "bg-slate-700"
    }`;

  return (
    <div className="min-h-screen bg-slate-900 p-6 text-slate-100">
      <div className="mx-auto max-w-5xl space-y-4">
        <header className="flex items-center justify-between">
          <h1 className="text-2xl font-bold">AI Sales Voice Agent</h1>
          <nav className="flex gap-2">
            <button className={tabClass("voice")} onClick={() => setTab("voice")}>
              Voice agent
            </button>
            <button className={tabClass("dashboard")} onClick={() => setTab("dashboard")}>
              Admin dashboard
            </button>
          </nav>
        </header>

        {/* Both stay mounted so switching tabs never drops a live call */}
        <div className={tab === "voice" ? "" : "hidden"}>
          <div className="mx-auto max-w-md rounded-xl bg-slate-800 p-6 shadow-lg">
            <VoiceAgent />
          </div>
        </div>
        <div className={tab === "dashboard" ? "" : "hidden"}>
          <Dashboard active={tab === "dashboard"} />
        </div>
      </div>
    </div>
  );
}
