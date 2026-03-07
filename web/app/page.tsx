"use client";

import { useState, useRef, useCallback, useEffect } from "react";

type JobStatus = {
  id: string;
  status: string;
  step: number;
  step_label: string;
  progress: number;
  total_pages?: number;
  total_segments?: number;
  file_size_mb?: number;
  total_duration?: number;
  error?: string;
  filename?: string;
};

const STEPS = [
  { num: 1, label: "Extraction PDF" },
  { num: 2, label: "Script (Gemini)" },
  { num: 3, label: "Audio (Kokoro)" },
  { num: 4, label: "Vidéo (FFmpeg)" },
];

// API base URL: same origin in production, configurable for dev
const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

export default function Home() {
  const [geminiKey, setGeminiKey] = useState("");
  const [language, setLanguage] = useState("fr");
  const [format, setFormat] = useState<"vertical" | "horizontal">("vertical");
  const [file, setFile] = useState<File | null>(null);
  const [job, setJob] = useState<JobStatus | null>(null);
  const [error, setError] = useState("");
  const [serverOk, setServerOk] = useState(false);
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Check server health on mount
  useEffect(() => {
    fetch(`${API_BASE}/api/health`)
      .then((res) => res.json())
      .then((data) => {
        if (data.status === "ok") setServerOk(true);
      })
      .catch(() => setServerOk(false));
  }, []);

  // Polling du statut
  useEffect(() => {
    if (!job || job.status === "done" || job.status === "error") {
      if (pollingRef.current) {
        clearInterval(pollingRef.current);
        pollingRef.current = null;
      }
      return;
    }

    pollingRef.current = setInterval(async () => {
      try {
        const res = await fetch(`${API_BASE}/api/status/${job.id}`);
        const data = await res.json();
        setJob(data);
      } catch {
        // Ignorer les erreurs de polling temporaires
      }
    }, 2000);

    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current);
    };
  }, [job?.id, job?.status]);

  // Lancer la génération
  const startGeneration = async () => {
    if (!file || !geminiKey) return;
    setError("");

    const formData = new FormData();
    formData.append("pdf", file);
    formData.append("gemini_api_key", geminiKey);
    formData.append("language", language);
    formData.append("tts_voice", language === "fr" ? "ff_siwis" : "af_heart");
    formData.append("video_width", "1080");
    formData.append("video_height", format === "vertical" ? "1920" : "1080");

    try {
      const res = await fetch(`${API_BASE}/api/generate`, {
        method: "POST",
        body: formData,
      });
      const data = await res.json();
      setJob({
        id: data.job_id,
        status: "queued",
        step: 0,
        step_label: "En attente",
        progress: 0,
        filename: file.name,
      });
    } catch (e) {
      setError(`Erreur de connexion : ${e}`);
    }
  };

  // Télécharger la vidéo
  const downloadVideo = () => {
    if (!job || job.status !== "done") return;
    window.open(`${API_BASE}/api/download/${job.id}`, "_blank");
  };

  return (
    <div style={{ maxWidth: 700, margin: "0 auto", padding: "40px 20px" }}>
      <h1 style={{ fontSize: 28, marginBottom: 4 }}>Manga Recap Generator</h1>
      <p style={{ color: "#888", marginBottom: 32 }}>
        PDF → Vidéo recap automatique avec IA
      </p>

      {/* Status serveur */}
      {serverOk ? (
        <Badge color="#22c55e">Serveur connecté</Badge>
      ) : (
        <Badge color="#f59e0b">Connexion au serveur...</Badge>
      )}

      {/* Section 1 : Configuration */}
      <Section title="1. Configuration">
        <label style={labelStyle}>Clé API Gemini</label>
        <input
          type="password"
          placeholder="AIza..."
          value={geminiKey}
          onChange={(e) => setGeminiKey(e.target.value)}
          style={inputStyle}
        />

        <div style={{ display: "flex", gap: 16, marginTop: 12 }}>
          <div style={{ flex: 1 }}>
            <label style={labelStyle}>Langue</label>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              style={inputStyle}
            >
              <option value="fr">Français</option>
              <option value="en">English</option>
            </select>
          </div>
          <div style={{ flex: 1 }}>
            <label style={labelStyle}>Format vidéo</label>
            <select
              value={format}
              onChange={(e) => setFormat(e.target.value as "vertical" | "horizontal")}
              style={inputStyle}
            >
              <option value="vertical">Vertical (9:16) — Shorts/TikTok</option>
              <option value="horizontal">Horizontal (16:9) — YouTube</option>
            </select>
          </div>
        </div>
      </Section>

      {/* Section 2 : Upload + Go */}
      <Section title="2. Upload et génération">
        <div
          onClick={() => fileInputRef.current?.click()}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            const f = e.dataTransfer.files[0];
            if (f?.type === "application/pdf") setFile(f);
          }}
          style={{
            border: "2px dashed #333",
            borderRadius: 12,
            padding: "32px 16px",
            textAlign: "center",
            cursor: "pointer",
            marginBottom: 16,
            background: file ? "#111" : "transparent",
          }}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
            style={{ display: "none" }}
          />
          {file ? (
            <p style={{ margin: 0 }}>
              <strong>{file.name}</strong> — {(file.size / 1024 / 1024).toFixed(1)} MB
            </p>
          ) : (
            <p style={{ margin: 0, color: "#666" }}>
              Clique ou glisse ton PDF manga ici
            </p>
          )}
        </div>

        <button
          onClick={startGeneration}
          disabled={!file || !geminiKey || !serverOk || (job !== null && job.status !== "done" && job.status !== "error")}
          style={{
            ...btnPrimaryStyle,
            opacity: !file || !geminiKey || !serverOk ? 0.5 : 1,
          }}
        >
          Générer la vidéo recap
        </button>
      </Section>

      {/* Section 3 : Progression */}
      {job && (
        <Section title="3. Progression">
          {/* Steps */}
          <div style={{ display: "flex", gap: 4, marginBottom: 16 }}>
            {STEPS.map((s) => (
              <div
                key={s.num}
                style={{
                  flex: 1,
                  padding: "8px 4px",
                  borderRadius: 8,
                  textAlign: "center",
                  fontSize: 12,
                  background:
                    job.step > s.num
                      ? "#22c55e22"
                      : job.step === s.num
                        ? "#3b82f622"
                        : "#111",
                  color:
                    job.step > s.num
                      ? "#22c55e"
                      : job.step === s.num
                        ? "#3b82f6"
                        : "#555",
                  border: `1px solid ${
                    job.step > s.num
                      ? "#22c55e44"
                      : job.step === s.num
                        ? "#3b82f644"
                        : "#222"
                  }`,
                }}
              >
                {s.label}
              </div>
            ))}
          </div>

          {/* Progress bar */}
          <div style={{ background: "#1a1a1a", borderRadius: 8, height: 8, overflow: "hidden", marginBottom: 8 }}>
            <div
              style={{
                height: "100%",
                width: `${job.status === "done" ? 100 : Math.min(((job.step - 1) * 25) + (job.progress / 100 * 25), 99)}%`,
                background: job.status === "error" ? "#ef4444" : job.status === "done" ? "#22c55e" : "#3b82f6",
                transition: "width 0.5s ease",
                borderRadius: 8,
              }}
            />
          </div>

          <p style={{ fontSize: 13, color: "#888", margin: "4px 0" }}>
            {job.step_label}
            {job.progress > 0 && job.status !== "done" && ` — ${job.progress}%`}
          </p>

          {job.total_pages && (
            <p style={{ fontSize: 12, color: "#666", margin: "2px 0" }}>
              {job.total_pages} pages
              {job.total_segments && ` · ${job.total_segments} segments`}
            </p>
          )}

          {job.status === "error" && (
            <div style={{ background: "#ef444422", border: "1px solid #ef444444", borderRadius: 8, padding: 12, marginTop: 8 }}>
              <p style={{ color: "#ef4444", margin: 0, fontSize: 13 }}>
                Erreur : {job.error}
              </p>
            </div>
          )}

          {job.status === "done" && (
            <div style={{ background: "#22c55e11", border: "1px solid #22c55e33", borderRadius: 12, padding: 16, marginTop: 12 }}>
              <p style={{ color: "#22c55e", margin: "0 0 8px 0", fontWeight: 600 }}>
                Vidéo générée !
              </p>
              <p style={{ color: "#888", margin: "0 0 12px 0", fontSize: 13 }}>
                {job.file_size_mb} MB · {job.total_duration}s
              </p>
              <button onClick={downloadVideo} style={btnPrimaryStyle}>
                Télécharger la vidéo
              </button>
            </div>
          )}
        </Section>
      )}

      {error && (
        <div style={{ background: "#ef444422", border: "1px solid #ef444444", borderRadius: 8, padding: 12, marginTop: 16 }}>
          <p style={{ color: "#ef4444", margin: 0, fontSize: 13 }}>{error}</p>
        </div>
      )}
    </div>
  );
}

// === Composants réutilisables ===

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div style={{ marginBottom: 28, background: "#111", borderRadius: 12, padding: "16px 20px", border: "1px solid #222" }}>
      <h2 style={{ fontSize: 16, margin: "0 0 12px 0", color: "#ccc" }}>{title}</h2>
      {children}
    </div>
  );
}

function Badge({ color, children }: { color: string; children: React.ReactNode }) {
  return (
    <span
      style={{
        display: "inline-block",
        marginBottom: 16,
        padding: "4px 10px",
        borderRadius: 20,
        fontSize: 12,
        color,
        background: `${color}22`,
        border: `1px solid ${color}44`,
      }}
    >
      {children}
    </span>
  );
}

// === Styles ===

const inputStyle: React.CSSProperties = {
  flex: 1,
  width: "100%",
  padding: "10px 12px",
  background: "#1a1a1a",
  border: "1px solid #333",
  borderRadius: 8,
  color: "#ededed",
  fontSize: 14,
  outline: "none",
  boxSizing: "border-box",
};

const labelStyle: React.CSSProperties = {
  display: "block",
  fontSize: 13,
  color: "#888",
  marginBottom: 4,
};

const btnPrimaryStyle: React.CSSProperties = {
  width: "100%",
  padding: "12px 16px",
  background: "#3b82f6",
  color: "#fff",
  border: "none",
  borderRadius: 8,
  fontSize: 15,
  fontWeight: 600,
  cursor: "pointer",
};
