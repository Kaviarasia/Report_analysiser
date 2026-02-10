// src/components/UploadForm.jsx
import React, { useState, useEffect, useMemo, useRef } from "react";
import axios from "axios";
import Doctor_Image from "../images/Doctor_image.webp";

export default function UploadForm() {
  const [file, setFile] = useState(null);
  const [summary, setSummary] = useState("");
  const [audioFile, setAudioFile] = useState("");
  const [extractedText, setExtractedText] = useState("");
  const [loading, setLoading] = useState(false);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState("");

  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);

  const [history, setHistory] = useState([]);
  const [reports, setReports] = useState([]);
  const [selectedIndex, setSelectedIndex] = useState(0);

  // RAG mode + dropdown
  const [ragMode, setRagMode] = useState("default"); // "default" | "deep search" | "thinking"
  const [showModeMenu, setShowModeMenu] = useState(false);

  // refs for outside-click
  const modeMenuRef = useRef(null);
  const plusBtnRef = useRef(null);

  const api = useMemo(() => {
    const instance = axios.create({
      baseURL: "http://127.0.0.1:8000",
    });

    instance.interceptors.request.use((config) => {
      const token = localStorage.getItem("token");
      if (token) {
        config.headers = config.headers || {};
        config.headers.Authorization = `Bearer ${token}`;
      }
      return config;
    });

    instance.interceptors.response.use(
      (res) => res,
      (err) => {
        if (err.response?.status === 401) {
          localStorage.removeItem("token");
          window.location.href = "/login";
        }
        return Promise.reject(err);
      }
    );

    return instance;
  }, []);

  const createNewConversation = () => {
    const id = Date.now().toString();
    return {
      id,
      title: "New chat",
      messages: [],
      reports: [],
      currentSummary: "",
      currentAudio: "",
      currentText: "",
    };
  };

  const persistConversations = (updatedConvs) => {
    localStorage.setItem("wellness_conversations", JSON.stringify(updatedConvs));
    setConversations(updatedConvs);
  };

  useEffect(() => {
    const saved = localStorage.getItem("wellness_conversations");
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        setConversations(parsed);
        if (parsed.length > 0) {
          setActiveConvId(parsed[0].id);
        }
      } catch (e) {
        console.warn("Bad conversations in localStorage, clearing");
        localStorage.removeItem("wellness_conversations");
        const first = createNewConversation();
        setConversations([first]);
        setActiveConvId(first.id);
      }
    } else {
      const first = createNewConversation();
      setConversations([first]);
      setActiveConvId(first.id);
    }
  }, []);

  useEffect(() => {
    const activeConv = conversations.find((c) => c.id === activeConvId);
    if (activeConv) {
      setHistory(activeConv.messages || []);
      setReports(activeConv.reports || []);
      setSummary(activeConv.currentSummary || "");
      setAudioFile(activeConv.currentAudio || "");
      setExtractedText(activeConv.currentText || "");
      if (activeConv.reports && activeConv.reports.length > 0) {
        setSelectedIndex(activeConv.reports.length - 1);
      }
      setQuestion("");
      setAnswer("");
    }
  }, [activeConvId, conversations]);

  // close dropdown when clicking outside
  useEffect(() => {
    if (!showModeMenu) return;

    const handleClickOutside = (e) => {
      if (
        modeMenuRef.current &&
        !modeMenuRef.current.contains(e.target) &&
        plusBtnRef.current &&
        !plusBtnRef.current.contains(e.target)
      ) {
        setShowModeMenu(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [showModeMenu]);

  const handleUploadMultiple = async (fileList) => {
    const filesArray = Array.from(fileList || []);
    if (filesArray.length === 0) return;

    setLoading(true);
    setError("");
    setAnswer("");

    try {
      const formData = new FormData();
      filesArray.forEach((f) => formData.append("files", f));

      const res = await api.post("/upload-multi/", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });

      const newReports = res.data.results.map((r) => ({
        filename: r.filename,
        summary: r.summary_text,
        audioFile: r.audio_file,
        extractedText: r.extracted_text,
        doctors: r.doctors || [],
      }));

      const uploadMsg = {
        type: "upload",
        question: `📎 Uploaded: ${newReports.map((r) => r.filename).join(", ")}`,
        answer: "Reports processed. Ask any questions about them!",
        ts: new Date().toISOString(),
      };

      setConversations((prev) => {
        const updated = prev.map((conv) =>
          conv.id === activeConvId
            ? {
                ...conv,
                reports: [...(conv.reports || []), ...newReports],
                currentSummary: newReports[newReports.length - 1].summary,
                currentAudio: newReports[newReports.length - 1].audioFile,
                currentText: newReports[newReports.length - 1].extractedText,
                messages: [...(conv.messages || []), uploadMsg],
                title:
                  conv.title === "New chat"
                    ? newReports[0].filename.slice(0, 30)
                    : conv.title,
              }
            : conv
        );
        persistConversations(updated);
        return updated;
      });
    } catch (err) {
      console.error("Upload error:", err);
      setError("Upload failed. Check FastAPI server.");
    } finally {
      setLoading(false);
    }
  };

  const handleMainAction = async () => {
    if (!question.trim()) {
      alert("Ask something about your health or report.");
      return;
    }

    setLoading(true);
    setError("");
    setAnswer("");

    try {
      let res;

      if (extractedText) {
        res = await api.post("/ask/", {
          question,
          report_text: extractedText,
        });
      } else {
        res = await api.post("/rag-query/", {
          question,
          mode: ragMode,
        });
      }

      const ans = res.data.answer;
      setAnswer(ans);

      const msg = {
        type: "question",
        question,
        answer: ans,
        ts: new Date().toISOString(),
      };

      setConversations((prev) => {
        const updated = prev.map((conv) => {
          if (conv.id !== activeConvId) return conv;

          let newTitle = conv.title;
          if (newTitle === "New chat" && question) {
            const cleaned = question.replace(/\s+/g, " ").trim();
            newTitle =
              cleaned.length > 40 ? cleaned.slice(0, 37) + "..." : cleaned;
          }

          return {
            ...conv,
            title: newTitle,
            messages: [...(conv.messages || []), msg],
          };
        });
        persistConversations(updated);
        return updated;
      });
    } catch (err) {
      console.error("Ask error:", err);
      if (err.code === "ERR_NETWORK") {
        setError(
          "FastAPI server not running. Start with: uvicorn main:app --reload"
        );
      } else if (err.response?.status === 401) {
        setError("Login required. Redirecting to login...");
      } else {
        setError("Ask failed. Check console.");
      }
    } finally {
      setLoading(false);
    }
  };

  const handleSelectReport = (idx) => {
    const report = reports[idx];
    if (!report) return;

    setSelectedIndex(idx);
    setSummary(report.summary);
    setAudioFile(report.audioFile);
    setExtractedText(report.extractedText);
    setFile({ name: report.filename });

    setConversations((prev) => {
      const updated = prev.map((conv) =>
        conv.id === activeConvId
          ? {
              ...conv,
              currentSummary: report.summary,
              currentAudio: report.audioFile,
              currentText: report.extractedText,
            }
          : conv
      );
      persistConversations(updated);
      return updated;
    });
  };

  const handleNewConversation = () => {
    const newConv = createNewConversation();
    setConversations((prev) => {
      const updated = [newConv, ...prev];
      persistConversations(updated);
      return updated;
    });
    setActiveConvId(newConv.id);
  };

  const getSummarySections = () => {
    if (!summary) return {};
    const sections = summary.split("\n\n");
    return {
      patientInfo: sections[0] || "",
      tableSummary: sections[1] || "",
      interpretation:
        sections[2]?.replace(
          "Interpretation:\n",
          `Include iron-rich foods: spinach, beetroot, eggs, legumes, nuts, lean meats.
Add Vitamin C foods: oranges, lemon, amla, kiwis (boosts immunity & iron absorption).
Eat whole grains, fruits, and vegetables daily.
Stay hydrated (2.5–3 liters water/day).`
        ) || "",
      tips: sections[3]?.replace("Medical Tips:\n", "") || "",
    };
  };

  const { patientInfo, tableSummary, interpretation, tips } =
    getSummarySections();
  const mainButtonLabel = loading ? "Thinking..." : "Ask";
  const placeholderText = extractedText
    ? "Ask about your report or general health…"
    : "Ask any medical / health question…";

  const groupHistoryByDay = (items) => {
    const groups = { today: [], yesterday: [], earlier: [] };
    const now = new Date();
    items.forEach((h) => {
      const d = new Date(h.ts);
      const diffDays = Math.floor((now - d) / (1000 * 60 * 60 * 24));
      if (diffDays === 0) groups.today.push(h);
      else if (diffDays === 1) groups.yesterday.push(h);
      else groups.earlier.push(h);
    });
    return groups;
  };

  const grouped = groupHistoryByDay(history);
  const currentReport =
    reports.length > 0 && selectedIndex >= 0 ? reports[selectedIndex] : null;

  return (
    <div className="gpt-page">
      <header className="gpt-topbar">
        <img src={Doctor_Image} alt="Medical Logo" className="gpt-logo-img" />
        <div className="gpt-topbar-text">
          <div className="gpt-topbar-title">Medical Report Analyzer</div>
          <div className="gpt-topbar-subtitle">Wellness.AI</div>
        </div>
      </header>

      <main className="gpt-main-with-sidebar">
        <aside className="gpt-sidebar">
          <button
            type="button"
            className="gpt-new-chat-btn"
            onClick={handleNewConversation}
          >
            + New chat
          </button>

          <div className="gpt-sidebar-chats">
            {conversations.map((c) => (
              <button
                key={c.id}
                type="button"
                className={
                  "gpt-sidebar-chat" +
                  (c.id === activeConvId ? " gpt-sidebar-chat-active" : "")
                }
                onClick={() => setActiveConvId(c.id)}
                title={`${c.reports?.length || 0} files`}
              >
                {c.title || "Untitled chat"}
                {c.reports?.length > 0 && (
                  <span className="gpt-file-count">📎{c.reports.length}</span>
                )}
              </button>
            ))}
          </div>
        </aside>

        <section className="gpt-panel gpt-panel-full">
          <div className="gpt-search-bar">
            {/* Upload + mode menu */}
            <div className="gpt-upload-wrapper" style={{ position: "relative" }}>
              <button
                ref={plusBtnRef}
                className="gpt-upload-circle"
                type="button"
                onClick={() => setShowModeMenu((v) => !v)}
                title="Upload / RAG options"
              >
                +
              </button>

              {showModeMenu && (
                <div className="gpt-mode-menu" ref={modeMenuRef}>
                  <button
                    type="button"
                    onClick={() => {
                      setShowModeMenu(false);
                      document
                        .getElementById("gpt-main-file-input")
                        .click();
                    }}
                  >
                    📎 Upload report
                  </button>

                  <div className="gpt-mode-separator" />

                  <button
                    type="button"
                    onClick={() => {
                      setRagMode("default");
                      setShowModeMenu(false);
                    }}
                  >
                   📖 Study & learn (medical KB)
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setRagMode("deep search");
                      setShowModeMenu(false);
                    }}
                  >
                   🔦 Deep search (RAG)
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setRagMode("thinking");
                      setShowModeMenu(false);
                    }}
                  >
                    💡Thinking (detailed)
                  </button>
                </div>
              )}

              <input
                id="gpt-main-file-input"
                type="file"
                accept=".jpg,.jpeg,.png,.pdf,.docx"
                multiple
                style={{ display: "none" }}
                onChange={(e) => handleUploadMultiple(e.target.files)}
              />
            </div>

            <input
              type="text"
              className="gpt-search-input"
              placeholder={placeholderText}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              disabled={loading}
            />

            <button
              className="gpt-primary-btn gpt-search-btn"
              onClick={handleMainAction}
              disabled={loading}
            >
              {mainButtonLabel}
            </button>
          </div>

          {reports.length > 0 && (
            <div className="gpt-file-hint">
              Reports:
              {reports.map((r, idx) => (
                <button
                  key={idx}
                  type="button"
                  className={
                    "gpt-report-chip" +
                    (idx === selectedIndex ? " gpt-report-chip-active" : "")
                  }
                  onClick={() => handleSelectReport(idx)}
                >
                  {r.filename}
                </button>
              ))}
            </div>
          )}

          {error && <div className="gpt-alert">{error}</div>}

          {history.length > 0 && (
            <div className="gpt-history">
              {grouped.today.length > 0 && (
                <>
                  <h4>Today</h4>
                  {grouped.today.map((h, idx) => (
                    <div key={`t-${idx}`} className="gpt-answer">
                      <div>
                        {h.type === "upload" ? h.question : `Q: ${h.question}`}
                      </div>
                      <div>{h.answer}</div>
                    </div>
                  ))}
                </>
              )}
              {grouped.yesterday.length > 0 && (
                <>
                  <h4>Yesterday</h4>
                  {grouped.yesterday.map((h, idx) => (
                    <div key={`y-${idx}`} className="gpt-answer">
                      <div>
                        {h.type === "upload" ? h.question : `Q: ${h.question}`}
                      </div>
                      <div>{h.answer}</div>
                    </div>
                  ))}
                </>
              )}
              {grouped.earlier.length > 0 && (
                <>
                  <h4>Previous</h4>
                  {grouped.earlier.map((h, idx) => (
                    <div key={`e-${idx}`} className="gpt-answer">
                      <div>
                        {h.type === "upload" ? h.question : `Q: ${h.question}`}
                      </div>
                      <div>{h.answer}</div>
                    </div>
                  ))}
                </>
              )}
            </div>
          )}

          {answer && (
            <div className="gpt-answer gpt-answer-latest">
              <div>
                <strong>Latest answer:</strong>
              </div>
              <div>{answer}</div>
            </div>
          )}

          {summary && (
            <div className="gpt-summary-card">
              <div className="gpt-summary-section">
                <h3>Patient</h3>
                <p>{patientInfo}</p>
              </div>
              <div className="gpt-summary-section">
                <h3>CBC</h3>
                <pre className="gpt-pre">{tableSummary}</pre>
              </div>
              <div className="gpt-summary-section">
                <h3>🩺 Interpretation</h3>
                <p>{interpretation}</p>
              </div>
              <div className="gpt-summary-section">
                <h3>💡Tips</h3>
                <p className="gpt-tips-text">{tips}</p>
              </div>

              {currentReport &&
                currentReport.doctors &&
                currentReport.doctors.length > 0 && (
                  <div className="gpt-summary-section">
                    <h3>Doctors</h3>
                    <ul>
                      {currentReport.doctors.map((d, i) => (
                        <li key={i}>
                          {d.name} – {d.qualification}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
            </div>
          )}

          {audioFile && (
            <div className="gpt-audio-card">
              <div className="gpt-audio-title">Listen to summary</div>
              <audio controls className="gpt-audio-player">
                <source
                  src={`http://127.0.0.1:8000${audioFile}`}
                  type="audio/wav"
                />
                Your browser does not support the audio element.
              </audio>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
