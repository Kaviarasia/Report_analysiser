// import React, { useState } from "react";
// import axios from "axios";


// export default function ChatBox({ reportSummary }) {
//   const [question, setQuestion] = useState("");
//   const [answer, setAnswer] = useState("");
//   const [loading, setLoading] = useState(false);
//   const [error, setError] = useState("");


//   const askAI = async () => {
//     if (!question.trim()) {
//       alert("Please enter a question!");
//       return;
//     }
//     if (!reportSummary) {
//       alert("Please upload a medical report first!");
//       return;
//     }
//     setLoading(true);
//     setError("");
//     setAnswer("");
//     try {
//       const res = await axios.post(
//         "http://127.0.0.1:8000/ask/",
//         { question, report_text: reportSummary },
//         { headers: { "Content-Type": "application/json" } }
//       );
//       setAnswer(res.data.answer);
//     } catch (err) {
//       setError("Backend not reachable. Ensure FastAPI is running and report is uploaded.");
//     } finally {
//       setLoading(false);
//     }
//   };


//   return (
//     <div className="gpt-chat-container">
//       <h2 className="gpt-header">💬 Ask About Your Medical Report</h2>
//       <div className="gpt-input-row">
//         <input
//           type="text"
//           value={question}
//           onChange={(e) => setQuestion(e.target.value)}
//           placeholder="e.g. What is my hemoglobin level?"
//           className="gpt-input"
//         />
//         <button onClick={askAI} className="gpt-btn" disabled={loading}>
//           {loading ? "Thinking..." : "Ask"}
//         </button>
//       </div>
//       {error && <div className="gpt-alert">{error}</div>}
//       {answer && (
//         <div className="gpt-answer-block">
//           <div className="gpt-answer-label">Answer</div>
//           <div className="gpt-answer-text">{answer}</div>
//         </div>
//       )}
//     </div>
//   );
// }