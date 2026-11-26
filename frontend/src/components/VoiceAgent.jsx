import { useEffect, useRef, useState } from "react";

const STATUS_LABEL = {
  idle: "Ready",
  listening: "Listening... click to stop",
  thinking: "Thinking...",
  speaking: "Speaking...",
};

export default function VoiceAgent() {
  const [consent, setConsent] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [status, setStatus] = useState("idle");
  const [messages, setMessages] = useState([]);
  const [error, setError] = useState("");
  const [summary, setSummary] = useState(null);
  const [ending, setEnding] = useState(false);

  const recorderRef = useRef(null);
  const chunksRef = useRef([]);
  const streamRef = useRef(null);
  const sessionRef = useRef(null);

  // If the tab is closed mid-call, still finalize the call on the server
  useEffect(() => {
    const onHide = () => {
      if (sessionRef.current) {
        navigator.sendBeacon(
          "/api/voice/end",
          new Blob([JSON.stringify({ session_id: sessionRef.current })], {
            type: "application/json",
          })
        );
      }
    };
    window.addEventListener("pagehide", onHide);
    return () => window.removeEventListener("pagehide", onHide);
  }, []);

  const speak = (text) =>
    new Promise((resolve) => {
      if (!("speechSynthesis" in window)) return resolve();
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = "en-US";
      utter.onend = resolve;
      utter.onerror = resolve;
      setStatus("speaking");
      window.speechSynthesis.speak(utter);
    });

  const startCall = async () => {
    setError("");
    try {
      const res = await fetch("/api/voice/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ consent: true }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Could not start the call.");
      setSummary(null);
      setSessionId(data.session_id);
      sessionRef.current = data.session_id;
      setMessages([{ role: "assistant", text: data.greeting }]);
      await speak(data.greeting);
      setStatus("idle");
    } catch (e) {
      setError(e.message);
    }
  };

  const endCall = async () => {
    window.speechSynthesis?.cancel();
    if (recorderRef.current) recorderRef.current.onstop = null; // don't send audio after ending
    streamRef.current?.getTracks().forEach((t) => t.stop());

    const id = sessionId;
    sessionRef.current = null;
    setEnding(true);
    try {
      const res = await fetch("/api/voice/end", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: id }),
      });
      if (res.ok) setSummary(await res.json());
    } catch {
      /* summary is optional in the UI */
    }
    setEnding(false);
    setSessionId(null);
    setMessages([]);
    setStatus("idle");
  };

  const startRecording = async () => {
    setError("");
    window.speechSynthesis?.cancel();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => e.data.size && chunksRef.current.push(e.data);
      recorder.onstop = sendAudio;
      recorder.start();
      recorderRef.current = recorder;
      setStatus("listening");
    } catch {
      setError("Microphone access denied or unavailable.");
    }
  };

  const stopRecording = () => {
    recorderRef.current?.stop();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    setStatus("thinking");
  };

  const sendAudio = async () => {
    const blob = new Blob(chunksRef.current, { type: recorderRef.current.mimeType });
    const form = new FormData();
    form.append("session_id", sessionId);
    form.append("audio", blob, "speech.webm");

    try {
      const res = await fetch("/api/voice/turn", { method: "POST", body: form });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Something went wrong.");

      setMessages((m) => [
        ...m,
        { role: "user", text: data.transcript },
        { role: "assistant", text: data.reply },
      ]);
      await speak(data.reply);
    } catch (e) {
      setError(e.message);
    } finally {
      setStatus("idle");
    }
  };

  const onMicClick = () => {
    if (status === "idle") startRecording();
    else if (status === "listening") stopRecording();
  };

  // Consent screen
  if (!sessionId) {
    return (
      <div className="space-y-4">
        {summary && (
          <div className="rounded-lg bg-slate-900 p-3 text-sm space-y-1">
            <p className="font-semibold">Call summary (demo view)</p>
            <p>{summary.summary}</p>
            <p className="text-slate-400">
              Lead: {summary.lead_score}/100 ({summary.lead_label}) · Sentiment: {summary.sentiment}
            </p>
            {summary.appointment && <p>Demo booked: {summary.appointment}</p>}
          </div>
        )}
        <label className="flex items-start gap-2 text-sm text-slate-300">
          <input
            type="checkbox"
            className="mt-1"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
          />
          I consent to my voice being recorded and processed for this demo conversation.
        </label>
        <button
          disabled={!consent}
          onClick={startCall}
          className="w-full rounded-lg bg-green-600 py-2 font-semibold disabled:opacity-40"
        >
          Start call
        </button>
        {error && <p className="text-red-400 text-sm">{error}</p>}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="h-72 overflow-y-auto space-y-2 rounded-lg bg-slate-900 p-3">
        {messages.map((m, i) => (
          <div key={i} className={m.role === "user" ? "text-right" : "text-left"}>
            <span
              className={`inline-block rounded-lg px-3 py-2 text-sm ${
                m.role === "user" ? "bg-blue-600" : "bg-slate-700"
              }`}
            >
              {m.text}
            </span>
          </div>
        ))}
      </div>

      <p className="text-center text-sm text-slate-400">{STATUS_LABEL[status]}</p>

      <div className="flex gap-2">
        <button
          onClick={onMicClick}
          disabled={status === "thinking" || status === "speaking"}
          className={`flex-1 rounded-lg py-2 font-semibold disabled:opacity-40 ${
            status === "listening" ? "bg-red-600" : "bg-blue-600"
          }`}
        >
          {status === "listening" ? "Stop" : "Speak"}
        </button>
        <button
          onClick={endCall}
          disabled={ending}
          className="rounded-lg bg-slate-600 px-4 py-2 disabled:opacity-40"
        >
          {ending ? "Saving..." : "End call"}
        </button>
      </div>

      {error && <p className="text-red-400 text-sm">{error}</p>}
    </div>
  );
}
